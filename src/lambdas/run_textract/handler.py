"""RunTextract Lambda - Run Textract on a PDF and store results in S3.

This Lambda replaces the ECS Fargate task for Textract processing.
It processes a PDF with Textract (async mode with polling) and manages
a two-tier caching strategy (same-job S3 + cross-job DynamoDB).

Input (from Step Functions):
{
    "pdf_s3_uri": "s3://bucket/input/report.pdf",
    "cached_results_prefix": "s3://bucket/cached-results",
    "output_s3_prefix": "s3://bucket/output",     # optional
    "job_id": "abc-123",                           # for progress tracking
    "client_id": "client-456"                      # for progress tracking
}

Output:
{
    "status": "success",
    "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
    "total_pages": 42,
    "total_blocks": 3200
}
"""

import json
import os
from datetime import UTC
from datetime import datetime
from typing import Any

import boto3
from src.aws.client import AWSClientManager
from src.common.hashing import compute_sha256_from_stream
from src.common.logging import bind_job_context
from src.common.progress import TOTAL_PIPELINE_STEPS
from src.common.progress import JobStatus
from src.common.progress import ProgressEvent
from src.common.progress import create_publisher
from src.common.textract_cache import TextractCacheEntry
from src.common.textract_cache import get_cache_entry
from src.common.textract_cache import normalize_features
from src.common.textract_cache import put_cache_entry
from src.lambdas.shared.utils import configure_lambda_logging
from src.lambdas.shared.utils import parse_s3_uri
from src.textract import TextractOperationType
from src.textract import TextractService

logger = configure_lambda_logging()
publisher = create_publisher()


def handler(event: dict[str, Any], _context: Any) -> dict[str, Any]:
    """Process a PDF with Textract, leveraging two-tier caching.

    Raises on failure so Step Functions retry/catch policies trigger correctly.
    """
    pdf_s3_uri: str = event["pdf_s3_uri"]
    cached_results_prefix: str = event["cached_results_prefix"]
    job_id: str = event.get("job_id", "")
    client_id: str = event.get("client_id", "")
    bind_job_context(job_id, client_id)

    logger.info(
        "RunTextract Lambda invoked pdf_s3_uri=%s cached_results_prefix=%s",
        pdf_s3_uri,
        cached_results_prefix,
    )

    try:
        _emit_started(job_id, client_id)

        s3 = boto3.client("s3")  # type: ignore[attr-defined]
        features = _resolve_features()
        cache_version = int(os.environ.get("TEXTRACT_CACHE_VERSION", "1"))
        cache_table = os.environ.get("TEXTRACT_CACHE_TABLE_NAME", "")
        dynamodb = boto3.client("dynamodb") if cache_table else None  # type: ignore[attr-defined]

        textract_results_prefix = f"{cached_results_prefix.rstrip('/')}/textract_results"
        textract_raw_uri = f"{textract_results_prefix}/raw.json"
        textract_text_uri = f"{textract_results_prefix}/extracted.txt"
        textract_metadata_uri = f"{textract_results_prefix}/metadata.json"

        # Compute PDF hash for cache lookups
        pdf_hash = _compute_pdf_hash(s3, pdf_s3_uri)

        # ------------------------------------------------------------------
        # Tier 1: Same-job S3 cache
        # ------------------------------------------------------------------
        metadata = _load_metadata(s3, textract_metadata_uri)
        if (
            metadata
            and _metadata_matches(metadata, pdf_hash, cache_version, features)
            and _textract_outputs_exist(s3, textract_raw_uri, textract_text_uri)
        ):
            logger.info(
                "Cache hit: same-job pdf_hash=%s cache_version=%s",
                pdf_hash,
                cache_version,
            )
            raw_response = _load_raw_response(s3, textract_raw_uri)
            total_pages, total_blocks = _count_pages_and_blocks(raw_response)
            _emit_completed(job_id, client_id, total_pages, total_blocks)
            return _success(textract_raw_uri, total_pages, total_blocks)

        # ------------------------------------------------------------------
        # Tier 2: Cross-job DynamoDB cache
        # ------------------------------------------------------------------
        if cache_table and dynamodb:
            cached_entry = _lookup_cache_entry(
                dynamodb, pdf_hash, cache_version, features, cache_table
            )
            if cached_entry:
                logger.info(
                    "Cache hit: cross-job pdf_hash=%s source_prefix=%s",
                    pdf_hash,
                    cached_entry.s3_prefix,
                )
                copied = _copy_textract_results(s3, cached_entry.s3_prefix, textract_results_prefix)
                if copied:
                    raw_response = _load_raw_response(s3, textract_raw_uri)
                    total_pages, total_blocks = _count_pages_and_blocks(raw_response)
                    _emit_completed(job_id, client_id, total_pages, total_blocks)
                    return _success(textract_raw_uri, total_pages, total_blocks)
                logger.warning("Cache copy failed, falling back to Textract invocation")

        # ------------------------------------------------------------------
        # Cache miss: invoke Textract
        # ------------------------------------------------------------------
        logger.info("Cache miss: invoking Textract features=%s", features)
        client_manager = AWSClientManager()
        textract_service = TextractService(client_manager)
        result = textract_service.process_s3_pdf(
            input_s3_uri=pdf_s3_uri,
            output_s3_uri=textract_results_prefix,
            operation_type=TextractOperationType.ANALYZE_ASYNC,
            features=features,
        )

        raw_response = result.raw_response
        total_pages, total_blocks = _count_pages_and_blocks(raw_response)

        logger.info(
            "Textract completed total_pages=%s total_blocks=%s",
            total_pages,
            total_blocks,
        )

        # Persist metadata and update DynamoDB cache index
        _write_metadata(
            s3,
            textract_metadata_uri,
            pdf_hash,
            cache_version,
            features,
            pdf_s3_uri,
        )
        _upsert_cache_entry(
            dynamodb,
            pdf_hash,
            cache_version,
            features,
            textract_results_prefix,
            pdf_s3_uri,
            table_name=cache_table,
        )

        _emit_completed(job_id, client_id, total_pages, total_blocks)
        return _success(textract_raw_uri, total_pages, total_blocks)

    except Exception as exc:
        logger.error("Textract processing failed error=%s", exc, exc_info=True)
        raise


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _success(textract_s3_uri: str, total_pages: int, total_blocks: int) -> dict[str, Any]:
    return {
        "status": "success",
        "textract_s3_uri": textract_s3_uri,
        "total_pages": total_pages,
        "total_blocks": total_blocks,
    }


