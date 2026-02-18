"""Convert raw Bedrock results to canonical PageExtractionResult.

This module is the boundary between bedrock's raw JSON output and the
domain-typed models in src/schemas/. It handles:
- Mapping raw dict fields to the correct record models based on report_family
- Extracting llm_confidence into ExtractionMetadata
- Coercing incomplete_entries to strings
"""

from __future__ import annotations

import logging
from typing import Any

from src.bedrock.models import RawExtractionResult
from src.schemas.enums import ReportFamily
from src.schemas.page import PageExtractionResult
from src.schemas.records import ADRecord
from src.schemas.records import ComponentRecord
from src.schemas.records import ExtractionMetadata
from src.schemas.records import InspectionRecord
from src.schemas.records import OtherRecord
from src.schemas.records import SBRecord

logger = logging.getLogger(__name__)


def _extract_metadata(data: dict[str, Any]) -> ExtractionMetadata:
    """Extract llm_confidence from a record dict and return ExtractionMetadata.

    Pops llm_confidence from ``data`` so it doesn't leak into the record
    model as an unexpected keyword argument.
    """
    confidence = data.pop("llm_confidence", 0.0)
    return ExtractionMetadata(
        llm_confidence=confidence,
        textract_match_confidence=0.0,
        verified=False,
    )


def _convert_ads(raw_ads: list[dict[str, Any]]) -> list[ADRecord]:
    """Convert raw AD dicts to ADRecord models."""
    records = []
    for raw in raw_ads:
        data = dict(raw)  # shallow copy to avoid mutating parsed_data
        metadata = _extract_metadata(data)
        try:
            records.append(ADRecord(**data, extraction_metadata=metadata))
        except Exception:
            logger.warning("Failed to convert AD record", extra={"raw": raw}, exc_info=True)
    return records


def _convert_sbs(raw_sbs: list[dict[str, Any]]) -> list[SBRecord]:
    """Convert raw SB dicts to SBRecord models."""
    records = []
    for raw in raw_sbs:
        data = dict(raw)
        metadata = _extract_metadata(data)
        try:
            records.append(SBRecord(**data, extraction_metadata=metadata))
        except Exception:
            logger.warning("Failed to convert SB record", extra={"raw": raw}, exc_info=True)
    return records


def _convert_inspections(raw_list: list[dict[str, Any]]) -> list[InspectionRecord]:
    """Convert raw inspection dicts to InspectionRecord models."""
    records = []
    for raw in raw_list:
        data = dict(raw)
        metadata = _extract_metadata(data)
        try:
            records.append(InspectionRecord(**data, extraction_metadata=metadata))
        except Exception:
            logger.warning("Failed to convert Inspection record", extra={"raw": raw}, exc_info=True)
    return records


def _convert_components(raw_list: list[dict[str, Any]]) -> list[ComponentRecord]:
    """Convert raw component dicts to ComponentRecord models."""
    records = []
    for raw in raw_list:
        data = dict(raw)
        metadata = _extract_metadata(data)
        try:
            records.append(ComponentRecord(**data, extraction_metadata=metadata))
        except Exception:
            logger.warning("Failed to convert Component record", extra={"raw": raw}, exc_info=True)
    return records


def _convert_others(raw_list: list[dict[str, Any]]) -> list[OtherRecord]:
    """Convert raw other dicts to OtherRecord models."""
    records = []
    for raw in raw_list:
        data = dict(raw)
        metadata = _extract_metadata(data)
        try:
            records.append(OtherRecord(**data, extraction_metadata=metadata))
        except Exception:
            logger.warning("Failed to convert Other record", extra={"raw": raw}, exc_info=True)
    return records


def convert_raw_to_page_result(
    raw: RawExtractionResult,
    report_family: ReportFamily,
    textract_blocks_count: int = 0,
    processing_time_ms: float | None = None,
) -> PageExtractionResult:
    """Convert a RawExtractionResult to a canonical PageExtractionResult.

    Args:
        raw: Raw result from Bedrock (parsed JSON + token usage).
        report_family: Determines which record arrays to populate.
        textract_blocks_count: Number of Textract blocks used (0 if standard mode).
        processing_time_ms: Wall-clock time for this page.

    Returns:
        PageExtractionResult with typed record arrays.

    Raises:
        ValueError: If report_family is not supported.
    """
    data = raw.parsed_data

    # Coerce incomplete_entries to strings (LLM sometimes returns objects)
    raw_incomplete = data.get("incomplete_entries", [])
    incomplete = [str(item) if not isinstance(item, str) else item for item in raw_incomplete]

    if report_family == ReportFamily.ADSI:
        return PageExtractionResult(
            page_num=raw.page_num,
            ads=_convert_ads(data.get("ads", [])),
            sbs=_convert_sbs(data.get("sbs", [])),
            incomplete_entries=incomplete,
            raw_response=raw.raw_response,
            processing_time_ms=processing_time_ms,
            textract_blocks_count=textract_blocks_count,
            token_usage=raw.token_usage,
        )

    if report_family == ReportFamily.STATUS:
        return PageExtractionResult(
            page_num=raw.page_num,
            ads=_convert_ads(data.get("ads", [])),
            sbs=_convert_sbs(data.get("sbs", [])),
            inspections=_convert_inspections(data.get("inspections", [])),
            components=_convert_components(data.get("components", [])),
            others=_convert_others(data.get("others", [])),
            incomplete_entries=incomplete,
            raw_response=raw.raw_response,
            processing_time_ms=processing_time_ms,
            textract_blocks_count=textract_blocks_count,
            token_usage=raw.token_usage,
        )

    raise ValueError(f"Unsupported report_family: {report_family}")
