"""SplitBatches Lambda - Split pages into batches with deterministic output URIs.

This Lambda:
1. Reads the page manifest from S3 (AUTHORITATIVE source of truth)
2. Validates page counts and warns about pages without Textract blocks
3. Splits pages into batches of super_batch_size (default 25)
4. Generates deterministic batch_id and batch_output_uri for each
5. Calculates max_concurrency = min(batch_count, MAX_CONCURRENCY_CAP)
6. Returns batches list and all_batch_output_uris

Input:
{
    "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
    "cached_results_prefix": "s3://bucket/cached-results",
    "pdf_s3_uri": "s3://bucket/input/report.pdf",
    "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
    "super_batch_size": 25  # optional, defaults to 25
}

Output:
{
    "batches": [
        {
            "batch_id": "batch_0001_0025",
            "page_numbers": [1, 2, ..., 25],
            "batch_output_uri": "s3://bucket/output/report/batches/batch_0001_0025.json",
            "batch_input": {
                "pdf_s3_uri": "...",
                "textract_cache_s3_uri": "...",
                "output_s3_uri": "...",
                "page_numbers": [...],
                "batch_id": "..."
            }
        },
        ...
    ],
    "total_batches": 4,
    "total_pages": 100,
    "max_concurrency": 4,
    "all_batch_output_uris": ["s3://...", ...],
    "pages_without_textract": [...]  # warning info
}
"""

import json
import os
import time
from typing import Any
from typing import TypedDict

import boto3
from src.common.logging import bind_job_context
from src.common.progress import TOTAL_PIPELINE_STEPS
from src.common.progress import JobStatus
from src.common.progress import ProgressEvent
from src.common.progress import create_publisher
from src.lambdas.shared.utils import configure_lambda_logging
from src.lambdas.shared.utils import parse_s3_uri

logger = configure_lambda_logging()
publisher = create_publisher()


class SplitBatchesResult(TypedDict):
    batches: list[dict[str, Any]]
    total_batches: int
    total_pages: int
    max_concurrency: int
    all_batch_output_uris: list[str]
    pages_without_textract: list[int]
    page_count_verified: bool


