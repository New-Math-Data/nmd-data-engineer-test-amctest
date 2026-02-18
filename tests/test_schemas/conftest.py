"""Schema-specific test fixtures."""

from __future__ import annotations

import pytest
from src.schemas.records import ADRecord
from src.schemas.records import ComponentRecord
from src.schemas.records import ExtractionMetadata
from src.schemas.records import InspectionRecord
from src.schemas.records import OtherRecord
from src.schemas.records import SBRecord


@pytest.fixture
def sample_extraction_metadata() -> ExtractionMetadata:
    """Create sample extraction metadata."""
    return ExtractionMetadata(
        llm_confidence=0.95,
        textract_match_confidence=0.85,
        verified=True,
    )


@pytest.fixture
def sample_ad_record() -> ADRecord:
    """Create a sample AD record with all fields populated."""
    return ADRecord(
        ad_number="2022-02-15 PARA (G)",
        description="Wing spar inspection required",
        regulatory_authority="FAA",
        search_keyword="2022-02-15 PARA (G)",
        amendment="39-12345",
        effective_date="15-JAN-2022",
        compliance_date="20-MAR-2023",
        compliance_hours=1250.5,
        compliance_cycles=450,
        recurring="No",
        method_of_compliance="COMPLIED WITH",
        compliance_status="Complied With",
    )


@pytest.fixture
def sample_sb_record() -> SBRecord:
    """Create a sample SB record with all fields populated."""
    return SBRecord(
        sb_number="ASL560XL-72-19",
        description="Engine maintenance procedure update",
        search_keyword="ASL560XL-72-19",
        sb_type="Mandatory",
        compliance_date="12-MAR-2021",
        compliance_hours=5234.5,
        compliance_cycles=1234,
        compliance_status="Complied With",
    )


@pytest.fixture
def sample_inspection_record() -> InspectionRecord:
    """Create a sample Inspection record."""
    return InspectionRecord(
        inspection_name="Phase 1 Airframe Inspection per AMM Ch",
        search_keyword="120001-001",
        task_code="120001-001",
        description="Phase 1 Airframe Inspection per AMM Chapter 5",
        compliance_date="15-JAN-2024",
        compliance_hours=5200.0,
        compliance_cycles=2100,
        next_due_date="15-JAN-2025",
        next_due_hours=6200.0,
        next_due_cycles=2600,
        ata_chapter="05",
        notes="Completed during annual inspection",
    )


@pytest.fixture
def sample_component_record() -> ComponentRecord:
    """Create a sample Component record."""
    return ComponentRecord(
        component_name="Main Landing Gear Actuator Assembly",
        search_keyword="320010-001",
        task_code="320010-001",
        description="Main Landing Gear Actuator Assembly - Overhaul",
        part_number="65C29502-11",
        serial_number="MLG-2345",
        life_limited="Yes",
        compliance_date="20-MAR-2024",
        compliance_hours=4800.0,
        compliance_cycles=1900,
        next_due_date="20-MAR-2029",
        next_due_hours=9800.0,
        next_due_cycles=3900,
        ata_chapter="32",
        notes="OH by Vendor X, WO# 12345",
    )


@pytest.fixture
def sample_other_record() -> OtherRecord:
    """Create a sample Other record."""
    return OtherRecord(
        name="Structural Repair Manual Update",
        search_keyword="SRM-2024-001",
        description="Updated structural repair limits per SRM rev 42",
        notes="Applies to fuselage frames 12-18",
    )
