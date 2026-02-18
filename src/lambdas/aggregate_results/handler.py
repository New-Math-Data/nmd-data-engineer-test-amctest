"""AggregateResults Lambda - Merge batch outputs into unified ExtractionEnvelope.

This Lambda:
1. Downloads all batch outputs from batch_output_uris
2. Merges all 5 record types (ads, sbs, inspections, components, others)
3. Validates coverage using page_coverage.pages_processed (NOT records)
4. Sorts by source_page_number
5. Strips source_page_number from final output
6. Runs record auditor (prepare + audit) to flag discrepancies
7. Uploads final aggregated output as ExtractionEnvelope

Input:
{
    "batch_output_uris": ["s3://bucket/.../batch_0001_0025.json", ...],
    "output_s3_uri": "s3://bucket/output/report/extraction_result.json",
    "total_pages": 100,
    "report_family": "adsi"
}

Output:
{
    "status": "success",
    "output_s3_uri": "s3://bucket/.../extraction_result.json",
    "total_ads": 50,
    "total_sbs": 25,
    "total_inspections": 0,
    "total_components": 0,
    "total_others": 0,
    "pages_processed": 100,
    "coverage_validated": true
}

Coverage Validation:
- Uses page_coverage.pages_processed from batch metadata, NOT record presence
- Pages with zero records must still count as processed
- Raises error if expected pages are missing from coverage
"""

import json
import os
import time
from typing import Any

import boto3
from src.common.logging import bind_job_context
from src.common.progress import TOTAL_PIPELINE_STEPS
from src.common.progress import JobStatus
from src.common.progress import ProgressEvent
from src.common.progress import create_publisher
from src.extractor.record_auditor import audit_records
from src.lambdas.shared.utils import configure_lambda_logging
from src.lambdas.shared.utils import parse_s3_uri
from src.schemas.extraction import RECORD_TYPE_KEYS
from src.schemas.extraction import SCHEMA_VERSION

