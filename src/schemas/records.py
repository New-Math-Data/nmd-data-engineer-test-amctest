"""Canonical record type models for all report families.

These are the single source of truth for record definitions. All modules
(bedrock, extractor, tasks, lambdas) should reference these models rather
than defining their own duplicates.

Record types:
    ADSI family:  ADRecord, SBRecord
    Status family: InspectionRecord, ComponentRecord, OtherRecord
"""

from __future__ import annotations

from pydantic import BaseModel
from pydantic import Field
from src.schemas.pdf import PDFLocation

# ---------------------------------------------------------------------------
# Token usage (generic, not bedrock-specific)
# ---------------------------------------------------------------------------


class TokenUsage(BaseModel):
    """Token usage from a single LLM invocation.

    Attributes:
        input_tokens: Number of input tokens consumed.
        output_tokens: Number of output tokens generated.
        cache_creation_input_tokens: Tokens written to cache (provider-specific).
        cache_read_input_tokens: Tokens read from cache (provider-specific).
    """

    input_tokens: int = Field(default=0, ge=0, description="Number of input tokens")
    output_tokens: int = Field(default=0, ge=0, description="Number of output tokens")
    cache_creation_input_tokens: int = Field(default=0, ge=0, description="Tokens written to cache")
    cache_read_input_tokens: int = Field(default=0, ge=0, description="Tokens read from cache")


# ---------------------------------------------------------------------------
# Shared metadata (attached during extraction, not from LLM output)
# ---------------------------------------------------------------------------


class ExtractionMetadata(BaseModel):
    """Metadata about the extraction process for a single record.

    Attributes:
        llm_confidence: LLM self-reported confidence (0.0-1.0).
        textract_match_confidence: Average Textract match confidence (0.0-1.0).
        verified: Whether the record passed all validation checks.
        discrepancies: Validation discrepancies found during enrichment.
    """

    llm_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    textract_match_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    verified: bool = Field(default=False)
    discrepancies: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# ADSI report family records
# ---------------------------------------------------------------------------


class ADRecord(BaseModel):
    """Airworthiness Directive record.

    15 extraction fields. Case-sensitive values: regulatory_authority,
    compliance_status. See AD_SI Report Field Mapping for full spec.
    """

    # Required
    ad_number: str = Field(description="AD number")
    search_keyword: str = Field(description="Search keyword")

    # Optional extraction fields
    description: str | None = Field(default=None, description="AD description")
    regulatory_authority: str | None = Field(
        default=None,
        description="Regulatory authority (FAA, TCCA, EASA, CAA-UK, ANAC, CASA) - CASE SENSITIVE",
    )
    amendment: str | None = Field(default=None, description="Amendment (format: 39-xxxxx)")
    effective_date: str | None = Field(default=None, description="Effective date")
    compliance_date: str | None = Field(default=None, description="Compliance date")
    compliance_hours: float | None = Field(default=None, description="Compliance hours")
    compliance_cycles: float | None = Field(default=None, description="Compliance cycles")
    recurring: str | None = Field(default=None, description="Recurring (Yes/No)")
    next_due_date: str | None = Field(default=None, description="Next due date")
    next_due_hours: float | None = Field(default=None, description="Next due hours")
    next_due_cycles: float | None = Field(default=None, description="Next due cycles")
    method_of_compliance: str | None = Field(default=None, description="Method of compliance")
    compliance_status: str | None = Field(
        default=None,
        description=(
            "Compliance status - CASE SENSITIVE "
            "(Open, Complied With, Recurring, N/A, Superseded, Terminated, Deferred)"
        ),
    )

    # Enrichment metadata (populated post-extraction, not by LLM)
    pdf_locations: dict[str, PDFLocation] = Field(
        default_factory=dict, description="Field name to PDFLocation mapping"
    )
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


class SBRecord(BaseModel):
    """Service Bulletin record.

    11 extraction fields. Case-sensitive values: sb_type, compliance_status.
    See AD_SI Report Field Mapping for full spec.
    """

    # Required
    sb_number: str = Field(description="SB number")
    search_keyword: str = Field(description="Search keyword")

    # Optional extraction fields
    description: str | None = Field(default=None, description="SB description")
    sb_type: str | None = Field(
        default=None,
        description=(
            "SB type - CASE SENSITIVE "
            "(Mandatory, Recommended, Informational, Optional, Alert, Temporary)"
        ),
    )
    compliance_date: str | None = Field(default=None, description="Compliance date")
    compliance_hours: float | None = Field(default=None, description="Compliance hours")
    compliance_cycles: float | None = Field(default=None, description="Compliance cycles")
    next_due_date: str | None = Field(default=None, description="Next due date")
    next_due_hours: float | None = Field(default=None, description="Next due hours")
    next_due_cycles: float | None = Field(default=None, description="Next due cycles")
    compliance_status: str | None = Field(
        default=None,
        description=(
            "Compliance status - CASE SENSITIVE "
            "(Open, Complied With, Recurring, N/A, Superseded, Terminated, Deferred)"
        ),
    )

    # Enrichment metadata
    pdf_locations: dict[str, PDFLocation] = Field(
        default_factory=dict, description="Field name to PDFLocation mapping"
    )
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


