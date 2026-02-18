"""Task for processing PDF documents with Bedrock extraction.

This task processes a PDF document page-by-page (with optional batching),
extracting ADs and SBs using the configured extraction profile.

Configuration is loaded from EXTRACTION_PROFILE environment variable,
which selects a profile from config/extraction_profiles.yaml.

Usage:
    # From command line (local testing)
    EXTRACTION_PROFILE=default python -m src.tasks.process_document \
        '{"pdf_s3_uri": "s3://...", "output_s3_uri": "s3://...", "page_numbers": [1,2,3], "batch_id": "batch_0001_0003"}'

    # From Step Functions Map
    TASK_INPUT='{"pdf_s3_uri": "...", "output_s3_uri": "...", "page_numbers": [1,2,3], "batch_id": "batch_0001_0003"}'
"""

from __future__ import annotations

import json
import sys
from io import BytesIO
from typing import Any

from pypdf import PdfReader
from pypdf import PdfWriter
from src.common.extraction_config import load_extraction_profile
from src.extractor import PageProcessor
from src.schemas.enums import ReportFamily
from src.schemas.page import PageExtractionResult
from src.tasks.base import BaseTask
from src.tasks.models import ProcessDocumentInput
from src.tasks.models import ProcessDocumentOutput
from src.textract import index_blocks_by_page