def handler(event: dict[str, Any], _context: Any) -> SplitBatchesResult:
    """Split pages into batches with pre-computed output URIs."""
    start_time = time.monotonic()
    s3 = boto3.client("s3")  # type: ignore

    manifest_s3_uri = event["manifest_s3_uri"]
    cached_results_prefix = event["cached_results_prefix"]
    pdf_s3_uri = event["pdf_s3_uri"]
    textract_s3_uri = event["textract_s3_uri"]
    super_batch_size = event.get("super_batch_size", 25)
    max_concurrency_cap = _resolve_max_concurrency_cap(event)
    job_id = event.get("job_id", "")
    client_id = event.get("client_id", "")
    bind_job_context(job_id, client_id)
    report_family = event.get("report_family")
    if report_family is None:
        report_family = "adsi"
        logger.warning("report_family missing from event, defaulting to 'adsi'")

    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.STARTED,
                step_name="SplitBatches",
                sequence=51,
                step_index=5,
                total_steps=TOTAL_PIPELINE_STEPS,
                message="Splitting pages into batches",
            )
        )

    logger.info(
        "Split batches start manifest_s3_uri=%s cached_results_prefix=%s super_batch_size=%s max_concurrency_cap=%s",
        manifest_s3_uri,
        cached_results_prefix,
        super_batch_size,
        max_concurrency_cap,
    )

    # 1. Read the manifest - this is the AUTHORITATIVE source of truth
    logger.info("Reading manifest from %s", manifest_s3_uri)
    bucket, key = parse_s3_uri(manifest_s3_uri)
    manifest_response = s3.get_object(Bucket=bucket, Key=key)
    manifest = json.loads(manifest_response["Body"].read().decode("utf-8"))

    # Use manifest's total_pages as authoritative (from PDF, not Textract)
    total_pages = manifest["total_pages"]
    page_count_verified = manifest.get("page_count_verified", False)
    pages_info = manifest.get("pages", [])

    logger.info("Manifest loaded total_pages=%s verified=%s", total_pages, page_count_verified)

    # 2. Identify pages without Textract blocks (will use visual-only extraction)
    pages_without_textract = [
        p["page_number"] for p in pages_info if not p.get("has_textract_blocks", True)
    ]
    if pages_without_textract:
        preview = pages_without_textract[:10]
        suffix = "..." if len(pages_without_textract) > 10 else ""
        logger.warning(
            "Pages without Textract blocks count=%s preview=%s%s",
            len(pages_without_textract),
            preview,
            suffix,
        )
        logger.warning("These pages will use visual-only extraction (no OCR text assistance)")

    # 3. Warn if page count was not verified (PDF vs Textract mismatch)
    if not page_count_verified:
        logger.warning("Page count not verified - PDF and Textract page counts may differ")

    logger.info("Splitting %s pages into batches of %s", total_pages, super_batch_size)

    batches = []
    all_batch_output_uris = []

    for start in range(1, total_pages + 1, super_batch_size):
        end = min(start + super_batch_size - 1, total_pages)

        # Deterministic batch ID - self-documenting (e.g., batch_0001_0025)
        batch_id = f"batch_{start:04d}_{end:04d}"

        # Deterministic output URI - computed NOW, not after task runs
        batch_output_uri = f"{cached_results_prefix.rstrip('/')}/batches/{batch_id}.json"

        # Explicit page list - no string parsing needed in workers
        page_numbers = list(range(start, end + 1))

        batch = {
            "batch_id": batch_id,
            "page_numbers": page_numbers,
            "batch_output_uri": batch_output_uri,
            # batch_input is the exact payload passed to ProcessDocumentTask
            "batch_input": {
                "pdf_s3_uri": pdf_s3_uri,
                "textract_cache_s3_uri": textract_s3_uri,
                "output_s3_uri": batch_output_uri,
                "page_numbers": page_numbers,
                "batch_id": batch_id,
                "report_family": report_family,
            },
        }

        batches.append(batch)
        all_batch_output_uris.append(batch_output_uri)

    # Dynamic MaxConcurrency: match batch count, cap at MAX_CONCURRENCY_CAP
    # No point requesting 50 workers for 4 batches
    max_concurrency = min(len(batches), max_concurrency_cap)

    duration_seconds = time.monotonic() - start_time
    logger.info(
        "Created %s batches max_concurrency=%s",
        len(batches),
        max_concurrency,
        extra={"duration_seconds": duration_seconds},
    )

    # Emit progress: SplitBatches complete
    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.COMPLETED,
                step_name="SplitBatches",
                sequence=52,
                step_index=5,
                total_steps=TOTAL_PIPELINE_STEPS,
                message=f"Split into {len(batches)} batches ({total_pages} pages)",
                details={
                    "total_batches": len(batches),
                    "total_pages": total_pages,
                    "max_concurrency": max_concurrency,
                },
            )
        )

    return {
        "batches": batches,
        "total_batches": len(batches),
        "total_pages": total_pages,
        "max_concurrency": max_concurrency,
        "all_batch_output_uris": all_batch_output_uris,
        # Diagnostic info - pages that will use visual-only extraction
        "pages_without_textract": pages_without_textract,
        "page_count_verified": page_count_verified,
    }


def _resolve_max_concurrency_cap(event: dict[str, Any]) -> int:
    """Resolve max concurrency cap from event override or env default."""
    if "max_concurrency_cap" in event and event["max_concurrency_cap"] is not None:
        cap_value = event["max_concurrency_cap"]
    else:
        cap_value = os.getenv("MAX_CONCURRENCY_CAP", "50")

    # Reject floats explicitly (int(3.14) would silently truncate to 3)
    if isinstance(cap_value, float):
        raise ValueError(
            f"Invalid max_concurrency_cap value: {cap_value}. Must be a positive integer."
        )

    try:
        cap = int(cap_value)
    except (TypeError, ValueError) as err:
        raise ValueError(
            f"Invalid max_concurrency_cap value: {cap_value}. Must be a positive integer."
        ) from err

    if cap <= 0:
        raise ValueError(f"max_concurrency_cap must be > 0, got {cap}")

    return cap
