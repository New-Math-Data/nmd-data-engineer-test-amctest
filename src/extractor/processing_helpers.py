"""Shared utilities for page processors.

Contains Textract-related helper functions used by PageProcessor.
Record conversion is now handled by src.extractor.result_converter.
"""

from __future__ import annotations

import logging
import uuid
from typing import Any

from src.aws.client import AWSClientManager
from src.common.settings import Settings
from src.common.timing import log_timing
from src.extractor.exceptions import PageProcessingError
from src.textract.models import TextractOperationType
from src.textract.service import TextractService

logger = logging.getLogger(__name__)


def map_operation_type(operation_type: str) -> TextractOperationType:
    """Map string operation type to TextractOperationType enum.

    Args:
        operation_type: String operation type ("detect_text", "analyze_document", "analyze_async")

    Returns:
        TextractOperationType enum value

    Raises:
        PageProcessingError: If operation type is invalid
    """
    mapping = {
        "detect_text": TextractOperationType.DETECT_TEXT,
        "analyze_document": TextractOperationType.ANALYZE_DOCUMENT,
        "analyze_async": TextractOperationType.ANALYZE_ASYNC,
    }

    if operation_type not in mapping:
        raise PageProcessingError(
            f"Invalid operation type '{operation_type}'. Must be one of: {', '.join(mapping.keys())}"
        )

    return mapping[operation_type]


def get_textract_blocks(
    cached_blocks: dict[int, list[dict[str, Any]]] | None,
    pdf_bytes: bytes,
    page_num: int,
    client_manager: AWSClientManager,
    textract_service: TextractService,
    settings: Settings,
    operation_type: str | None = None,
    features: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Get Textract blocks from cache or by fetching per-page.

    Args:
        cached_blocks: Optional pre-fetched blocks by page number
        pdf_bytes: PDF content as bytes
        page_num: Page number (1-indexed)
        client_manager: AWS client manager
        textract_service: Textract service instance
        settings: Application settings
        operation_type: Optional Textract operation type override
        features: Optional Textract features override

    Returns:
        List of Textract blocks for the specified page

    Raises:
        PageProcessingError: If Textract processing fails
    """
    # Check cache first (batch mode)
    if cached_blocks is not None:
        if page_num in cached_blocks:
            blocks = cached_blocks[page_num]
            logger.debug(
                "Using cached Textract blocks",
                extra={"page_num": page_num, "blocks_count": len(blocks)},
            )
            return blocks
        else:
            logger.warning(
                "Page not found in Textract cache",
                extra={
                    "page_num": page_num,
                    "cached_pages": list(cached_blocks.keys()),
                },
            )
            # Fall through to per-page processing

    # No cache available, fetch per-page
    return fetch_textract_per_page(
        pdf_bytes, page_num, client_manager, textract_service, settings, operation_type, features
    )


@log_timing("Per-page Textract processing")
def fetch_textract_per_page(
    pdf_bytes: bytes,
    page_num: int,
    client_manager: AWSClientManager,
    textract_service: TextractService,
    settings: Settings,
    operation_type: str | None = None,
    features: list[str] | None = None,
) -> list[dict[str, Any]]:
    """Fetch Textract blocks for a single page (per-page mode).

    Uploads PDF to temporary S3 location, calls Textract, and returns blocks.
    """
    try:
        # Use configured defaults if not overridden
        op_type = operation_type or settings.textract_operation_type
        features_list = (
            features
            if features is not None
            else [feature.strip() for feature in settings.textract_features.split(",")]
        )

        # Map string operation type to enum
        operation_type_enum = map_operation_type(op_type)

        # Generate unique S3 key for this page
        unique_id = uuid.uuid4().hex[:8]
        temp_bucket = settings.textract_input_bucket
        s3_key = f"temp/page_{page_num}_{unique_id}.pdf"
        s3_uri = f"s3://{temp_bucket}/{s3_key}"

        # Output location for Textract results
        output_bucket = settings.textract_output_bucket
        output_s3_uri = f"s3://{output_bucket}/temp/{unique_id}"

        logger.debug(
            "Uploading page to S3 for Textract",
            extra={
                "page_num": page_num,
                "s3_uri": s3_uri,
                "operation_type": op_type,
                "features": features_list,
            },
        )

        # Upload PDF to S3
        s3_client = client_manager.get_client("s3")
        s3_client.put_object(
            Bucket=temp_bucket,
            Key=s3_key,
            Body=pdf_bytes,
            ContentType="application/pdf",
        )

        # Process with Textract
        logger.debug(f"Calling Textract (s3_uri: {s3_uri})")
        result = textract_service.process_s3_pdf(
            input_s3_uri=s3_uri,
            output_s3_uri=output_s3_uri,
            operation_type=operation_type_enum,
            features=features_list,
        )

        # Extract blocks from response
        blocks = result.raw_response.get("Blocks", [])

        logger.debug(
            "Textract processing completed",
            extra={
                "page_num": page_num,
                "blocks_count": len(blocks),
                "status": result.status,
            },
        )

        # Clean up temporary S3 file
        try:
            s3_client.delete_object(Bucket=temp_bucket, Key=s3_key)
        except Exception as e:
            logger.warning(
                "Failed to delete temporary S3 file",
                extra={"s3_key": s3_key, "error": str(e)},
            )

        return blocks

    except Exception as e:
        logger.error(
            "Textract processing failed",
            extra={"page_num": page_num, "error": str(e)},
            exc_info=True,
        )
        raise PageProcessingError(f"Failed to get Textract blocks for page {page_num}: {e}") from e