class ProcessDocumentTask(BaseTask):
    """Process a PDF document and extract ADs/SBs.

    This task:
    1. Loads extraction profile from environment
    2. Downloads PDF from S3
    3. Splits into individual pages
    4. Processes pages sequentially with batching
    5. Uploads batch results to S3
    """

    def __init__(self) -> None:
        """Initialize task and load extraction profile."""
        super().__init__()
        self.profile = load_extraction_profile()
        self.logger.info(
            f"Loaded extraction profile: {self.profile.name}",
            extra={
                "profile_model": self.profile.model,
                "profile_approach": self.profile.approach,
                "profile_batch_size": self.profile.batch_size,
                "profile_few_shot": self.profile.few_shot,
            },
        )

    def execute(self, event: dict[str, Any]) -> dict[str, Any]:
        """Execute the document processing task.

        Args:
            event: Task input matching ProcessDocumentInput schema

        Returns:
            Task output matching ProcessDocumentOutput schema
        """
        # Parse and validate input
        task_input = ProcessDocumentInput(**event)

        # Resolve configuration: task input overrides profile if explicitly provided
        # Profile is the authoritative source; task input only overrides if not None
        approach = task_input.approach if task_input.approach is not None else self.profile.approach
        batch_size = (
            task_input.batch_size if task_input.batch_size is not None else self.profile.batch_size
        )

        self.logger.info(
            "Processing document",
            extra={
                "pdf_s3_uri": task_input.pdf_s3_uri,
                "page_numbers": task_input.page_numbers,
                "batch_id": task_input.batch_id,
                "approach": approach,
                "batch_size": batch_size,
                "model_id": self.profile.model,
                "few_shot": self.profile.few_shot,
            },
        )

        try:
            # Step 1: Download PDF from S3
            pdf_bytes = self._download_pdf(task_input.pdf_s3_uri)

            # Step 2: Parse PDF and determine pages to process
            reader = PdfReader(BytesIO(pdf_bytes))
            total_pages = len(reader.pages)

            page_nums = sorted(task_input.page_numbers)  # type: ignore[arg-type]
            # Validate page numbers are within bounds
            invalid_pages = [p for p in page_nums if p < 1 or p > total_pages]
            if invalid_pages:
                raise ValueError(
                    f"Invalid page numbers for {total_pages}-page PDF: {invalid_pages}. "
                    f"Page numbers must be between 1 and {total_pages}."
                )

            self.logger.info(
                f"Processing {len(page_nums)} pages from {total_pages} total",
                extra={"batch_id": task_input.batch_id} if task_input.batch_id else {},
            )

            # Step 3: Extract individual page bytes
            pages_data = self._extract_page_bytes(reader, page_nums)

            # Step 4: Create processor using profile settings + runtime report_family
            processor = self._create_processor(
                approach=approach,
                report_family=task_input.report_family,
            )

            # Step 5: Load Textract cache if hybrid mode with cache
            if approach == "hybrid" and task_input.textract_cache_s3_uri:
                self._load_textract_cache(processor, task_input.textract_cache_s3_uri)

            # Step 6: Process pages sequentially with batching
            results = processor.process_pages(pages_data, batch_size=batch_size)

            # Step 6.5: Validate all requested pages produced results.
            # This MUST fail the batch so Map retries can kick in.
            # If we just warn and continue, the batch "succeeds" but aggregation fails later
            # with no opportunity for per-batch retries.
            pages_with_results = set(results.keys())
            missing_pages = sorted(set(page_nums) - pages_with_results)
            if missing_pages:
                missing_signature = f"{task_input.batch_id}:{','.join(map(str, missing_pages))}"
                self.logger.error(
                    "Batch missing pages after processing",
                    extra={
                        "batch_id": task_input.batch_id,
                        "requested_count": len(page_nums),
                        "processed_count": len(pages_with_results),
                        "missing_pages": missing_pages,
                        "missing_signature": missing_signature,  # For correlating retries
                        "approach": approach,
                        "batch_size": batch_size,
                        "pdf_s3_uri": task_input.pdf_s3_uri,
                    },
                )
                raise ValueError(
                    f"Batch {task_input.batch_id} failed: {len(missing_pages)} pages "
                    f"did not produce results: {missing_pages}. "
                    f"Requested {len(page_nums)}, got {len(pages_with_results)}."
                )

            # Step 7: Flatten results in order (adds source_page_number for sorting)
            all_ads, all_sbs, all_inspections, all_components, all_others = self._flatten_results(
                results, page_nums
            )

            # Step 8: Upload results to S3
            output_s3_uri = self._upload_results(
                output_s3_uri=task_input.output_s3_uri,
                all_ads=all_ads,
                all_sbs=all_sbs,
                all_inspections=all_inspections,
                all_components=all_components,
                all_others=all_others,
                page_nums=page_nums,
                pages_with_results=pages_with_results,
                batch_id=task_input.batch_id,
            )

            output = ProcessDocumentOutput(
                status="success",
                pages_processed=len(results),
                total_ads=len(all_ads),
                total_sbs=len(all_sbs),
                total_inspections=len(all_inspections),
                total_components=len(all_components),
                total_others=len(all_others),
                output_s3_uri=output_s3_uri,
            )

            return output.model_dump()

        except Exception as e:
            self.logger.error(f"Document processing failed: {e}", exc_info=True)

            return ProcessDocumentOutput(
                status="failed",
                error=str(e),
            ).model_dump()

    def _download_pdf(self, s3_uri: str) -> bytes:
        """Download PDF from S3."""
        bucket, key = self.parse_s3_uri(s3_uri)
        s3 = self.get_s3_client()

        self.logger.info(f"Downloading PDF from s3://{bucket}/{key}")
        response = s3.get_object(Bucket=bucket, Key=key)
        return response["Body"].read()

    def _extract_page_bytes(self, reader: PdfReader, page_nums: list[int]) -> dict[int, bytes]:
        """Extract individual page PDFs as bytes."""
        pages_data = {}

        for page_num in page_nums:
            writer = PdfWriter()
            writer.add_page(reader.pages[page_num - 1])  # 0-indexed

            buffer = BytesIO()
            writer.write(buffer)
            pages_data[page_num] = buffer.getvalue()

        return pages_data

    def _create_processor(
        self,
        approach: str,
        report_family: ReportFamily = ReportFamily.ADSI,
    ) -> PageProcessor:
        """Create the page processor with profile settings and runtime report_family."""
        return PageProcessor(
            skip_validation=True,  # Validation done separately if needed
            config=self.profile.to_extraction_config(),
            use_textract=(approach == "hybrid"),
            report_family=report_family,
        )

    def _load_textract_cache(self, processor: PageProcessor, textract_s3_uri: str) -> None:
        """Load pre-computed Textract results for hybrid mode."""
        bucket, key = self.parse_s3_uri(textract_s3_uri)
        s3 = self.get_s3_client()

        self.logger.info(f"Loading Textract cache from s3://{bucket}/{key}")
        response = s3.get_object(Bucket=bucket, Key=key)
        textract_data = json.loads(response["Body"].read())

        blocks = textract_data.get("Blocks", [])
        if not blocks:
            raise ValueError("Textract cache missing Blocks")
        blocks_by_page = index_blocks_by_page(blocks)
        if not blocks_by_page:
            raise ValueError("Textract cache contained no page blocks")
        processor.set_textract_cache(blocks_by_page)

        self.logger.info(f"Textract cache loaded: {len(blocks_by_page)} pages")

    def _flatten_results(
        self,
        results: dict[int, PageExtractionResult],
        page_nums: list[int],
    ) -> tuple[
        list[dict[str, Any]],
        list[dict[str, Any]],
        list[dict[str, Any]],
        list[dict[str, Any]],
        list[dict[str, Any]],
    ]:
        """Flatten page results into ordered lists of all record types.

        Args:
            results: Dict mapping page number to PageExtractionResult
            page_nums: Ordered list of page numbers processed

        Returns:
            Tuple of (all_ads, all_sbs, all_inspections, all_components, all_others)
        """
        all_ads: list[dict[str, Any]] = []
        all_sbs: list[dict[str, Any]] = []
        all_inspections: list[dict[str, Any]] = []
        all_components: list[dict[str, Any]] = []
        all_others: list[dict[str, Any]] = []

        def _flatten_records(records: list, page_num: int) -> list[dict[str, Any]]:
            """Convert a list of Pydantic records to dicts with source_page_number."""
            out = []
            for record in records:
                d = record.model_dump()
                d.pop("pdf_locations", None)
                # extraction_metadata preserved for auditor in AggregateResults
                d["source_page_number"] = page_num
                out.append(d)
            return out

        for page_num in page_nums:
            if page_num not in results:
                self.logger.warning(f"Page {page_num} missing from results")
                continue

            result = results[page_num]
            all_ads.extend(_flatten_records(result.ads, page_num))
            all_sbs.extend(_flatten_records(result.sbs, page_num))
            all_inspections.extend(_flatten_records(result.inspections, page_num))
            all_components.extend(_flatten_records(result.components, page_num))
            all_others.extend(_flatten_records(result.others, page_num))

        return all_ads, all_sbs, all_inspections, all_components, all_others

    def _upload_results(
        self,
        all_ads: list[dict[str, Any]],
        all_sbs: list[dict[str, Any]],
        all_inspections: list[dict[str, Any]],
        all_components: list[dict[str, Any]],
        all_others: list[dict[str, Any]],
        page_nums: list[int],
        pages_with_results: set[int] | None = None,
        output_s3_uri: str | None = None,
        batch_id: str | None = None,
    ) -> str:
        """Upload results to S3.

        Args:
            all_ads: List of extracted AD records
            all_sbs: List of extracted SB records
            all_inspections: List of extracted Inspection records
            all_components: List of extracted Component records
            all_others: List of extracted Other records
            page_nums: List of page numbers that were requested
            pages_with_results: Set of page numbers that actually produced results
            output_s3_uri: Exact S3 URI for output
            batch_id: Batch identifier for logging

        Returns:
            S3 URI where results were uploaded
        """
        # Determine output location
        if output_s3_uri:
            # Use exact URI provided by SplitBatches
            bucket, key = self.parse_s3_uri(output_s3_uri)
        else:
            raise ValueError("output_s3_uri must be provided for parallel processing")

        # Build output data
        output_data: dict[str, Any] = {
            "ads": all_ads,
            "sbs": all_sbs,
            "inspections": all_inspections,
            "components": all_components,
            "others": all_others,
        }

        # Add page_coverage metadata
        # This is the SOURCE OF TRUTH for coverage validation in aggregation
        # NOTE: Missing pages validation happens in execute() BEFORE this method is called.
        # If we get here, all requested pages have results (validation passed).
        # Compute pages_processed from actual results
        # (Should equal page_nums since we validated upstream, but derive for accuracy)
        if pages_with_results is not None:
            pages_processed = sorted([p for p in page_nums if p in pages_with_results])
        else:
            pages_processed = sorted(page_nums)

        output_data["batch_id"] = batch_id
        output_data["page_coverage"] = {
            "pages_requested": sorted(page_nums),
            "pages_processed": pages_processed,
            "total_pages_in_batch": len(page_nums),
        }

        s3 = self.get_s3_client()
        s3.put_object(
            Bucket=bucket,
            Key=key,
            Body=json.dumps(output_data, indent=2),
            ContentType="application/json",
        )

        final_uri = f"s3://{bucket}/{key}"
        self.logger.info(
            f"Results uploaded to {final_uri}",
            extra={
                "batch_id": batch_id,
                "pages_processed": len(page_nums),
                "total_ads": len(all_ads),
                "total_sbs": len(all_sbs),
                "total_inspections": len(all_inspections),
                "total_components": len(all_components),
                "total_others": len(all_others),
            },
        )
        return final_uri


def main() -> None:
    """Entry point for running as a module."""
    task = ProcessDocumentTask()
    sys.exit(task.run())


if __name__ == "__main__":
    main()
