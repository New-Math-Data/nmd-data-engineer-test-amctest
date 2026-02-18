"""Tests for status report prompt rendering (Claude and Nova).

Also enforces that status prompts do NOT contain ADSI-family
domain content (content boundary).
"""

from __future__ import annotations

import pytest
from src.extractor.prompts import build_extraction_prompt
from src.extractor.prompts import build_multi_page_extraction_prompt
from src.extractor.prompts import build_multi_page_hybrid_prompt
from src.extractor.prompts import get_system_prompt
from src.schemas.enums import ReportFamily

STATUS = ReportFamily.STATUS
CLAUDE_MODEL = "anthropic.claude-sonnet-4-20250514-v1:0"
NOVA_MODEL = "amazon.nova-premier-v1:0"


class TestStatusSystemPrompts:
    """System prompts for all Status/model/mode combos that are implemented."""

    @pytest.mark.parametrize("mode", ["standard", "hybrid", "multi_page", "multi_page_hybrid"])
    def test_claude_modes_return_string(self, mode: str):
        result = get_system_prompt(STATUS, CLAUDE_MODEL, mode)
        assert isinstance(result, str)
        assert len(result) > 200

    @pytest.mark.parametrize("mode", ["standard", "hybrid"])
    def test_nova_single_page_modes_return_string(self, mode: str):
        result = get_system_prompt(STATUS, NOVA_MODEL, mode)
        assert isinstance(result, str)
        assert len(result) > 200

    def test_nova_multi_page_raises(self):
        with pytest.raises(NotImplementedError):
            get_system_prompt(STATUS, NOVA_MODEL, "multi_page")

    def test_nova_multi_page_hybrid_raises(self):
        with pytest.raises(NotImplementedError):
            get_system_prompt(STATUS, NOVA_MODEL, "multi_page_hybrid")

    def test_contains_status_domain_language(self):
        """All status prompts should mention inspections/components."""
        for mode in ("standard", "hybrid"):
            for model in (CLAUDE_MODEL, NOVA_MODEL):
                prompt = get_system_prompt(STATUS, model, mode)
                assert "Inspection" in prompt or "inspection" in prompt
                assert "Component" in prompt or "component" in prompt

    def test_contains_shared_base_rules(self):
        """Status prompts should use the consolidated base extraction rules."""
        prompt = get_system_prompt(STATUS, CLAUDE_MODEL, "standard")
        assert "llm_confidence" in prompt

    def test_contains_field_spec(self):
        """Status prompts should contain the status field mapping spec."""
        prompt = get_system_prompt(STATUS, CLAUDE_MODEL, "standard")
        assert "inspection_name" in prompt
        assert "component_name" in prompt
        assert "task_code" in prompt
        assert "part_number" in prompt
        assert "life_limited" in prompt

    def test_hybrid_contains_hybrid_sections(self):
        prompt = get_system_prompt(STATUS, CLAUDE_MODEL, "hybrid")
        assert "Textract" in prompt
        assert "STEP 1" in prompt
        assert "STEP 4" in prompt


class TestStatusContentBoundary:
    """Status prompts must NOT leak ADSI-only field spec content.

    Status prompts now legitimately mention AD/SB extraction (since status
    reports can contain inline ADs and SBs). However, they should NOT import
    ADSI-specific inference logic like the amendment format or the full
    ADSI compliance-status inference ruleset verbatim from the ADSI module.
    """

    @pytest.mark.parametrize(
        "model_id,mode",
        [
            (CLAUDE_MODEL, "standard"),
            (CLAUDE_MODEL, "hybrid"),
            (CLAUDE_MODEL, "multi_page"),
            (CLAUDE_MODEL, "multi_page_hybrid"),
            (NOVA_MODEL, "standard"),
            (NOVA_MODEL, "hybrid"),
        ],
    )
    def test_no_adsi_only_field_spec_in_status(self, model_id: str, mode: str):
        prompt = get_system_prompt(STATUS, model_id, mode)
        # ADSI-specific field guidance that should NOT appear in status prompts
        assert "39-xxxxx" not in prompt  # ADSI amendment format
        assert "WITHOUT regulatory authority prefix" not in prompt  # ADSI ad_number rule

    @pytest.mark.parametrize(
        "model_id,mode",
        [
            (CLAUDE_MODEL, "standard"),
            (CLAUDE_MODEL, "hybrid"),
            (NOVA_MODEL, "standard"),
            (NOVA_MODEL, "hybrid"),
        ],
    )
    def test_status_prompts_mention_ad_sb_extraction(self, model_id: str, mode: str):
        """Status prompts should reference AD and SB extraction."""
        prompt = get_system_prompt(STATUS, model_id, mode)
        assert "AD" in prompt
        assert "SB" in prompt


class TestStatusExtractionPrompts:
    """Single-page extraction prompt builders for status reports."""

    def test_claude_standard_contains_page_num(self):
        result = build_extraction_prompt(STATUS, CLAUDE_MODEL, page_num=5, mode="standard")
        assert "5" in result

    def test_claude_standard_mentions_all_record_types(self):
        result = build_extraction_prompt(STATUS, CLAUDE_MODEL, page_num=1, mode="standard")
        assert "Inspection" in result or "inspection" in result
        assert "AD" in result
        assert "SB" in result

    def test_nova_standard_contains_page_num(self):
        result = build_extraction_prompt(STATUS, NOVA_MODEL, page_num=3, mode="standard")
        assert "3" in result

    def test_claude_hybrid_includes_textract_context(self):
        ctx = "Textract data here..."
        result = build_extraction_prompt(
            STATUS, CLAUDE_MODEL, page_num=1, mode="hybrid", textract_context=ctx
        )
        assert "Textract data here..." in result

    def test_nova_hybrid_includes_textract_context(self):
        ctx = "Nova textract data..."
        result = build_extraction_prompt(
            STATUS, NOVA_MODEL, page_num=1, mode="hybrid", textract_context=ctx
        )
        assert "Nova textract data..." in result

    def test_hybrid_without_context_raises(self):
        with pytest.raises(ValueError, match="textract_context"):
            build_extraction_prompt(STATUS, CLAUDE_MODEL, page_num=1, mode="hybrid")


class TestStatusMultiPagePrompts:
    """Multi-page prompt builders for status reports."""

    def test_claude_multi_page_contains_page_nums(self):
        result = build_multi_page_extraction_prompt(STATUS, CLAUDE_MODEL, [1, 2, 3])
        assert "1" in result
        assert "3" in result

    def test_claude_multi_page_hybrid_includes_textract(self):
        ctx = {1: "page 1 data", 2: "page 2 data"}
        result = build_multi_page_hybrid_prompt(STATUS, CLAUDE_MODEL, [1, 2], ctx)
        assert "page 1 data" in result
        assert "page 2 data" in result

    def test_nova_multi_page_raises(self):
        with pytest.raises(NotImplementedError):
            build_multi_page_extraction_prompt(STATUS, NOVA_MODEL, [1, 2])

    def test_nova_multi_page_hybrid_raises(self):
        with pytest.raises(NotImplementedError):
            build_multi_page_hybrid_prompt(STATUS, NOVA_MODEL, [1, 2], {1: "data"})