def _resolve_features() -> list[str]:
    raw = os.environ.get("TEXTRACT_FEATURES", "TABLES,FORMS,LAYOUT")
    return normalize_features([f.strip() for f in raw.split(",")])


def _compute_pdf_hash(s3: Any, pdf_s3_uri: str) -> str:
    bucket, key = parse_s3_uri(pdf_s3_uri)
    response = s3.get_object(Bucket=bucket, Key=key)
    return compute_sha256_from_stream(response["Body"])


def _load_metadata(s3: Any, metadata_uri: str) -> dict[str, Any] | None:
    bucket, key = parse_s3_uri(metadata_uri)
    try:
        response = s3.get_object(Bucket=bucket, Key=key)
        return json.loads(response["Body"].read())
    except Exception:
        return None


def _metadata_matches(
    metadata: dict[str, Any],
    pdf_hash: str,
    cache_version: int,
    features: list[str],
) -> bool:
    if metadata.get("pdf_hash") != pdf_hash:
        return False
    if metadata.get("cache_version") != cache_version:
        return False
    cached_features = normalize_features(metadata.get("textract_features", []))
    return cached_features == normalize_features(features)


def _textract_outputs_exist(s3: Any, textract_raw_uri: str, textract_text_uri: str) -> bool:
    return _s3_object_exists(s3, textract_raw_uri) and _s3_object_exists(s3, textract_text_uri)


def _s3_object_exists(s3: Any, s3_uri: str) -> bool:
    bucket, key = parse_s3_uri(s3_uri)
    try:
        s3.head_object(Bucket=bucket, Key=key)
        return True
    except Exception:
        return False


def _load_raw_response(s3: Any, textract_raw_uri: str) -> dict[str, Any]:
    bucket, key = parse_s3_uri(textract_raw_uri)
    response = s3.get_object(Bucket=bucket, Key=key)
    return json.loads(response["Body"].read())


