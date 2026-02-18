"""Page processor for orchestrating Bedrock, Textract, and validation."""

from __future__ import annotations

import logging
import math
import time
from typing import Any

from src.aws.client import AWSClientManager
from src.bedrock.models import ExtractionConfig
from src.bedrock.models import PageInput
from src.bedrock.service import BedrockService
from src.common.settings import get_settings
from src.common.timing import log_timing
from src.extractor.examples import ExampleLoader
from src.extractor.exceptions import PageProcessingError
from src.extractor.processing_helpers import get_textract_blocks
from src.extractor.prompts import build_extraction_prompt
from src.extractor.prompts import build_multi_page_extraction_prompt
from src.extractor.prompts import build_multi_page_hybrid_prompt
from src.extractor.prompts import get_system_prompt
from src.extractor.result_converter import convert_raw_to_page_result
from src.schemas.enums import ReportFamily
from src.schemas.examples import FewShotExample
from src.schemas.page import PageExtractionResult
from src.textract.models import ParsedEntry
from src.textract.parser import format_textract_for_prompt
from src.textract.parser import parse_textract_blocks
from src.textract.service import TextractService


class PageProcessor:
    """Processor for PDF pages combining Bedrock LLM extraction with optional Textract.

    This is the core orchestration service that:
    1. Selects prompts based on report_family and model (via extractor/prompts registry)
    2. Loads few-shot examples for the report_family (via extractor/examples)
    3. Extracts structured data using BedrockService (LLM)
    4. Optionally uses Textract for hybrid extraction (when use_textract=True)
    5. Converts raw results to canonical PageExtractionResult models

    Attributes:
        report_family: Which report family to extract (ADSI or STATUS).
        client_manager: AWSClientManager for AWS service clients.
        bedrock_service: BedrockService for LLM extraction.
        textract_service: TextractService for OCR and coordinates.
        use_textract: Whether to use hybrid Textract+LLM extraction.
    """

    def __init__(
        self,
        client_manager: AWSClientManager | None = None,
        bedrock_service: BedrockService | None = None,
        textract_service: TextractService | None = None,
        skip_validation: bool = True,
        config: ExtractionConfig | None = None,
        use_textract: bool = False,
        report_family: ReportFamily = ReportFamily.ADSI,
    ) -> None:
        """Initialize page processor.

        Args:
            client_manager: Optional AWSClientManager. If None, creates singleton.
            bedrock_service: Optional BedrockService. If None, creates new instance.
            textract_service: Optional TextractService. If None, creates new instance.
            skip_validation: If True, skip validation entirely.
            config: Optional ExtractionConfig containing model settings.
            use_textract: If True, use hybrid Textract+LLM extraction mode.
            report_family: Which report family to extract (default ADSI).
        """
        self.report_family = report_family
        self.client_manager = client_manager or AWSClientManager()
        self.bedrock_service = bedrock_service or BedrockService(
            client_manager=self.client_manager,
            config=config,
        )
        self.textract_service = textract_service or TextractService(self.client_manager)
        self.skip_validation = skip_validation
        self.use_textract = use_textract
        self.settings = get_settings()
        self.logger = logging.getLogger(__name__)

        # Extraction config (few_shot, example_names, etc.) -- stored here
        # so PageProcessor doesn't reach through bedrock_service.config.
        self._extraction_config = self.bedrock_service.config

        # Few-shot example loading (domain-owned, loaded by report_family)
        self._example_loader = ExampleLoader()
        self._cached_examples: list[FewShotExample] | None = None

        # Cache for batch Textract mode
        self.cached_textract_blocks: dict[int, list[dict[str, Any]]] | None = None

        self.logger.debug(
            "PageProcessor initialized",
            extra={
                "report_family": self.report_family,
                "use_textract": self.use_textract,
                "skip_validation": self.skip_validation,
            },
        )

    def set_textract_cache(self, blocks_by_page: dict[int, list[dict[str, Any]]]) -> None:
        """Set pre-fetched Textract blocks for batch processing mode."""
        self.cached_textract_blocks = blocks_by_page
        self.logger.info(
            "Textract cache set",
            extra={
                "pages_cached": len(blocks_by_page),
                "total_blocks": sum(len(blocks) for blocks in blocks_by_page.values()),
            },
        )

    @log_timing("Multi-page processing")
    def process_pages(
        self,
        pages_data: dict[int, bytes],
        batch_size: int = 1,
    ) -> dict[int, PageExtractionResult]:
        """Process multiple PDF pages, optionally batching LLM calls.

        Args:
            pages_data: Dict mapping page_num (1-indexed) to PDF page bytes.
            batch_size: Number of pages per LLM call (1-10, default 1).

        Returns:
            Dict mapping page_num to PageExtractionResult for each processed page.

        Raises:
            PageProcessingError: If processing fails.
        """
        start_time = time.time()
        results: dict[int, PageExtractionResult] = {}

        page_nums = sorted(pages_data.keys())
        total_pages = len(page_nums)

        mode = "hybrid" if self.use_textract else "standard"
        self.logger.info(
            "Multi-page processing starting",
            extra={
                "total_pages": total_pages,
                "batch_size": batch_size,
                "page_nums": page_nums,
                "mode": mode,
                "report_family": self.report_family,
            },
        )

        if batch_size < 1 or batch_size > 10:
            raise PageProcessingError(f"batch_size must be between 1 and 10, got {batch_size}")

        total_batches = math.ceil(total_pages / batch_size) if total_pages > 0 else 0
        for batch_start in range(0, total_pages, batch_size):
            batch_page_nums = page_nums[batch_start : batch_start + batch_size]
            batch_num = batch_start // batch_size + 1

            if len(batch_page_nums) > 1:
                first_page, last_page = batch_page_nums[0], batch_page_nums[-1]
                self.logger.info(
                    f"Processing batch {batch_num}/{total_batches} (pages {first_page}-{last_page})",
                    extra={
                        "batch_num": batch_num,
                        "total_batches": total_batches,
                        "batch_pages": batch_page_nums,
                        "batch_size": len(batch_page_nums),
                    },
                )
            else:
                page_num = batch_page_nums[0]
                self.logger.info(
                    f"Processing page {page_num} ({batch_num}/{total_batches})",
                    extra={
                        "page_num": page_num,
                        "progress": batch_num,
                        "total_pages": total_pages,
                        "pdf_size_bytes": len(pages_data[page_num]),
                    },
                )

            try:
                # Prepare PageInputs (with or without Textract)
                page_inputs = self._prepare_batch(batch_page_nums, pages_data)

                # Dispatch to correct Bedrock method (builds prompts, invokes, converts)
                batch_results = self._process_batch(batch_page_nums, page_inputs)

                results.update(batch_results)

            except Exception as e:
                self.logger.error(
                    "Batch processing failed",
                    extra={"batch_pages": batch_page_nums, "error": str(e)},
                    exc_info=True,
                )
                raise PageProcessingError(f"Failed to process batch {batch_page_nums}: {e}") from e

        total_time_ms = (time.time() - start_time) * 1000

        total_records = sum(r.total_records for r in results.values())
        self.logger.info(
            "Multi-page processing completed",
            extra={
                "total_pages": total_pages,
                "total_records": total_records,
                "total_time_ms": total_time_ms,
                "mode": mode,
                "report_family": self.report_family,
            },
        )

        return results

    def _prepare_batch(
        self,
        batch_page_nums: list[int],
        pages_data: dict[int, bytes],
    ) -> list[PageInput]:
        """Prepare PageInput objects, optionally with Textract data."""
        page_inputs = []

        for page_num in batch_page_nums:
            pdf_bytes = pages_data[page_num]
            textract_entries = None

            if self.use_textract:
                textract_entries = self._get_textract_entries(page_num, pdf_bytes)

            page_inputs.append(
                PageInput(
                    pdf_bytes=pdf_bytes,
                    page_num=page_num,
                    textract_entries=textract_entries,
                )
            )

        return page_inputs

    def _get_examples(self) -> list[FewShotExample] | None:
        """Load few-shot examples for the current report_family.

        Returns None if few_shot is disabled in config. Otherwise loads
        examples from the report_family subdirectory, caching the result
        for subsequent calls within this processor instance.
        """
        if not self._extraction_config.few_shot:
            return None

        if self._cached_examples is not None:
            return self._cached_examples

        family = self.report_family.value
        example_names = self._extraction_config.example_names

        self._cached_examples = self._example_loader.load_examples(
            report_family=family,
            example_names=example_names,
        )
        return self._cached_examples

    def _process_batch(
        self,
        batch_page_nums: list[int],
        page_inputs: list[PageInput],
    ) -> dict[int, PageExtractionResult]:
        """Process a batch: build prompts, invoke bedrock, convert results.

        This is where prompt and example selection happens based on report_family.
        """
        start_time = time.time()
        model_id = self._extraction_config.model.model_id
        examples = self._get_examples()

        if len(page_inputs) == 1:
            # --- Single page ---
            p = page_inputs[0]
            mode = "hybrid" if self.use_textract and p.textract_entries else "standard"
            textract_context = None
            if mode == "hybrid" and p.textract_entries:
                textract_context = format_textract_for_prompt(p.textract_entries)

            system_prompt = get_system_prompt(self.report_family, model_id, mode)
            prompt = build_extraction_prompt(
                self.report_family,
                model_id,
                p.page_num,
                mode=mode,
                textract_context=textract_context,
            )

            raw_result = self.bedrock_service.extract_page(
                pdf_bytes=p.pdf_bytes,
                page_num=p.page_num,
                prompt=prompt,
                system_prompt=system_prompt,
                examples=examples,
            )

            processing_time_ms = (time.time() - start_time) * 1000
            textract_count = len(p.textract_entries) if p.textract_entries else 0

            return {
                p.page_num: convert_raw_to_page_result(
                    raw_result,
                    self.report_family,
                    textract_blocks_count=textract_count,
                    processing_time_ms=processing_time_ms,
                )
            }

        # --- Multi page ---
        if self.use_textract:
            # Build per-page textract context
            pages_textract_data: dict[int, list] = {
                p.page_num: p.textract_entries or [] for p in page_inputs
            }
            pages_textract_context: dict[int, str] = {
                pn: format_textract_for_prompt(entries)
                for pn, entries in pages_textract_data.items()
            }

            system_prompt = get_system_prompt(self.report_family, model_id, "multi_page_hybrid")
            prompt = build_multi_page_hybrid_prompt(
                self.report_family,
                model_id,
                batch_page_nums,
                pages_textract_context,
            )
            raw_results = self.bedrock_service.extract_pages_hybrid(
                page_inputs,
                prompt=prompt,
                system_prompt=system_prompt,
                examples=examples,
            )
        else:
            system_prompt = get_system_prompt(self.report_family, model_id, "multi_page")
            prompt = build_multi_page_extraction_prompt(
                self.report_family,
                model_id,
                batch_page_nums,
            )
            raw_results = self.bedrock_service.extract_pages(
                page_inputs,
                prompt=prompt,
                system_prompt=system_prompt,
                examples=examples,
            )

        processing_time_ms = (time.time() - start_time) * 1000
        avg_time = processing_time_ms / len(page_inputs)

        converted: dict[int, PageExtractionResult] = {}
        for page_num in batch_page_nums:
            if page_num not in raw_results:
                self.logger.warning(f"Page {page_num} missing from batch results")
                continue

            textract_count = 0
            if self.use_textract:
                for pi in page_inputs:
                    if pi.page_num == page_num and pi.textract_entries:
                        textract_count = len(pi.textract_entries)
                        break

            converted[page_num] = convert_raw_to_page_result(
                raw_results[page_num],
                self.report_family,
                textract_blocks_count=textract_count,
                processing_time_ms=avg_time,
            )

        return converted

    def _get_textract_entries(
        self,
        page_num: int,
        pdf_bytes: bytes,
    ) -> list[ParsedEntry]:
        """Get parsed Textract entries for a page."""
        self.logger.debug(f"Getting Textract entries for page {page_num}")

        textract_blocks = get_textract_blocks(
            self.cached_textract_blocks,
            pdf_bytes,
            page_num,
            self.client_manager,
            self.textract_service,
            self.settings,
            None,
            None,
        )

        parsed_result = parse_textract_blocks(textract_blocks)

        for page in parsed_result.pages:
            if page.page_num == page_num:
                ad_count = sum(1 for e in page.entries if e.entry_type == "ad")
                sb_count = sum(1 for e in page.entries if e.entry_type == "sb")
                self.logger.info(
                    f"Parsed Textract entries for page {page_num}: "
                    f"{len(page.entries)} entries ({ad_count} ADs, {sb_count} SBs)"
                )
                return page.entries

        self.logger.debug(f"No Textract entries found for page {page_num}")
        return []
