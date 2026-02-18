"""Unified extraction envelope -- the final output schema for all report families.

This is the top-level structure written to S3 by AggregateResults. It uses
separate typed arrays so consumers can handle each record type independently
while maintaining a single, versioned output format.

Schema version history:
    2.0 - Unified envelope with all 5 record types and schema_version field.
"""

from __future__ import annotations

from pydantic import BaseModel
from pydantic import Field
from src.schemas.enums import ReportFamily
from src.schemas.records import ADRecord
from src.schemas.records import ComponentRecord
from src.schemas.records import InspectionRecord
from src.schemas.records import OtherRecord
from src.schemas.records import SBRecord

SCHEMA_VERSION = "2.0"

# Canonical record type keys -- the single source of truth for batch output
# and ExtractionEnvelope array names. Add new record types here.
RECORD_TYPE_KEYS = ("ads", "sbs", "inspections", "components", "others")


class ExtractionMetrics(BaseModel):
    """Aggregate metrics for the extraction pipeline run.

    Attributes:
        total_pages: Total pages in the source document.
        pages_processed: Number of pages actually processed.
        total_ads: Count of extracted AD records.
        total_sbs: Count of extracted SB records.
        total_inspections: Count of extracted Inspection records.
        total_components: Count of extracted Component records.
        total_others: Count of extracted Other records.
        batches_aggregated: Number of batch outputs merged.
        batch_ids: List of batch identifiers merged.
        coverage_validated: Whether page coverage passed validation.
        total_records_flagged: Records with at least one audit discrepancy.
        total_discrepancies: Total discrepancy count across all records.
        discrepancies_by_rule: Breakdown by rule key.
    """

    total_pages: int = Field(ge=0, description="Total pages in source document")
    pages_processed: int = Field(ge=0, description="Pages actually processed")
    total_ads: int = Field(default=0, ge=0, description="Count of AD records")
    total_sbs: int = Field(default=0, ge=0, description="Count of SB records")
    total_inspections: int = Field(default=0, ge=0, description="Count of Inspection records")
    total_components: int = Field(default=0, ge=0, description="Count of Component records")
    total_others: int = Field(default=0, ge=0, description="Count of Other records")
    batches_aggregated: int = Field(default=0, ge=0, description="Number of batches merged")
    batch_ids: list[str] = Field(default_factory=list, description="Batch identifiers")
    coverage_validated: bool = Field(default=False, description="Page coverage validated")

    # Audit summary
    total_records_flagged: int = Field(
        default=0,
        ge=0,
        description="Records with at least one audit discrepancy",
    )
    total_discrepancies: int = Field(
        default=0,
        ge=0,
        description="Total discrepancy count across all records",
    )
    discrepancies_by_rule: dict[str, int] = Field(
        default_factory=dict,
        description="Discrepancy count by rule key",
    )


class ExtractionEnvelope(BaseModel):
    """Unified extraction output envelope.

    Contains all record types in separate arrays with empty lists for
    non-applicable types. For example, an ADSI report will have populated
    ads/sbs but empty inspections/components/others.

    Attributes:
        schema_version: Output schema version for forward compatibility.
        report_family: Which report family produced this output.
        ads: Extracted Airworthiness Directive records.
        sbs: Extracted Service Bulletin records.
        inspections: Extracted Inspection records.
        components: Extracted Component records.
        others: Extracted Other records.
        metadata: Aggregate extraction metrics.
    """

    schema_version: str = Field(default=SCHEMA_VERSION, description="Output schema version")
    report_family: ReportFamily = Field(description="Report family that produced this output")

    # Record arrays -- all present, empty list when not applicable
    ads: list[ADRecord] = Field(default_factory=list, description="Airworthiness Directives")
    sbs: list[SBRecord] = Field(default_factory=list, description="Service Bulletins")
    inspections: list[InspectionRecord] = Field(default_factory=list, description="Inspections")
    components: list[ComponentRecord] = Field(default_factory=list, description="Components")
    others: list[OtherRecord] = Field(default_factory=list, description="Other records")

    # Pipeline metadata
    metadata: ExtractionMetrics = Field(description="Aggregate extraction metrics")