def _count_pages_and_blocks(raw_response: dict[str, Any]) -> tuple[int, int]:
    blocks = raw_response.get("Blocks", [])
    page_nums = {block["Page"] for block in blocks if "Page" in block}
    total_pages = len(page_nums) if page_nums else 1
    return total_pages, len(blocks)


def _write_metadata(
    s3: Any,
    metadata_uri: str,
    pdf_hash: str,
    cache_version: int,
    features: list[str],
    source_pdf_s3_uri: str,
) -> None:
    metadata = {
        "pdf_hash": pdf_hash,
        "cache_version": cache_version,
        "textract_features": features,
        "created_at": datetime.now(UTC).isoformat(),
        "source_pdf_s3_uri": source_pdf_s3_uri,
    }
    bucket, key = parse_s3_uri(metadata_uri)
    s3.put_object(
        Bucket=bucket,
        Key=key,
        Body=json.dumps(metadata, indent=2).encode("utf-8"),
        ContentType="application/json",
    )


def _lookup_cache_entry(
    dynamodb: Any,
    pdf_hash: str,
    cache_version: int,
    features: list[str],
    table_name: str,
) -> TextractCacheEntry | None:
    try:
        entry = get_cache_entry(dynamodb, table_name, pdf_hash)
    except Exception as exc:
        logger.warning("Textract cache lookup failed error=%s pdf_hash=%s", exc, pdf_hash)
        return None
    if not entry:
        return None
    if entry.cache_version != cache_version:
        return None
    if normalize_features(entry.textract_features) != normalize_features(features):
        return None
    return entry


def _copy_textract_results(s3: Any, source_prefix: str, destination_prefix: str) -> bool:
    filenames = ("raw.json", "extracted.txt", "metadata.json")
    for filename in filenames:
        source_uri = f"{source_prefix.rstrip('/')}/{filename}"
        dest_uri = f"{destination_prefix.rstrip('/')}/{filename}"
        source_bucket, source_key = parse_s3_uri(source_uri)
        dest_bucket, dest_key = parse_s3_uri(dest_uri)
        try:
            s3.head_object(Bucket=source_bucket, Key=source_key)
            s3.copy_object(
                Bucket=dest_bucket,
                Key=dest_key,
                CopySource={"Bucket": source_bucket, "Key": source_key},
            )
        except Exception as exc:
            logger.warning("Cache copy failed source_uri=%s error=%s", source_uri, exc)
            return False
    logger.info(
        "Cache copy succeeded source=%s dest=%s",
        source_prefix,
        destination_prefix,
    )
    return True


def _upsert_cache_entry(
    dynamodb: Any | None,
    pdf_hash: str,
    cache_version: int,
    features: list[str],
    textract_results_prefix: str,
    source_pdf_s3_uri: str,
    table_name: str = "",
) -> None:
    if not dynamodb or not table_name:
        return
    entry = TextractCacheEntry(
        pdf_hash=pdf_hash,
        cache_version=cache_version,
        textract_features=normalize_features(features),
        s3_prefix=textract_results_prefix,
        created_at=datetime.now(UTC).isoformat(),
        source_pdf_s3_uri=source_pdf_s3_uri,
    )
    try:
        put_cache_entry(dynamodb, table_name, entry)
    except Exception as exc:
        logger.warning("Textract cache upsert failed error=%s pdf_hash=%s", exc, pdf_hash)


# ---------------------------------------------------------------------------
# Progress events
# ---------------------------------------------------------------------------


def _emit_started(job_id: str, client_id: str) -> None:
    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.STARTED,
                step_name="Textract",
                sequence=31,
                step_index=3,
                total_steps=TOTAL_PIPELINE_STEPS,
                message="Starting OCR analysis",
            )
        )


def _emit_completed(job_id: str, client_id: str, total_pages: int, total_blocks: int) -> None:
    if job_id and client_id:
        publisher.emit(
            ProgressEvent(
                job_id=job_id,
                client_id=client_id,
                status=JobStatus.COMPLETED,
                step_name="Textract",
                sequence=32,
                step_index=3,
                total_steps=TOTAL_PIPELINE_STEPS,
                message=f"OCR complete: {total_pages} pages, {total_blocks} blocks",
                details={
                    "total_pages": total_pages,
                    "total_blocks": total_blocks,
                },
            )
        )
