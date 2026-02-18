"""Canonical schema definitions for the extraction pipeline.

This package is the single source of truth for all data models used across
the pipeline (bedrock, extractor, tasks, lambdas, validation_harness).

Modules:
    enums: ReportFamily, RecordType, REPORT_FAMILY_RECORD_TYPES
    examples: FewShotExample
    pdf: BoundingBox, PDFLocation
    records: ADRecord, SBRecord, InspectionRecord, ComponentRecord, OtherRecord
    extraction: ExtractionEnvelope, ExtractionMetrics, SCHEMA_VERSION
    page: PageExtractionResult
"""

from src.schemas.enums import REPORT_FAMILY_RECORD_TYPES
from src.schemas.enums import RecordType
from src.schemas.enums import ReportFamily
from src.schemas.examples import FewShotExample
from src.schemas.extraction import RECORD_TYPE_KEYS
from src.schemas.extraction import SCHEMA_VERSION
from src.schemas.extraction import ExtractionEnvelope
from src.schemas.extraction import ExtractionMetrics
from src.schemas.page import PageExtractionResult
from src.schemas.pdf import BoundingBox
from src.schemas.pdf import PDFLocation
from src.schemas.records import ADRecord
from src.schemas.records import ComponentRecord
from src.schemas.records import ExtractionMetadata
from src.schemas.records import InspectionRecord
from src.schemas.records import OtherRecord
from src.schemas.records import SBRecord
from src.schemas.records import TokenUsage

__all__ = [
    # Enums
    "ReportFamily",
    "RecordType",
    "REPORT_FAMILY_RECORD_TYPES",
    # Examples
    "FewShotExample",
    # PDF location
    "BoundingBox",
    "PDFLocation",
    # Records
    "ADRecord",
    "SBRecord",
    "InspectionRecord",
    "ComponentRecord",
    "OtherRecord",
    "ExtractionMetadata",
    "TokenUsage",
    # Extraction envelope
    "ExtractionEnvelope",
    "ExtractionMetrics",
    "SCHEMA_VERSION",
    "RECORD_TYPE_KEYS",
    # Page-level
    "PageExtractionResult",
]
