"""Print a sample ExtractionEnvelope as formatted JSON for presentations."""

import json

from src.schemas.enums import ReportFamily
from src.schemas.extraction import ExtractionEnvelope
from src.schemas.extraction import ExtractionMetrics
from src.schemas.records import (
    ADRecord,
    ComponentRecord,
    ExtractionMetadata,
    InspectionRecord,
    OtherRecord,
    SBRecord,
)
from src.schemas.pdf import BoundingBox, PDFLocation

# -- Sample enrichment metadata reused across records -----------------------

_pdf_loc = PDFLocation(
    page=3,
    bounding_box=BoundingBox(top=0.12, left=0.05, width=0.40, height=0.02),
    textract_block_id="blk-abc123",
    matched_text="2024-01-0042",
)

_extraction_meta = ExtractionMetadata(
    llm_confidence=0.95,
    textract_match_confidence=0.91,
    verified=True,
    discrepancies=[],
)

_flagged_meta = ExtractionMetadata(
    llm_confidence=0.72,
    textract_match_confidence=0.65,
    verified=False,
    discrepancies=["date_format_mismatch", "hours_range_outlier"],
)

# -- Sample records ---------------------------------------------------------

sample_ad = ADRecord(
    ad_number="2024-01-0042",
    search_keyword="2024-01-0042",
    description="Inspection of engine mount bolts for fatigue cracking",
    regulatory_authority="FAA",
    amendment="39-21842",
    effective_date="2024-03-15",
    compliance_date="2024-06-01",
    compliance_hours=1250.0,
    compliance_cycles=None,
    recurring="Yes",
    next_due_date="2025-06-01",
    next_due_hours=2500.0,
    next_due_cycles=None,
    method_of_compliance="Visual inspection per manufacturer SB 72-0198",
    compliance_status="Recurring",
    pdf_locations={"ad_number": _pdf_loc},
    extraction_metadata=_extraction_meta,
)

sample_sb = SBRecord(
    sb_number="SB 72-0198",
    search_keyword="72-0198",
    description="Engine mount bolt inspection and replacement procedure",
    sb_type="Mandatory",
    compliance_date="2024-05-20",
    compliance_hours=1200.0,
    compliance_cycles=None,
    next_due_date=None,
    next_due_hours=None,
    next_due_cycles=None,
    compliance_status="Complied With",
    pdf_locations={"sb_number": _pdf_loc},
    extraction_metadata=_extraction_meta,
)

sample_inspection = InspectionRecord(
    inspection_name="Main rotor blade fatigue inspection",
    search_keyword="62-010-01",
    task_code="62-010-01",
    description="Main rotor blade fatigue inspection per AMM 62-010-01",
    compliance_date="2024-08-10",
    compliance_hours=3200.5,
    compliance_cycles=1500.0,
    next_due_date="2025-08-10",
    next_due_hours=4200.5,
    next_due_cycles=2000.0,
    ata_chapter="62",
    notes=None,
    pdf_locations={"inspection_name": _pdf_loc},
    extraction_metadata=_extraction_meta,
)

sample_component = ComponentRecord(
    component_name="Starter-Generator",
    search_keyword="24-100-01",
    task_code="24-100-01",
    description="Starter-Generator overhaul and replacement",
    part_number="23088-001-03",
    serial_number="SG-44210",
    life_limited="Yes",
    compliance_date="2023-11-15",
    compliance_hours=2800.0,
    compliance_cycles=1200.0,
    next_due_date="2026-11-15",
    next_due_hours=5800.0,
    next_due_cycles=3200.0,
    ata_chapter="24",
    notes="Replaced at 2800 hrs per OEM TBO",
    pdf_locations={"component_name": _pdf_loc},
    extraction_metadata=_flagged_meta,
)

sample_other = OtherRecord(
    name="Miscellaneous service letter",
    search_keyword="SL-2024-007",
    description="Informational service letter regarding paint scheme update",
    notes="No action required",
    pdf_locations={},
    extraction_metadata=_extraction_meta,
)

# -- Assemble envelope ------------------------------------------------------

envelope = ExtractionEnvelope(
    report_family=ReportFamily.STATUS,
    ads=[sample_ad],
    sbs=[sample_sb],
    inspections=[sample_inspection],
    components=[sample_component],
    others=[sample_other],
    metadata=ExtractionMetrics(
        total_pages=42,
        pages_processed=38,
        total_ads=1,
        total_sbs=1,
        total_inspections=1,
        total_components=1,
        total_others=1,
        batches_aggregated=3,
        batch_ids=["batch-001", "batch-002", "batch-003"],
        coverage_validated=True,
        total_records_flagged=1,
        total_discrepancies=2,
        discrepancies_by_rule={
            "date_format_mismatch": 1,
            "hours_range_outlier": 1,
        },
    ),
)

if __name__ == "__main__":
    print(json.dumps(envelope.model_dump(mode="json"), indent=2))
