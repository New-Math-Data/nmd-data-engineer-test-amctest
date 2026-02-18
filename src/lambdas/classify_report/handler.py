"""ClassifyReport Lambda - Determine report family from PDF content.

This Lambda runs after S3 path resolution and before extraction.
It downloads the PDF, sends the first N pages to Bedrock (Claude Haiku),
and classifies the report as ADSI, Status, or Unknown.

If classification is Unknown (or below confidence threshold), the pipeline
should route to an error state / SQS dead letter queue.

Input (from s3_path_resolver output):
{
    "bucket": "my-bucket",
    "key": "client/job/input/report.pdf",
    "report_id": "...",
    "relative_path": "report.pdf",
    "output_s3_prefix": "s3://...",
    "cached_results_prefix": "s3://...",
    "bluetail_job_id": "...",
    "client_id": "...",
    "max_concurrency_cap": null
}

Output (all input fields passed through, plus classification):
{
    ... all input fields ...
    "report_family": "adsi" | "status",
    "classification_confidence": 0.95,
    "classification_reasoning": "Report header contains 'AD/SB Status'..."
}

On unknown classification, returns:
{
    ... all input fields ...
    "report_family": "unknown",
    "classification_confidence": 0.3,
    "classification_reasoning": "...",
    "classification_error": "Classification below confidence threshold"
}
"""

from __future__ import annotations

import json
import os
from typing import Any

import boto3
from src.classifier.models import ClassifierConfig
from src.classifier.service import ClassifierService
from src.common.logging import bind_job_context
from src.common.progress import TOTAL_PIPELINE_STEPS
from src.common.progress import JobStatus
from src.common.progress import ProgressEvent
from src.common.progress import create_publisher
from src.lambdas.shared.utils import configure_lambda_logging
from src.lambdas.shared.utils import parse_s3_uri

logger = configure_lambda_logging()
publisher = create_publisher()


def _build_config() -> ClassifierConfig:
    """Build classifier config from environment variables."""
    overrides: dict[str, Any] = {}

    if model_id := os.environ.get("CLASSIFIER_MODEL_ID"):
        overrides["model_id"] = model_id
    if max_pages := os.environ.get("CLASSIFIER_MAX_PAGES"):
        overrides["max_pages"] = int(max_pages)
    if threshold := os.environ.get("CLASSIFIER_CONFIDENCE_THRESHOLD"):
        overrides["confidence_threshold"] = float(threshold)

    return ClassifierConfig(**overrides)


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Classify a PDF report and pass the result downstream."""
    bucket = event.get("bucket")
    key = event.get("key")

    if not bucket or not key:
        raise ValueError("Missing 'bucket' or 'key' in event")

    job_id = event.get("bluetail_job_id", "")
    client_id = event.get("client_id", "")
    cached_results_prefix = event.get("cached_results_prefix", "")
    bind_job_context(job_id, client_id)

    # Emit STARTED progress
    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.STARTED,
                step_name="ClassifyReport",
                sequence=21,
                step_index=2,
                total_steps=TOTAL_PIPELINE_STEPS,
                message="Classifying report",
            )
        )

    logger.info(
        "Classifying report bucket=%s key=%s",
        bucket,
        key,
    )

    # Download PDF from S3
    s3 = boto3.client("s3")
    response = s3.get_object(Bucket=bucket, Key=key)
    pdf_bytes: bytes = response["Body"].read()

    logger.info("Downloaded PDF size=%d bytes", len(pdf_bytes))

    # Classify
    config = _build_config()
    bedrock_client = boto3.client("bedrock-runtime")
    service = ClassifierService(bedrock_client=bedrock_client, config=config)
    result = service.classify(pdf_bytes)

    logger.info(
        "Classification result family=%s confidence=%.2f pages_analyzed=%d reasoning=%s",
        result.raw_classification,
        result.confidence,
        result.pages_analyzed,
        result.reasoning,
    )

    # Write classification.json to cached_results_prefix
    if cached_results_prefix:
        classification_data = {
            "report_family": result.report_family.value if result.report_family else "unknown",
            "raw_classification": result.raw_classification,
            "confidence": result.confidence,
            "reasoning": result.reasoning,
            "model_id": result.model_id,
            "pages_analyzed": result.pages_analyzed,
            "is_classified": result.is_classified,
        }
        output_bucket, output_prefix = parse_s3_uri(cached_results_prefix)
        classification_key = f"{output_prefix.rstrip('/')}/classification.json"
        s3.put_object(
            Bucket=output_bucket,
            Key=classification_key,
            Body=json.dumps(classification_data, indent=2),
            ContentType="application/json",
        )
        logger.info(
            "Classification result written to s3://%s/%s",
            output_bucket,
            classification_key,
        )

    # Build output: pass through all input fields + classification result
    output: dict[str, Any] = {**event}

    if result.report_family is not None:
        output["report_family"] = result.report_family.value
        output["classification_confidence"] = result.confidence
        output["classification_reasoning"] = result.reasoning
    else:
        output["report_family"] = "unknown"
        output["classification_confidence"] = result.confidence
        output["classification_reasoning"] = result.reasoning
        output["classification_error"] = (
            f"Classification '{result.raw_classification}' "
            f"below confidence threshold ({result.confidence:.2f} < "
            f"{config.confidence_threshold:.2f})"
            if result.raw_classification != "unknown"
            else f"Report classified as unknown (confidence: {result.confidence:.2f})"
        )
        logger.warning(
            "Report classification failed: %s",
            output["classification_error"],
        )

    # Emit COMPLETED progress
    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.COMPLETED,
                step_name="ClassifyReport",
                sequence=22,
                step_index=2,
                total_steps=TOTAL_PIPELINE_STEPS,
                message=f"Report classified as {output['report_family']}",
                details={
                    "report_family": output["report_family"],
                    "confidence": result.confidence,
                },
            )
        )

    return output
