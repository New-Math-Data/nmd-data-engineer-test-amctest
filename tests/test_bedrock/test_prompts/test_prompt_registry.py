"""Tests for src/extractor/prompts/ registry functions.

After Phase 2, the prompt registry lives in extractor/prompts/__init__.py.
"""

from __future__ import annotations

import pytest
from src.bedrock.utils import get_model_family
from src.extractor.prompts import build_extraction_prompt
from src.extractor.prompts import get_system_prompt
from src.extractor.prompts.adsi.claude_prompts import CLAUDE_HYBRID_SYSTEM_PROMPT
from src.extractor.prompts.adsi.claude_prompts import CLAUDE_SYSTEM_PROMPT
from src.extractor.prompts.adsi.nova_prompts import NOVA_HYBRID_SYSTEM_PROMPT
from src.extractor.prompts.adsi.nova_prompts import NOVA_SYSTEM_PROMPT
from src.schemas.enums import ReportFamily
from src.textract.parser import ParsedEntry

ADSI = ReportFamily.ADSI


class TestGetSystemPrompt:
    """Tests for get_system_prompt() routing function."""

    def test_claude_standard_routes_correctly(self):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        result = get_system_prompt(ADSI, model_id, "standard")
        assert result == CLAUDE_SYSTEM_PROMPT

    def test_claude_hybrid_routes_correctly(self):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        result = get_system_prompt(ADSI, model_id, "hybrid")
        assert result == CLAUDE_HYBRID_SYSTEM_PROMPT

    def test_claude_default_is_standard(self):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        result = get_system_prompt(ADSI, model_id)
        assert result == CLAUDE_SYSTEM_PROMPT

    def test_nova_standard_routes_correctly(self):
        model_id = "amazon.nova-premier-v1:0"
        result = get_system_prompt(ADSI, model_id, "standard")
        assert result == NOVA_SYSTEM_PROMPT

    def test_nova_hybrid_routes_correctly(self):
        model_id = "amazon.nova-premier-v1:0"
        result = get_system_prompt(ADSI, model_id, "hybrid")
        assert result == NOVA_HYBRID_SYSTEM_PROMPT

    def test_nova_default_is_standard(self):
        model_id = "amazon.nova-premier-v1:0"
        result = get_system_prompt(ADSI, model_id)
        assert result == NOVA_SYSTEM_PROMPT

    def test_invalid_mode_raises(self):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        with pytest.raises(ValueError, match="Invalid mode"):
            get_system_prompt(ADSI, model_id, "invalid")

    def test_unknown_model_raises(self):
        with pytest.raises(ValueError, match="Unknown model family"):
            get_system_prompt(ADSI, "unknown.model-v1:0", "standard")

    def test_nova_multi_page_raises_not_implemented(self):
        """Nova multi-page should fail fast instead of falling back to Claude."""
        model_id = "amazon.nova-premier-v1:0"
        with pytest.raises(NotImplementedError):
            get_system_prompt(ADSI, model_id, "multi_page")

    def test_status_standard_returns_string(self):
        """Status report prompts are now implemented."""
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        result = get_system_prompt(ReportFamily.STATUS, model_id, "standard")
        assert isinstance(result, str)
        assert "Status Report" in result

    @pytest.mark.parametrize(
        "model_id",
        [
            "anthropic.claude-sonnet-4-20250514-v1:0",
            "anthropic.claude-opus-4-20250514-v1:0",
            "anthropic.claude-3-5-sonnet-20241022-v2:0",
        ],
    )
    def test_various_claude_models_standard(self, model_id: str):
        result = get_system_prompt(ADSI, model_id, "standard")
        assert result == CLAUDE_SYSTEM_PROMPT

    @pytest.mark.parametrize(
        "model_id",
        [
            "amazon.nova-premier-v1:0",
            "amazon.nova-pro-v1:0",
            "amazon.nova-lite-v1:0",
        ],
    )
    def test_various_nova_models_standard(self, model_id: str):
        result = get_system_prompt(ADSI, model_id, "standard")
        assert result == NOVA_SYSTEM_PROMPT


class TestBuildExtractionPrompt:
    """Tests for build_extraction_prompt() routing function."""

    @pytest.fixture
    def sample_textract_context(self) -> str:
        from src.textract.parser import format_textract_for_prompt

        entries = [
            ParsedEntry(
                entry_index=0, entry_type="ad", raw_rows=[["FAA 2022-02-15", "Wing inspection"]]
            )
        ]
        return format_textract_for_prompt(entries)

    def test_claude_standard_calls_claude_builder(self):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        result = build_extraction_prompt(ADSI, model_id, page_num=1, mode="standard")
        assert isinstance(result, str)
        assert len(result) > 100
        assert "1" in result

    def test_claude_hybrid_calls_claude_hybrid_builder(self, sample_textract_context):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        result = build_extraction_prompt(
            ADSI, model_id, page_num=1, mode="hybrid", textract_context=sample_textract_context
        )
        assert isinstance(result, str)
        assert len(result) > 100

    def test_nova_standard_calls_nova_builder(self):
        model_id = "amazon.nova-premier-v1:0"
        result = build_extraction_prompt(ADSI, model_id, page_num=1, mode="standard")
        assert isinstance(result, str)
        assert len(result) > 100

    def test_nova_hybrid_calls_nova_hybrid_builder(self, sample_textract_context):
        model_id = "amazon.nova-premier-v1:0"
        result = build_extraction_prompt(
            ADSI, model_id, page_num=1, mode="hybrid", textract_context=sample_textract_context
        )
        assert isinstance(result, str)
        assert len(result) > 100

    def test_hybrid_without_context_raises(self):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        with pytest.raises(ValueError, match="textract_context"):
            build_extraction_prompt(ADSI, model_id, page_num=1, mode="hybrid")

    def test_invalid_mode_raises(self):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        with pytest.raises(ValueError, match="Invalid mode"):
            build_extraction_prompt(ADSI, model_id, page_num=1, mode="invalid")

    def test_unknown_model_raises(self):
        with pytest.raises(ValueError, match="Unknown model family"):
            build_extraction_prompt(ADSI, "unknown.model-v1:0", page_num=1)

    def test_page_num_included_in_output(self):
        model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
        result = build_extraction_prompt(ADSI, model_id, page_num=42)
        assert "42" in result

    def test_claude_and_nova_standard_prompts_differ(self):
        claude_prompt = build_extraction_prompt(
            ADSI, "anthropic.claude-sonnet-4-20250514-v1:0", page_num=1
        )
        nova_prompt = build_extraction_prompt(ADSI, "amazon.nova-premier-v1:0", page_num=1)
        assert claude_prompt != nova_prompt


class TestGetModelFamily:
    """Tests for get_model_family() from bedrock.utils."""

    def test_get_model_family_exported(self):
        assert callable(get_model_family)

    def test_claude_detection(self):
        assert get_model_family("anthropic.claude-sonnet-4-20250514-v1:0") == "claude"

    def test_nova_detection(self):
        assert get_model_family("amazon.nova-premier-v1:0") == "nova"