logger = configure_lambda_logging()
publisher = create_publisher()


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Aggregate batch results and validate coverage."""
    start_time = time.monotonic()
    s3 = boto3.client("s3")  # type: ignore

    batch_output_uris = event["batch_output_uris"]
    output_s3_uri = event["output_s3_uri"]
    total_pages = event["total_pages"]
    report_family = event.get("report_family")
    if report_family is None:
        report_family = "adsi"
        logger.warning("report_family missing from event, defaulting to 'adsi'")
    job_id = event.get("job_id", "")
    client_id = event.get("client_id", "")
    bind_job_context(job_id, client_id)

    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.STARTED,
                step_name="AggregateResults",
                sequence=71,
                step_index=7,
                total_steps=TOTAL_PIPELINE_STEPS,
                message="Aggregating batch results",
            )
        )

    logger.info(
        "Aggregate results start batch_outputs=%s output_s3_uri=%s total_pages=%s report_family=%s",
        len(batch_output_uris),
        output_s3_uri,
        total_pages,
        report_family,
    )

    # Accumulators for all 5 record types
    all_records: dict[str, list[dict[str, Any]]] = {rt: [] for rt in RECORD_TYPE_KEYS}
    pages_processed: set[int] = set()
    batch_ids_seen: list[str] = []

    # 1. Download and merge all batch outputs
    for uri in batch_output_uris:
        bucket, key = parse_s3_uri(uri)
        logger.info("Downloading batch from s3://%s/%s", bucket, key)

        try:
            response = s3.get_object(Bucket=bucket, Key=key)
            batch_data = json.loads(response["Body"].read())
        except s3.exceptions.NoSuchKey as err:
            raise ValueError(f"Batch output not found: {uri}") from err

        # Track batch ID
        batch_id = batch_data.get("batch_id", "unknown")
        batch_ids_seen.append(batch_id)

        # Collect all record types
        for rt in RECORD_TYPE_KEYS:
            all_records[rt].extend(batch_data.get(rt, []))

        # CRITICAL: Coverage validation uses page_coverage.pages_processed
        # NOT by scanning records for source_page_number
        # This ensures pages with zero records are still counted as processed
        page_coverage = batch_data.get("page_coverage", {})
        batch_pages = page_coverage.get("pages_processed", [])
        pages_processed.update(batch_pages)

        logger.info(
            "Batch %s ads=%s sbs=%s inspections=%s components=%s others=%s pages=%s",
            batch_id,
            len(batch_data.get("ads", [])),
            len(batch_data.get("sbs", [])),
            len(batch_data.get("inspections", [])),
            len(batch_data.get("components", [])),
            len(batch_data.get("others", [])),
            len(batch_pages),
        )

    # 2. Validate coverage - ensure all expected pages were processed
    expected_pages = set(range(1, total_pages + 1))
    missing_pages = expected_pages - pages_processed
    extra_pages = pages_processed - expected_pages

    if missing_pages:
        logger.error("Missing pages in coverage: %s", sorted(missing_pages))
        raise ValueError(f"Coverage validation failed: {len(missing_pages)} pages missing")

    if extra_pages:
        logger.warning("Extra pages in coverage (not expected range): %s", sorted(extra_pages))

    coverage_validated = len(missing_pages) == 0
    logger.info(
        "Coverage validated pages_processed=%s total_pages=%s",
        len(pages_processed),
        total_pages,
    )

    # 3. Validate all records have source_page_number (required for parallel mode)
    # Missing source_page_number indicates a batch ran in legacy mode by mistake
    missing_by_type: dict[str, int] = {}
    for rt in RECORD_TYPE_KEYS:
        missing = [i for i, r in enumerate(all_records[rt]) if "source_page_number" not in r]
        if missing:
            missing_by_type[rt] = len(missing)

    if missing_by_type:
        detail = ", ".join(f"{rt} missing: {count}" for rt, count in missing_by_type.items())
        error_msg = (
            f"Records missing source_page_number - batch may have run in legacy mode. "
            f"{detail}. "
            f"This indicates a misconfigured batch (output_s3_uri set but page_numbers missing)."
        )
        logger.error(error_msg)
        raise ValueError(error_msg)

    # 4. Sort by source_page_number to restore document order
    for rt in RECORD_TYPE_KEYS:
        all_records[rt].sort(key=lambda x: x["source_page_number"])

    # 5. Strip source_page_number from final output
    # source_page_number is NOT part of the record schema - it's internal metadata
    for rt in RECORD_TYPE_KEYS:
        for record in all_records[rt]:
            record.pop("source_page_number", None)

    # 6. Run record auditor (prepare + audit)
    confidence_threshold = float(os.environ.get("VALIDATION_CONFIDENCE_THRESHOLD", "0.6"))
    audit_summary = audit_records(all_records, confidence_threshold)

    # 7. Build final output as ExtractionEnvelope
    final_output = {
        "schema_version": SCHEMA_VERSION,
        "report_family": report_family,
        "ads": all_records["ads"],
        "sbs": all_records["sbs"],
        "inspections": all_records["inspections"],
        "components": all_records["components"],
        "others": all_records["others"],
        "metadata": {
            "total_pages": total_pages,
            "pages_processed": len(pages_processed),
            "total_ads": len(all_records["ads"]),
            "total_sbs": len(all_records["sbs"]),
            "total_inspections": len(all_records["inspections"]),
            "total_components": len(all_records["components"]),
            "total_others": len(all_records["others"]),
            "batches_aggregated": len(batch_output_uris),
            "batch_ids": batch_ids_seen,
            "coverage_validated": coverage_validated,
            "total_records_flagged": audit_summary["total_records_flagged"],
            "total_discrepancies": audit_summary["total_discrepancies"],
            "discrepancies_by_rule": audit_summary["discrepancies_by_rule"],
        },
    }

    # 8. Upload final output
    output_bucket, output_key = parse_s3_uri(output_s3_uri)

    s3.put_object(
        Bucket=output_bucket,
        Key=output_key,
        Body=json.dumps(final_output, indent=2),
        ContentType="application/json",
    )

    duration_seconds = time.monotonic() - start_time
    logger.info(
        "Final output uploaded to %s",
        output_s3_uri,
        extra={"duration_seconds": duration_seconds},
    )

    total_records = sum(len(all_records[rt]) for rt in RECORD_TYPE_KEYS)
    logger.info(
        "Totals records=%s ads=%s sbs=%s inspections=%s components=%s others=%s pages_processed=%s",
        total_records,
        len(all_records["ads"]),
        len(all_records["sbs"]),
        len(all_records["inspections"]),
        len(all_records["components"]),
        len(all_records["others"]),
        len(pages_processed),
    )

    # Emit progress: AggregateResults complete
    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.COMPLETED,
                step_name="AggregateResults",
                sequence=72,
                step_index=7,
                total_steps=TOTAL_PIPELINE_STEPS,
                message=f"Extraction complete: {total_records} records",
                details={
                    "total_ads": len(all_records["ads"]),
                    "total_sbs": len(all_records["sbs"]),
                    "total_inspections": len(all_records["inspections"]),
                    "total_components": len(all_records["components"]),
                    "total_others": len(all_records["others"]),
                    "pages_processed": len(pages_processed),
                    "output_s3_uri": output_s3_uri,
                },
            )
        )

    return {
        "status": "success",
        "output_s3_uri": output_s3_uri,
        "total_ads": len(all_records["ads"]),
        "total_sbs": len(all_records["sbs"]),
        "total_inspections": len(all_records["inspections"]),
        "total_components": len(all_records["components"]),
        "total_others": len(all_records["others"]),
        "pages_processed": len(pages_processed),
        "coverage_validated": coverage_validated,
    }
