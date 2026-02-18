"""ADSI prompt regression tests.

Verifies that after refactoring to use shared sections, ADSI prompts
still contain the expected semantic content. Also enforces that ADSI
prompts do NOT contain status-family content (content boundary).
"""

from __future__ import annotations

import pytest
from src.extractor.prompts import build_extraction_prompt
from src.extractor.prompts import build_multi_page_extraction_prompt
from src.extractor.prompts import build_multi_page_hybrid_prompt
from src.extractor.prompts import get_system_prompt
from src.schemas.enums import ReportFamily

ADSI = ReportFamily.ADSI
CLAUDE_MODEL = "anthropic.claude-sonnet-4-20250514-v1:0"
NOVA_MODEL = "amazon.nova-premier-v1:0"


class TestAdsiSystemPromptContent:
    """Verify ADSI prompts still carry all required semantic content."""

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
    def test_contains_field_spec(self, model_id: str, mode: str):
        prompt = get_system_prompt(ADSI, model_id, mode)
        assert "ad_number" in prompt
        assert "sb_number" in prompt
        assert "regulatory_authority" in prompt

    @pytest.mark.parametrize(
        "model_id,mode",
        [
            (CLAUDE_MODEL, "standard"),
            (CLAUDE_MODEL, "multi_page"),
            (NOVA_MODEL, "standard"),
        ],
    )
    def test_standard_contains_base_rules(self, model_id: str, mode: str):
        prompt = get_system_prompt(ADSI, model_id, mode)
        assert "llm_confidence" in prompt
        assert "null" in prompt

    @pytest.mark.parametrize(
        "model_id,mode",
        [
            (CLAUDE_MODEL, "hybrid"),
            (CLAUDE_MODEL, "multi_page_hybrid"),
            (NOVA_MODEL, "hybrid"),
        ],
    )
    def test_hybrid_contains_textract_steps(self, model_id: str, mode: str):
        prompt = get_system_prompt(ADSI, model_id, mode)
        assert "Textract" in prompt
        assert "STEP 1" in prompt

    @pytest.mark.parametrize(
        "model_id,mode",
        [
            (CLAUDE_MODEL, "hybrid"),
            (CLAUDE_MODEL, "multi_page_hybrid"),
            (NOVA_MODEL, "hybrid"),
        ],
    )
    def test_hybrid_contains_ocr_limitations(self, model_id: str, mode: str):
        prompt = get_system_prompt(ADSI, model_id, mode)
        assert "OCR" in prompt or "ocr" in prompt
        assert "Case sensitivity" in prompt or "case sensitivity" in prompt

    @pytest.mark.parametrize("model_id", [CLAUDE_MODEL, NOVA_MODEL])
    def test_standard_contains_json_output_example(self, model_id: str):
        prompt = get_system_prompt(ADSI, model_id, "standard")
        assert '"ads"' in prompt
        assert '"sbs"' in prompt

    @pytest.mark.parametrize("mode", ["multi_page", "multi_page_hybrid"])
    def test_multi_page_contains_pages_array_example(self, mode: str):
        prompt = get_system_prompt(ADSI, CLAUDE_MODEL, mode)
        assert '"pages"' in prompt

    def test_all_modes_contain_no_markdown_rule(self):
        """After consolidation, all modes should include the 'no markdown' rule."""
        for model_id, mode in [
            (CLAUDE_MODEL, "standard"),
            (CLAUDE_MODEL, "hybrid"),
            (NOVA_MODEL, "standard"),
            (NOVA_MODEL, "hybrid"),
        ]:
            prompt = get_system_prompt(ADSI, model_id, mode)
            assert "markdown" in prompt.lower(), f"Missing markdown rule in {model_id}/{mode}"

    def test_contains_adsi_domain_content(self):
        """ADSI prompts must carry ADSI-specific enum values and inference rules."""
        prompt = get_system_prompt(ADSI, CLAUDE_MODEL, "standard")
        assert "FAA" in prompt
        assert "TCCA" in prompt
        assert "Complied With" in prompt
        assert "Compliance Status Inference Rules" in prompt

    @pytest.mark.parametrize("model_id", [CLAUDE_MODEL, NOVA_MODEL])
    def test_json_example_includes_llm_confidence(self, model_id: str):
        """ADSI JSON output examples should include llm_confidence."""
        prompt = get_system_prompt(ADSI, model_id, "standard")
        assert "llm_confidence" in prompt


class TestAdsiContentBoundary:
    """ADSI prompts must NOT contain status-family domain concepts."""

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
    def test_no_status_concepts_in_adsi(self, model_id: str, mode: str):
        prompt = get_system_prompt(ADSI, model_id, mode)
        assert "inspection_name" not in prompt
        assert "component_name" not in prompt
        assert "life_limited" not in prompt


class TestAdsiExtractionPromptContent:
    """Verify extraction prompt builders still produce valid output."""

    def test_claude_standard_specificity(self):
        """After consolidation, Claude should be as specific as Nova."""
        result = build_extraction_prompt(ADSI, CLAUDE_MODEL, page_num=1)
        assert "llm_confidence" in result
        assert "incomplete_entries" in result

    def test_nova_standard_specificity(self):
        result = build_extraction_prompt(ADSI, NOVA_MODEL, page_num=1)
        assert "llm_confidence" in result
        assert "incomplete_entries" in result

    def test_multi_page_page_nums_embedded(self):
        result = build_multi_page_extraction_prompt(ADSI, CLAUDE_MODEL, [5, 6, 7])
        assert "5" in result
        assert "7" in result

    def test_multi_page_hybrid_textract_embedded(self):
        ctx = {1: "page 1 textract", 2: "page 2 textract"}
        result = build_multi_page_hybrid_prompt(ADSI, CLAUDE_MODEL, [1, 2], ctx)
        assert "page 1 textract" in result
        assert "page 2 textract" in result
