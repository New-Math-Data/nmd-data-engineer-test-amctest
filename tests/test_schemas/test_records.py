"""Tests for src/schemas/records.py record models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from src.schemas.records import ADRecord
from src.schemas.records import ComponentRecord
from src.schemas.records import ExtractionMetadata
from src.schemas.records import InspectionRecord
from src.schemas.records import OtherRecord
from src.schemas.records import SBRecord
from src.schemas.records import TokenUsage

# ---------------------------------------------------------------------------
# ExtractionMetadata
# ---------------------------------------------------------------------------


class TestExtractionMetadata:
    """Tests for the shared ExtractionMetadata model."""

    def test_defaults(self) -> None:
        meta = ExtractionMetadata()
        assert meta.llm_confidence == 0.0
        assert meta.textract_match_confidence == 0.0
        assert meta.verified is False
        assert meta.discrepancies == []

    def test_custom_values(self) -> None:
        meta = ExtractionMetadata(
            llm_confidence=0.75,
            textract_match_confidence=0.60,
            verified=True,
            discrepancies=["mismatch: ad_number"],
        )
        assert meta.llm_confidence == 0.75
        assert len(meta.discrepancies) == 1

    def test_confidence_bounds(self) -> None:
        with pytest.raises(ValidationError):
            ExtractionMetadata(llm_confidence=-0.1)
        with pytest.raises(ValidationError):
            ExtractionMetadata(textract_match_confidence=1.1)


# ---------------------------------------------------------------------------
# ADRecord
# ---------------------------------------------------------------------------


class TestADRecord:
    """Tests for ADRecord model."""

    def test_minimal(self) -> None:
        ad = ADRecord(ad_number="2022-01-01", search_keyword="2022-01-01")
        assert ad.ad_number == "2022-01-01"
        assert ad.search_keyword == "2022-01-01"
        assert ad.description is None
        assert ad.regulatory_authority is None
        assert ad.extraction_metadata.verified is False

    def test_full(self, sample_ad_record: ADRecord) -> None:
        assert sample_ad_record.ad_number == "2022-02-15 PARA (G)"
        assert sample_ad_record.compliance_hours == 1250.5
        assert sample_ad_record.compliance_status == "Complied With"

    def test_missing_required_raises(self) -> None:
        with pytest.raises(ValidationError):
            ADRecord(search_keyword="TEST")  # type: ignore[call-arg]
        with pytest.raises(ValidationError):
            ADRecord(ad_number="TEST")  # type: ignore[call-arg]

    def test_authorities(self) -> None:
        for auth in ("FAA", "TCCA", "EASA", "CAA-UK", "ANAC", "CASA"):
            ad = ADRecord(ad_number="TEST", search_keyword="TEST", regulatory_authority=auth)
            assert ad.regulatory_authority == auth


# ---------------------------------------------------------------------------
# SBRecord
# ---------------------------------------------------------------------------


class TestSBRecord:
    """Tests for SBRecord model."""

    def test_minimal(self) -> None:
        sb = SBRecord(sb_number="SB-001", search_keyword="SB-001")
        assert sb.sb_number == "SB-001"
        assert sb.search_keyword == "SB-001"
        assert sb.sb_type is None

    def test_full(self, sample_sb_record: SBRecord) -> None:
        assert sample_sb_record.sb_type == "Mandatory"
        assert sample_sb_record.compliance_hours == 5234.5

    def test_missing_required_raises(self) -> None:
        with pytest.raises(ValidationError):
            SBRecord(search_keyword="TEST")  # type: ignore[call-arg]
        with pytest.raises(ValidationError):
            SBRecord(sb_number="TEST")  # type: ignore[call-arg]

    def test_sb_types(self) -> None:
        for t in ("Mandatory", "Recommended", "Informational", "Optional", "Alert", "Temporary"):
            sb = SBRecord(sb_number="TEST", search_keyword="TEST", sb_type=t)
            assert sb.sb_type == t


# ---------------------------------------------------------------------------
# InspectionRecord
# ---------------------------------------------------------------------------


class TestInspectionRecord:
    """Tests for InspectionRecord model."""

    def test_minimal(self) -> None:
        rec = InspectionRecord(inspection_name="Phase 1 Check", search_keyword="120001")
        assert rec.inspection_name == "Phase 1 Check"
        assert rec.task_code is None
        assert rec.ata_chapter is None

    def test_full(self, sample_inspection_record: InspectionRecord) -> None:
        assert sample_inspection_record.ata_chapter == "05"
        assert sample_inspection_record.task_code == "120001-001"
        assert sample_inspection_record.compliance_hours == 5200.0

    def test_name_accepts_long_strings(self) -> None:
        """inspection_name accepts full-length strings (truncation is in prepare_records)."""
        long_name = "A" * 100
        rec = InspectionRecord(inspection_name=long_name, search_keyword="CODE")
        assert rec.inspection_name == long_name

    def test_name_at_limit(self) -> None:
        rec = InspectionRecord(inspection_name="A" * 50, search_keyword="CODE")
        assert len(rec.inspection_name) == 50

    def test_missing_required_raises(self) -> None:
        with pytest.raises(ValidationError):
            InspectionRecord(search_keyword="CODE")  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# ComponentRecord
# ---------------------------------------------------------------------------


class TestComponentRecord:
    """Tests for ComponentRecord model."""

    def test_minimal(self) -> None:
        rec = ComponentRecord(component_name="MLG Actuator", search_keyword="320010")
        assert rec.part_number is None
        assert rec.serial_number is None
        assert rec.life_limited is None
        assert rec.task_code is None

    def test_full(self, sample_component_record: ComponentRecord) -> None:
        assert sample_component_record.part_number == "65C29502-11"
        assert sample_component_record.serial_number == "MLG-2345"
        assert sample_component_record.life_limited == "Yes"
        assert sample_component_record.task_code == "320010-001"
        assert sample_component_record.ata_chapter == "32"

    def test_name_accepts_long_strings(self) -> None:
        """component_name accepts full-length strings (truncation is in prepare_records)."""
        long_name = "B" * 100
        rec = ComponentRecord(component_name=long_name, search_keyword="CODE")
        assert rec.component_name == long_name

    def test_missing_required_raises(self) -> None:
        with pytest.raises(ValidationError):
            ComponentRecord(search_keyword="CODE")  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# OtherRecord
# ---------------------------------------------------------------------------


class TestOtherRecord:
    """Tests for OtherRecord model."""

    def test_minimal(self) -> None:
        rec = OtherRecord(name="Misc Item", search_keyword="MISC-001")
        assert rec.description is None
        assert rec.notes is None

    def test_full(self, sample_other_record: OtherRecord) -> None:
        assert sample_other_record.name == "Structural Repair Manual Update"
        assert "fuselage frames" in (sample_other_record.notes or "")

    def test_missing_required_raises(self) -> None:
        with pytest.raises(ValidationError):
            OtherRecord(name="Test")  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# TokenUsage
# ---------------------------------------------------------------------------


class TestTokenUsage:
    """Tests for TokenUsage model."""

    def test_defaults(self) -> None:
        usage = TokenUsage()
        assert usage.input_tokens == 0
        assert usage.output_tokens == 0
        assert usage.cache_creation_input_tokens == 0
        assert usage.cache_read_input_tokens == 0

    def test_custom_values(self) -> None:
        usage = TokenUsage(input_tokens=1500, output_tokens=800)
        assert usage.input_tokens == 1500
        assert usage.output_tokens == 800

    def test_negative_raises(self) -> None:
        with pytest.raises(ValidationError):
            TokenUsage(input_tokens=-1)


# ---------------------------------------------------------------------------
# pdf_locations default on all record types
# ---------------------------------------------------------------------------


class TestPdfLocations:
    """All record types should have pdf_locations defaulting to empty dict."""

    def test_ad_record(self) -> None:
        ad = ADRecord(ad_number="TEST", search_keyword="TEST")
        assert ad.pdf_locations == {}

    def test_sb_record(self) -> None:
        sb = SBRecord(sb_number="TEST", search_keyword="TEST")
        assert sb.pdf_locations == {}

    def test_inspection_record(self) -> None:
        rec = InspectionRecord(inspection_name="Test", search_keyword="CODE")
        assert rec.pdf_locations == {}

    def test_component_record(self) -> None:
        rec = ComponentRecord(component_name="Test", search_keyword="CODE")
        assert rec.pdf_locations == {}

    def test_other_record(self) -> None:
        rec = OtherRecord(name="Test", search_keyword="CODE")
        assert rec.pdf_locations == {}
