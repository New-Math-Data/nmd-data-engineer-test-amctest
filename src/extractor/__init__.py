"""Extractor module for orchestrating report data extraction.

This module provides the main orchestration layer that combines Bedrock (LLM),
Textract (OCR/coordinates), and the prompt registry to extract structured
records from aviation reports.

Supports ADSI (ADs, SBs) and Status (inspections, components, other) report families.
"""

from __future__ import annotations

from src.extractor.exceptions import PageProcessingError
from src.extractor.exceptions import ParserError
from src.extractor.exceptions import SectionDetectionError
from src.extractor.page_processor import PageProcessor
from src.schemas.enums import ReportFamily
from src.schemas.page import PageExtractionResult
from src.schemas.records import ADRecord
from src.schemas.records import ExtractionMetadata
from src.schemas.records import SBRecord

__all__ = [
    "PageProcessor",
    "ReportFamily",
    "PageExtractionResult",
    "ADRecord",
    "SBRecord",
    "ExtractionMetadata",
    "ParserError",
    "PageProcessingError",
    "SectionDetectionError",
]
