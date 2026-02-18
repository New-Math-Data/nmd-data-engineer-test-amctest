"""Tests for src/schemas/page.py page extraction result model."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from src.schemas.page import PageExtractionResult
from src.schemas.records import ADRecord
from src.schemas.records import InspectionRecord
from src.schemas.records import SBRecord
from src.schemas.records import TokenUsage


class TestPageExtractionResult:
    """Tests for PageExtractionResult model."""

    def test_empty_page(self) -> None:
        result = PageExtractionResult(page_num=1)
        assert result.ads == []
        assert result.sbs == []
        assert result.inspections == []
        assert result.components == []
        assert result.others == []
        assert result.total_records == 0
        assert result.textract_blocks_count == 0

    def test_adsi_page(self, sample_ad_record: ADRecord, sample_sb_record: SBRecord) -> None:
        result = PageExtractionResult(
            page_num=3,
            ads=[sample_ad_record, sample_ad_record],
            sbs=[sample_sb_record],
            processing_time_ms=1500.0,
            textract_blocks_count=200,
        )
        assert result.total_records == 3
        assert len(result.ads) == 2
        assert len(result.sbs) == 1
        assert result.inspections == []

    def test_status_page(self, sample_inspection_record: InspectionRecord) -> None:
        result = PageExtractionResult(
            page_num=5,
            inspections=[sample_inspection_record],
        )
        assert result.total_records == 1
        assert result.ads == []

    def test_incomplete_entries_coercion(self) -> None:
        """LLM sometimes returns dicts instead of strings for incomplete entries."""
        result = PageExtractionResult(
            page_num=1,
            incomplete_entries=[{"id": "AD-123"}, "SB-456"],  # type: ignore[list-item]
        )
        assert all(isinstance(e, str) for e in result.incomplete_entries)
        assert result.incomplete_entries[0] == "{'id': 'AD-123'}"
        assert result.incomplete_entries[1] == "SB-456"

    def test_page_num_min_bound(self) -> None:
        with pytest.raises(ValidationError):
            PageExtractionResult(page_num=0)

    def test_token_usage(self) -> None:
        usage = TokenUsage(input_tokens=1500, output_tokens=800)
        result = PageExtractionResult(page_num=1, token_usage=usage)
        assert result.token_usage is not None
        assert result.token_usage.input_tokens == 1500
