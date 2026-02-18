"""ProcessDocument Lambda - Process PDF pages with Bedrock extraction.

This Lambda replaces the ECS Fargate task for document processing.
It processes a batch of PDF pages using the configured extraction profile,
calling Bedrock for structured data extraction and uploading results to S3.

Input (from Step Functions Distributed Map):
{
    "batch_input": {
        "pdf_s3_uri": "s3://bucket/input/report.pdf",
        "output_s3_uri": "s3://bucket/output/batch_0001_0015.json",
        "page_numbers": [1, 2, 3, ...],
        "batch_id": "batch_0001_0015",
        "textract_cache_s3_uri": "s3://bucket/textract/raw.json",
        "report_family": "adsi"
    },
    "job_id": "abc-123",
    "client_id": "client-456",
    "report_family": "adsi",
    "batch_index": 0,
    "total_batches": 10,
    "total_pages": 150
}

Output:
{
    "status": "success",
    "pages_processed": 15,
    "total_ads": 10,
    "total_sbs": 5,
    "total_inspections": 0,
    "total_components": 0,
    "total_others": 0,
    "output_s3_uri": "s3://bucket/output/batch_0001_0015.json"
}
"""

from __future__ import annotations

from typing import Any

from src.common.logging import bind_job_context
from src.lambdas.shared.utils import configure_lambda_logging
from src.tasks.process_document import ProcessDocumentTask

logger = configure_lambda_logging()


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Process a batch of PDF pages with Bedrock extraction.

    Raises on failure so Step Functions retry/catch policies trigger correctly.
    """
    job_id: str = event.get("job_id", "")
    client_id: str = event.get("client_id", "")
    bind_job_context(job_id, client_id)

    batch_input: dict[str, Any] = event["batch_input"]
    batch_index = event.get("batch_index")
    total_batches = event.get("total_batches")
    total_pages = event.get("total_pages")

    logger.info(
        "ProcessDocument Lambda invoked batch_id=%s batch_index=%s/%s pages=%s",
        batch_input.get("batch_id"),
        batch_index,
        total_batches,
        len(batch_input.get("page_numbers", [])),
    )

    task = ProcessDocumentTask()

    # Override env-based progress context with event values
    task.job_id = job_id
    task.job_client_id = client_id
    task.batch_index = batch_index
    task.total_batches = total_batches
    task.total_pages = total_pages

    result = task.execute(batch_input)

    if result.get("status") == "failed":
        error_msg = result.get("error", "Unknown error")
        logger.error(
            "Batch processing failed batch_id=%s error=%s",
            batch_input.get("batch_id"),
            error_msg,
        )
        raise RuntimeError(f"Batch processing failed: {error_msg}")

    logger.info(
        "Batch processing completed batch_id=%s pages_processed=%s ads=%s sbs=%s",
        batch_input.get("batch_id"),
        result.get("pages_processed"),
        result.get("total_ads"),
        result.get("total_sbs"),
    )

    return result
