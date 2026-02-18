"""
Model and schema regression tests.

These tests verify that the data models maintain their expected structure
and field names. If these tests fail after refactoring, it means the
serialization format has changed, which could break:
- Stored JSON data
- API responses
- Integration with other systems
"""

import json
from pathlib import Path
from typing import ClassVar

import pytest
from pydantic import ValidationError
from src.schemas.page import PageExtractionResult
from src.schemas.records import ADRecord
from src.schemas.records import ExtractionMetadata
from src.schemas.records import SBRecord
from src.schemas.records import TokenUsage

# Path to sample data
FIXTURES_DIR = Path(__file__).parent.parent / "data"
SAMPLE_AD_ENTRIES = FIXTURES_DIR / "extracted" / "sample_ad_entries.json"


class TestADModelSchema:
    """Test ADRecord model maintains expected schema."""

    REQUIRED_AD_FIELDS: ClassVar[set[str]] = {"ad_number", "search_keyword"}

    EXPECTED_AD_FIELDS: ClassVar[set[str]] = {
        "ad_number",
        "search_keyword",
        "description",
        "regulatory_authority",
        "amendment",
        "effective_date",
        "compliance_date",
        "compliance_hours",
        "compliance_cycles",
        "recurring",
        "next_due_date",
        "next_due_hours",
        "next_due_cycles",
        "method_of_compliance",
        "compliance_status",
        "pdf_locations",
        "extraction_metadata",
    }

    def test_ad_model_has_expected_fields(self):
        ad_fields = set(ADRecord.model_fields.keys())
        for field in self.EXPECTED_AD_FIELDS:
            assert field in ad_fields, f"ADRecord missing expected field: {field}"

    def test_ad_model_required_fields(self):
        with pytest.raises(ValidationError):
            ADRecord()  # type: ignore

    def test_ad_serialization_field_names(self):
        ad = ADRecord(
            ad_number="2023-01-01",
            search_keyword="2023-01-01",
            regulatory_authority="FAA",
            description="Test AD",
            compliance_status="Complied With",
        )
        data = ad.model_dump()
        assert "ad_number" in data
        assert "regulatory_authority" in data
        assert "compliance_status" in data
        assert "document_reference" not in data

    def test_ad_from_sample_data(self):
        if not SAMPLE_AD_ENTRIES.exists():
            pytest.skip("Sample AD entries file not found")

        with SAMPLE_AD_ENTRIES.open() as f:
            sample_ads = json.load(f)

        assert len(sample_ads) > 0
        for i, ad_data in enumerate(sample_ads):
            ad_dict = {k: v for k, v in ad_data.items() if k not in ("pdf_location_count",)}
            try:
                ad = ADRecord(**ad_dict)
                assert ad.ad_number == ad_data["ad_number"]
                assert ad.regulatory_authority == ad_data["regulatory_authority"]
            except ValidationError as e:
                pytest.fail(f"Failed to parse sample AD {i}: {e}")


class TestSBModelSchema:
    """Test SBRecord model maintains expected schema."""

    REQUIRED_SB_FIELDS: ClassVar[set[str]] = {"sb_number", "search_keyword"}

    EXPECTED_SB_FIELDS: ClassVar[set[str]] = {
        "sb_number",
        "search_keyword",
        "description",
        "sb_type",
        "compliance_date",
        "compliance_hours",
        "compliance_cycles",
        "next_due_date",
        "next_due_hours",
        "next_due_cycles",
        "compliance_status",
        "pdf_locations",
        "extraction_metadata",
    }

    def test_sb_model_has_expected_fields(self):
        sb_fields = set(SBRecord.model_fields.keys())
        for field in self.EXPECTED_SB_FIELDS:
            assert field in sb_fields, f"SBRecord missing expected field: {field}"

    def test_sb_model_required_fields(self):
        with pytest.raises(ValidationError):
            SBRecord()  # type: ignore

    def test_sb_serialization_field_names(self):
        sb = SBRecord(
            sb_number="SB-123",
            search_keyword="SB-123",
            description="Test SB",
            sb_type="Mandatory",
            compliance_status="Complied With",
        )
        data = sb.model_dump()
        assert "sb_number" in data
        assert "sb_type" in data


class TestExtractionMetadataSchema:
    """Test ExtractionMetadata maintains expected schema."""

    EXPECTED_FIELDS: ClassVar[set[str]] = {
        "llm_confidence",
        "textract_match_confidence",
        "verified",
        "discrepancies",
    }

    def test_extraction_metadata_has_expected_fields(self):
        fields = set(ExtractionMetadata.model_fields.keys())
        for field in self.EXPECTED_FIELDS:
            assert field in fields, f"ExtractionMetadata missing field: {field}"

    def test_llm_confidence_not_on_record_directly(self):
        """llm_confidence should be in ExtractionMetadata, not on ADRecord/SBRecord directly."""
        assert "llm_confidence" not in ADRecord.model_fields
        assert "llm_confidence" not in SBRecord.model_fields


class TestPageExtractionResultSchema:
    """Test PageExtractionResult maintains expected schema."""

    EXPECTED_FIELDS: ClassVar[set[str]] = {
        "page_num",
        "ads",
        "sbs",
        "inspections",
        "components",
        "others",
        "incomplete_entries",
        "processing_time_ms",
        "textract_blocks_count",
        "token_usage",
        "raw_response",
    }

    def test_page_result_has_expected_fields(self):
        fields = set(PageExtractionResult.model_fields.keys())
        for field in self.EXPECTED_FIELDS:
            assert field in fields, f"PageExtractionResult missing field: {field}"

    def test_page_result_serialization(self):
        result = PageExtractionResult(page_num=1)
        data = result.model_dump()
        assert data["page_num"] == 1
        assert data["ads"] == []
        assert data["sbs"] == []


class TestTokenUsageSchema:
    """Test TokenUsage schema."""

    def test_token_usage_has_expected_fields(self):
        expected_fields = {
            "input_tokens",
            "output_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        }
        fields = set(TokenUsage.model_fields.keys())
        for field in expected_fields:
            assert field in fields, f"TokenUsage missing field: {field}"


class TestSchemaBackwardCompatibility:
    """Test that schema changes don't break existing data."""

    def test_sample_data_loads_successfully(self):
        sample_file = FIXTURES_DIR / "extracted" / "sample_ad_entries.json"
        if sample_file.exists():
            with sample_file.open() as f:
                data = json.load(f)
                assert isinstance(data, list)
                assert len(data) > 0

    def test_sample_ad_has_expected_structure(self):
        if not SAMPLE_AD_ENTRIES.exists():
            pytest.skip("Sample AD entries file not found")

        with SAMPLE_AD_ENTRIES.open() as f:
            sample_ads = json.load(f)

        first_ad = sample_ads[0]
        assert "ad_number" in first_ad
        assert "regulatory_authority" in first_ad
        assert "extraction_metadata" in first_ad
        metadata = first_ad["extraction_metadata"]
        assert "llm_confidence" in metadata
        assert "textract_match_confidence" in metadata
        assert "verified" in metadata
