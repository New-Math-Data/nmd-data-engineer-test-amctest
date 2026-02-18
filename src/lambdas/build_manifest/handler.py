"""BuildManifest Lambda - Create page inventory with verified page count.

This Lambda:
1. Downloads the PDF to get authoritative page count
2. Loads Textract blocks and counts unique pages
3. Compares counts and logs warning on mismatch
4. Builds manifest with has_textract_blocks per page
5. Uploads manifest to S3

Input:
{
    "pdf_s3_uri": "s3://bucket/input/report.pdf",
    "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
    "cached_results_prefix": "s3://bucket/cached-results"
}

Output:
{
    "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
    "total_pages": 100,
    "page_count_verified": true
}

Note: Requires pypdf package - deploy as Lambda layer or container image.
"""

import json
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import boto3
from src.common.logging import bind_job_context
from src.common.progress import TOTAL_PIPELINE_STEPS
from src.common.progress import JobStatus
from src.common.progress import ProgressEvent
from src.common.progress import create_publisher
from src.lambdas.shared.utils import configure_lambda_logging
from src.lambdas.shared.utils import parse_s3_uri

# pypdf import - requires Lambda layer or container deployment
try:
    from pypdf import PdfReader
except ImportError:
    PdfReader = None  # Will fail at runtime if not packaged correctly


logger = configure_lambda_logging()
publisher = create_publisher()


def index_blocks_by_page(blocks: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Index Textract blocks by page number."""
    blocks_by_page: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for block in blocks:
        page = block.get("Page")
        if page is not None:
            blocks_by_page[page].append(block)
    return dict(blocks_by_page)


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Build page manifest with PDF page count verification."""
    start_time = time.monotonic()
    s3 = boto3.client("s3")  # type: ignore[arg-type]

    pdf_s3_uri = event["pdf_s3_uri"]
    textract_s3_uri = event["textract_s3_uri"]
    cached_results_prefix = event["cached_results_prefix"]
    job_id = event.get("job_id", "")
    client_id = event.get("client_id", "")
    bind_job_context(job_id, client_id)

    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.STARTED,
                step_name="BuildManifest",
                sequence=41,
                step_index=4,
                total_steps=TOTAL_PIPELINE_STEPS,
                message="Building page manifest",
            )
        )

    logger.info(
        "Build manifest start pdf_s3_uri=%s textract_s3_uri=%s cached_results_prefix=%s",
        pdf_s3_uri,
        textract_s3_uri,
        cached_results_prefix,
    )

    # 1. Download PDF to /tmp and count pages
    if PdfReader is None:
        raise RuntimeError("pypdf not available - check Lambda packaging")

    pdf_bucket, pdf_key = parse_s3_uri(pdf_s3_uri)
    local_pdf_path = "/tmp/temp.pdf"

    logger.info("Downloading PDF from s3://%s/%s", pdf_bucket, pdf_key)
    s3.download_file(pdf_bucket, pdf_key, local_pdf_path)

    pdf_reader = PdfReader(local_pdf_path)
    pdf_page_count = len(pdf_reader.pages)
    logger.info("PDF page count: %s", pdf_page_count)

    # Clean up temp file
    Path(local_pdf_path).unlink()

    # 2. Load Textract blocks and count pages
    textract_bucket, textract_key = parse_s3_uri(textract_s3_uri)
    logger.info("Loading Textract from s3://%s/%s", textract_bucket, textract_key)

    response = s3.get_object(Bucket=textract_bucket, Key=textract_key)
    textract_data = json.loads(response["Body"].read())

    blocks = textract_data.get("Blocks", [])
    blocks_by_page = index_blocks_by_page(blocks)

    # Count Textract pages properly:
    # - unique_pages: actual count of pages with blocks (detects gaps)
    # - max_page: highest page number seen (detects trailing missing pages)
    textract_pages_with_blocks = set(blocks_by_page.keys())
    textract_unique_page_count = len(textract_pages_with_blocks)
    textract_max_page = max(textract_pages_with_blocks) if textract_pages_with_blocks else 0

    logger.info(
        "Textract pages with blocks: %s max_page=%s",
        textract_unique_page_count,
        textract_max_page,
    )

    # 3. Verify counts match - check both unique count AND max page
    # This catches:
    # - Missing trailing pages: max_page < pdf_page_count
    # - Missing middle pages: unique_count < max_page (gaps)
    # - Extra pages: max_page > pdf_page_count (shouldn't happen)
    page_count_verified = (
        textract_unique_page_count == pdf_page_count and textract_max_page == pdf_page_count
    )

    # Detect gaps in Textract coverage
    if textract_max_page > 0:
        expected_pages = set(range(1, textract_max_page + 1))
        missing_in_textract = expected_pages - textract_pages_with_blocks
        if missing_in_textract:
            logger.warning("Textract has gaps missing_pages=%s", sorted(missing_in_textract))

    if not page_count_verified:
        logger.warning(
            "Page count mismatch pdf=%s textract_unique=%s textract_max=%s",
            pdf_page_count,
            textract_unique_page_count,
            textract_max_page,
        )
        # BEHAVIOR ON MISMATCH: Processing continues with PDF as authoritative.
        # Pages without Textract blocks are still processed (visual-only mode).
        # The manifest tracks which pages have blocks via has_textract_blocks flag.
        # Log to CloudWatch metric for monitoring
        # In future, can remove PDF download if mismatch rate is 0%

    # 4. Build manifest using PDF count as authoritative
    total_pages = pdf_page_count
    pages = []
    pages_with_textract = 0

    for page_num in range(1, total_pages + 1):
        block_count = len(blocks_by_page.get(page_num, []))
        has_blocks = block_count > 0
        if has_blocks:
            pages_with_textract += 1

        pages.append(
            {
                "page_number": page_num,
                "has_textract_blocks": has_blocks,
                "block_count": block_count,
            }
        )

    manifest = {
        "pdf_s3_uri": pdf_s3_uri,
        "textract_s3_uri": textract_s3_uri,
        "total_pages": total_pages,
        "total_pages_source": "pdf",
        "textract_pages_with_blocks": textract_unique_page_count,  # Actual count of pages with OCR
        "textract_max_page": textract_max_page,  # Highest page number seen
        "page_count_verified": page_count_verified,
        "pages_with_textract": pages_with_textract,  # Same as textract_pages_with_blocks (legacy compat)
        "pages": pages,
    }

    # 5. Upload manifest to S3
    output_bucket, output_prefix = parse_s3_uri(cached_results_prefix)
    manifest_key = f"{output_prefix.rstrip('/')}/page_manifest.json"

    s3.put_object(
        Bucket=output_bucket,
        Key=manifest_key,
        Body=json.dumps(manifest, indent=2),
        ContentType="application/json",
    )

    manifest_s3_uri = f"s3://{output_bucket}/{manifest_key}"
    duration_seconds = time.monotonic() - start_time
    logger.info(
        "Manifest uploaded to %s",
        manifest_s3_uri,
        extra={"duration_seconds": duration_seconds},
    )

    # Emit progress: BuildManifest complete
    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.COMPLETED,
                step_name="BuildManifest",
                sequence=42,
                step_index=4,
                total_steps=TOTAL_PIPELINE_STEPS,
                message=f"Manifest built: {total_pages} pages",
                details={
                    "total_pages": total_pages,
                    "page_count_verified": page_count_verified,
                },
            )
        )

    return {
        "manifest_s3_uri": manifest_s3_uri,
        "total_pages": total_pages,
        "page_count_verified": page_count_verified,
    }
