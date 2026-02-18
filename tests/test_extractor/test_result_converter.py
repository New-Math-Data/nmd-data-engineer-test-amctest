"""Tests for src.extractor.result_converter -- the boundary between raw LLM output and typed models."""

from __future__ import annotations

import pytest
from src.bedrock.models import RawExtractionResult
from src.extractor.result_converter import _convert_ads
from src.extractor.result_converter import _convert_components
from src.extractor.result_converter import _convert_inspections
from src.extractor.result_converter import _convert_others
from src.extractor.result_converter import _convert_sbs
from src.extractor.result_converter import _extract_metadata
from src.extractor.result_converter import convert_raw_to_page_result
from src.schemas.enums import ReportFamily
from src.schemas.records import ADRecord
from src.schemas.records import ComponentRecord
from src.schemas.records import InspectionRecord
from src.schemas.records import OtherRecord
from src.schemas.records import SBRecord
from src.schemas.records import TokenUsage

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_raw(
    page_num: int = 1,
    parsed_data: dict | None = None,
    token_usage: TokenUsage | None = None,
) -> RawExtractionResult:
    return RawExtractionResult(
        page_num=page_num,
        parsed_data=parsed_data or {},
        raw_response={"raw": "response"},
        token_usage=token_usage,
    )


def _minimal_ad(**overrides) -> dict:
    base = {
        "ad_number": "2023-01-01",
        "search_keyword": "2023-01-01",
    }
    base.update(overrides)
    return base


def _minimal_sb(**overrides) -> dict:
    base = {"sb_number": "SB-100", "search_keyword": "SB-100"}
    base.update(overrides)
    return base


def _minimal_inspection(**overrides) -> dict:
    base = {
        "inspection_name": "Engine borescope inspection",
        "search_keyword": "TC-5000",
    }
    base.update(overrides)
    return base


def _minimal_component(**overrides) -> dict:
    base = {
        "component_name": "Starter generator",
        "search_keyword": "TC-6000",
    }
    base.update(overrides)
    return base


def _minimal_other(**overrides) -> dict:
    base = {
        "name": "Misc item",
        "search_keyword": "MISC-1",
    }
    base.update(overrides)
    return base


# ---------------------------------------------------------------------------
# _extract_metadata
# ---------------------------------------------------------------------------


class TestExtractMetadata:
    def test_pops_llm_confidence(self) -> None:
        data = {"ad_number": "X", "llm_confidence": 0.95}
        meta = _extract_metadata(data)
        assert meta.llm_confidence == 0.95
        assert "llm_confidence" not in data

    def test_default_when_missing(self) -> None:
        data = {"ad_number": "X"}
        meta = _extract_metadata(data)
        assert meta.llm_confidence == 0.0

    def test_defaults_for_other_fields(self) -> None:
        meta = _extract_metadata({})
        assert meta.textract_match_confidence == 0.0
        assert meta.verified is False


# ---------------------------------------------------------------------------
# AD conversion
# ---------------------------------------------------------------------------


class TestConvertAds:
    def test_happy_path(self) -> None:
        raw = [_minimal_ad(llm_confidence=0.9, description="Spar inspection")]
        result = _convert_ads(raw)
        assert len(result) == 1
        assert isinstance(result[0], ADRecord)
        assert result[0].ad_number == "2023-01-01"
        assert result[0].extraction_metadata.llm_confidence == 0.9

    def test_empty_list(self) -> None:
        assert _convert_ads([]) == []

    def test_multiple_records(self) -> None:
        raw = [_minimal_ad(ad_number="AD-1"), _minimal_ad(ad_number="AD-2")]
        assert len(_convert_ads(raw)) == 2

    def test_malformed_skipped_with_warning(self, caplog) -> None:
        """Missing required search_keyword should skip and warn."""
        raw = [{"ad_number": "X"}]  # missing search_keyword
        result = _convert_ads(raw)
        assert result == []
        assert "Failed to convert AD record" in caplog.text

    def test_does_not_mutate_original(self) -> None:
        original = _minimal_ad(llm_confidence=0.8)
        raw = [original]
        _convert_ads(raw)
        # The original dict should still have llm_confidence
        assert "llm_confidence" in original

    def test_optional_fields_default(self) -> None:
        result = _convert_ads([_minimal_ad()])
        ad = result[0]
        assert ad.description is None
        assert ad.compliance_date is None
        assert ad.compliance_hours is None


# ---------------------------------------------------------------------------
# SB conversion
# ---------------------------------------------------------------------------


class TestConvertSbs:
    def test_happy_path(self) -> None:
        raw = [_minimal_sb(llm_confidence=0.85, description="Engine update")]
        result = _convert_sbs(raw)
        assert len(result) == 1
        assert isinstance(result[0], SBRecord)
        assert result[0].sb_number == "SB-100"
        assert result[0].extraction_metadata.llm_confidence == 0.85

    def test_malformed_skipped(self, caplog) -> None:
        raw = [{"not_sb_number": "X"}]
        result = _convert_sbs(raw)
        assert result == []
        assert "Failed to convert SB record" in caplog.text


# ---------------------------------------------------------------------------
# Inspection conversion
# ---------------------------------------------------------------------------


class TestConvertInspections:
    def test_happy_path(self) -> None:
        raw = [_minimal_inspection(llm_confidence=0.92)]
        result = _convert_inspections(raw)
        assert len(result) == 1
        assert isinstance(result[0], InspectionRecord)
        assert result[0].inspection_name == "Engine borescope inspection"

    def test_malformed_skipped(self, caplog) -> None:
        raw = [{"missing_required": True}]
        result = _convert_inspections(raw)
        assert result == []
        assert "Failed to convert Inspection record" in caplog.text

    def test_long_name_accepted(self) -> None:
        """inspection_name accepts full-length strings (truncation is in prepare_records)."""
        long_name = "A" * 100
        raw = [_minimal_inspection(inspection_name=long_name)]
        result = _convert_inspections(raw)
        assert len(result) == 1
        assert result[0].inspection_name == long_name