# ---------------------------------------------------------------------------
# Status report family records
# ---------------------------------------------------------------------------


class InspectionRecord(BaseModel):
    """Inspection record from a status report.

    12 extraction fields. Inspections are identified by the absence of
    part_number/serial_number and the presence of compliance/interval data.
    Newer reports (2025+) label them as "Service" sections.

    The inspection_name holds the full description value; it is
    auto-truncated to 50 characters by prepare_records() post-extraction.
    The search_keyword and task_code both hold the task code value
    (strip trailing "(s)" if present).
    """

    # Required
    inspection_name: str = Field(description="Inspection name")
    search_keyword: str = Field(description="Task code (strip trailing '(s)' if present)")
    task_code: str | None = Field(
        default=None, description="Task code (same value as search_keyword)"
    )

    # Optional extraction fields
    description: str | None = Field(default=None, description="Full description")
    compliance_date: str | None = Field(default=None, description="Compliance date")
    compliance_hours: float | None = Field(default=None, description="Compliance hours")
    compliance_cycles: float | None = Field(default=None, description="Compliance cycles")
    next_due_date: str | None = Field(
        default=None, description="Next due date (strip trailing '(M)' if present)"
    )
    next_due_hours: float | None = Field(
        default=None, description="Next due hours (strip trailing '(M)' if present)"
    )
    next_due_cycles: float | None = Field(
        default=None, description="Next due cycles (strip trailing '(M)' if present)"
    )
    ata_chapter: str | None = Field(
        default=None,
        description="ATA chapter (2-digit, e.g. '23', '05')",
    )
    notes: str | None = Field(default=None, description="Notes")

    # Enrichment metadata
    pdf_locations: dict[str, PDFLocation] = Field(
        default_factory=dict, description="Field name to PDFLocation mapping"
    )
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


class ComponentRecord(BaseModel):
    """Component record from a status report.

    15 extraction fields. Components are identified by having
    part_number and/or serial_number populated. Newer reports (2025+)
    label them as "Component" sections.

    The component_name holds the full description value; it is
    auto-truncated to 50 characters by prepare_records() post-extraction.
    The search_keyword and task_code both hold the task code value
    (strip trailing "(s)" if present).
    Life_limited is inferred differently by vendor -- see field mapping doc.
    """

    # Required
    component_name: str = Field(description="Component name")
    search_keyword: str = Field(description="Task code (strip trailing '(s)' if present)")
    task_code: str | None = Field(
        default=None, description="Task code (same value as search_keyword)"
    )

    # Optional extraction fields
    description: str | None = Field(default=None, description="Full description")
    part_number: str | None = Field(default=None, description="Part number")
    serial_number: str | None = Field(default=None, description="Serial number")
    life_limited: str | None = Field(
        default=None,
        description="Life limited (Yes/No) - vendor-dependent inference",
    )
    compliance_date: str | None = Field(default=None, description="Compliance date")
    compliance_hours: float | None = Field(default=None, description="Compliance hours")
    compliance_cycles: float | None = Field(default=None, description="Compliance cycles")
    next_due_date: str | None = Field(
        default=None, description="Next due date (strip trailing '(M)' if present)"
    )
    next_due_hours: float | None = Field(
        default=None, description="Next due hours (strip trailing '(M)' if present)"
    )
    next_due_cycles: float | None = Field(
        default=None, description="Next due cycles (strip trailing '(M)' if present)"
    )
    ata_chapter: str | None = Field(
        default=None,
        description="ATA chapter (2-digit, e.g. '23', '05')",
    )
    notes: str | None = Field(default=None, description="Notes")

    # Enrichment metadata
    pdf_locations: dict[str, PDFLocation] = Field(
        default_factory=dict, description="Field name to PDFLocation mapping"
    )
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)


class OtherRecord(BaseModel):
    """Catch-all record for items that don't fit inspection, component, AD, or SB.

    4 extraction fields. Rarely used -- only for miscellaneous items in
    status reports.
    """

    # Required
    name: str = Field(description="Record name")
    search_keyword: str = Field(description="Search keyword")

    # Optional extraction fields
    description: str | None = Field(default=None, description="Description")
    notes: str | None = Field(default=None, description="Notes")

    # Enrichment metadata
    pdf_locations: dict[str, PDFLocation] = Field(
        default_factory=dict, description="Field name to PDFLocation mapping"
    )
    extraction_metadata: ExtractionMetadata = Field(default_factory=ExtractionMetadata)