# ---------------------------------------------------------------------------
# Component conversion
# ---------------------------------------------------------------------------


class TestConvertComponents:
    def test_happy_path(self) -> None:
        raw = [_minimal_component(part_number="PN-123", serial_number="SN-456")]
        result = _convert_components(raw)
        assert len(result) == 1
        assert isinstance(result[0], ComponentRecord)
        assert result[0].part_number == "PN-123"

    def test_malformed_skipped(self, caplog) -> None:
        raw = [{"bad": "data"}]
        result = _convert_components(raw)
        assert result == []
        assert "Failed to convert Component record" in caplog.text


# ---------------------------------------------------------------------------
# Other conversion
# ---------------------------------------------------------------------------


class TestConvertOthers:
    def test_happy_path(self) -> None:
        raw = [_minimal_other(description="Miscellaneous AD compliance")]
        result = _convert_others(raw)
        assert len(result) == 1
        assert isinstance(result[0], OtherRecord)
        assert result[0].name == "Misc item"

    def test_malformed_skipped(self, caplog) -> None:
        raw = [{}]
        result = _convert_others(raw)
        assert result == []
        assert "Failed to convert Other record" in caplog.text


# ---------------------------------------------------------------------------
# convert_raw_to_page_result -- ADSI
# ---------------------------------------------------------------------------


class TestConvertRawAdsi:
    def test_happy_path(self) -> None:
        token = TokenUsage(input_tokens=100, output_tokens=50)
        raw = _make_raw(
            page_num=3,
            parsed_data={
                "ads": [_minimal_ad(llm_confidence=0.9)],
                "sbs": [_minimal_sb()],
                "incomplete_entries": ["partial AD"],
            },
            token_usage=token,
        )
        result = convert_raw_to_page_result(
            raw, ReportFamily.ADSI, textract_blocks_count=42, processing_time_ms=123.4
        )

        assert result.page_num == 3
        assert len(result.ads) == 1
        assert len(result.sbs) == 1
        assert result.incomplete_entries == ["partial AD"]
        assert result.textract_blocks_count == 42
        assert result.processing_time_ms == 123.4
        # Token usage is passed through, not reconstructed
        assert result.token_usage is token

    def test_empty_parsed_data(self) -> None:
        raw = _make_raw(parsed_data={})
        result = convert_raw_to_page_result(raw, ReportFamily.ADSI)
        assert result.ads == []
        assert result.sbs == []
        assert result.incomplete_entries == []

    def test_status_arrays_empty_for_adsi(self) -> None:
        raw = _make_raw(parsed_data={"ads": [_minimal_ad()]})
        result = convert_raw_to_page_result(raw, ReportFamily.ADSI)
        assert result.inspections == []
        assert result.components == []
        assert result.others == []

    def test_incomplete_entries_coerced_to_strings(self) -> None:
        raw = _make_raw(parsed_data={"incomplete_entries": [42, {"nested": "obj"}, "already str"]})
        result = convert_raw_to_page_result(raw, ReportFamily.ADSI)
        assert all(isinstance(e, str) for e in result.incomplete_entries)
        assert result.incomplete_entries == ["42", "{'nested': 'obj'}", "already str"]

    def test_no_token_usage(self) -> None:
        raw = _make_raw(parsed_data={}, token_usage=None)
        result = convert_raw_to_page_result(raw, ReportFamily.ADSI)
        assert result.token_usage is None


# ---------------------------------------------------------------------------
# convert_raw_to_page_result -- STATUS
# ---------------------------------------------------------------------------


class TestConvertRawStatus:
    def test_happy_path(self) -> None:
        raw = _make_raw(
            parsed_data={
                "ads": [_minimal_ad()],
                "sbs": [_minimal_sb()],
                "inspections": [_minimal_inspection()],
                "components": [_minimal_component()],
                "others": [_minimal_other()],
                "incomplete_entries": [],
            },
        )
        result = convert_raw_to_page_result(raw, ReportFamily.STATUS)
        assert len(result.ads) == 1
        assert len(result.sbs) == 1
        assert len(result.inspections) == 1
        assert len(result.components) == 1
        assert len(result.others) == 1

    def test_empty_parsed_data(self) -> None:
        raw = _make_raw(parsed_data={})
        result = convert_raw_to_page_result(raw, ReportFamily.STATUS)
        assert result.ads == []
        assert result.sbs == []
        assert result.inspections == []
        assert result.components == []
        assert result.others == []

    def test_status_with_only_inspections(self) -> None:
        """STATUS reports without ads/sbs still work -- arrays default to empty."""
        raw = _make_raw(
            parsed_data={
                "inspections": [_minimal_inspection()],
                "components": [_minimal_component()],
                "others": [],
            },
        )
        result = convert_raw_to_page_result(raw, ReportFamily.STATUS)
        assert len(result.inspections) == 1
        assert len(result.components) == 1
        assert result.ads == []
        assert result.sbs == []


# ---------------------------------------------------------------------------
# convert_raw_to_page_result -- unsupported family
# ---------------------------------------------------------------------------


class TestConvertRawUnsupported:
    def test_raises_value_error(self) -> None:
        raw = _make_raw()
        with pytest.raises(ValueError, match="Unsupported report_family"):
            convert_raw_to_page_result(raw, "unknown_family")  # type: ignore[arg-type]
