"""Tests for extractor/prompts/adsi/nova_prompts.py functions."""

from __future__ import annotations

import pytest
from src.extractor.prompts.adsi.nova_prompts import NOVA_HYBRID_SYSTEM_PROMPT
from src.extractor.prompts.adsi.nova_prompts import NOVA_SYSTEM_PROMPT
from src.extractor.prompts.adsi.nova_prompts import build_nova_extraction_prompt
from src.extractor.prompts.adsi.nova_prompts import build_nova_hybrid_prompt
from src.textract.parser import ParsedEntry
from src.textract.parser import format_textract_for_prompt


class TestNovaSystemPrompt:
    """Tests for NOVA_SYSTEM_PROMPT constant."""

    def test_not_empty(self):
        """System prompt should be non-empty."""
        assert NOVA_SYSTEM_PROMPT
        assert len(NOVA_SYSTEM_PROMPT) > 100

    def test_mentions_json_output(self):
        """System prompt should instruct JSON output."""
        prompt_lower = NOVA_SYSTEM_PROMPT.lower()
        assert "json" in prompt_lower

    def test_mentions_extraction_task(self):
        """System prompt should mention the extraction task."""
        prompt_lower = NOVA_SYSTEM_PROMPT.lower()
        assert "extract" in prompt_lower or "extraction" in prompt_lower

    def test_structured_format(self):
        """Nova system prompt should use structured format (RULES, TASK, etc.)."""
        prompt_upper = NOVA_SYSTEM_PROMPT.upper()
        # Nova prompts typically use explicit section markers
        has_structured = (
            "RULE" in prompt_upper
            or "TASK" in prompt_upper
            or "OUTPUT" in prompt_upper
            or "1." in NOVA_SYSTEM_PROMPT
        )
        assert has_structured


class TestNovaHybridSystemPrompt:
    """Tests for NOVA_HYBRID_SYSTEM_PROMPT constant."""

    def test_not_empty(self):
        """Hybrid system prompt should be non-empty."""
        assert NOVA_HYBRID_SYSTEM_PROMPT
        assert len(NOVA_HYBRID_SYSTEM_PROMPT) > 100

    def test_mentions_textract(self):
        """Hybrid system prompt should mention Textract reference data."""
        prompt_lower = NOVA_HYBRID_SYSTEM_PROMPT.lower()
        assert "textract" in prompt_lower

    def test_mentions_steps_or_process(self):
        """Hybrid system prompt should describe a multi-step process."""
        prompt_upper = NOVA_HYBRID_SYSTEM_PROMPT.upper()
        has_process = (
            "STEP" in prompt_upper or "PROCESS" in prompt_upper or "1." in NOVA_HYBRID_SYSTEM_PROMPT
        )
        assert has_process

    def test_different_from_standard(self):
        """Hybrid system prompt should differ from standard prompt."""
        assert NOVA_HYBRID_SYSTEM_PROMPT != NOVA_SYSTEM_PROMPT


class TestBuildNovaExtractionPrompt:
    """Tests for build_nova_extraction_prompt() function."""

    def test_includes_page_num(self):
        """Page number should appear in prompt."""
        prompt = build_nova_extraction_prompt(5)
        assert "5" in prompt

    def test_page_1(self):
        """Prompt for page 1 formats correctly."""
        prompt = build_nova_extraction_prompt(1)
        assert "1" in prompt

    def test_page_100(self):
        """Prompt for large page number formats correctly."""
        prompt = build_nova_extraction_prompt(100)
        assert "100" in prompt

    def test_field_mapping_in_system_prompt(self):
        """FIELD_MAPPING_SPEC is in system prompt, not user prompt (for caching)."""
        prompt = build_nova_extraction_prompt(1)
        # Field specs moved to system prompt for prompt caching efficiency
        # User prompt should NOT contain the spec (it's in NOVA_SYSTEM_PROMPT)
        assert "page" in prompt.lower()  # Page context should be present
        # System prompt contains the field spec
        assert "ad_number" in NOVA_SYSTEM_PROMPT
        assert "regulatory_authority" in NOVA_SYSTEM_PROMPT

    def test_structured_extraction_header(self):
        """Nova prompt should have structured header (EXTRACTION REQUEST, etc.)."""
        prompt = build_nova_extraction_prompt(1)
        prompt_upper = prompt.upper()
        has_header = (
            "EXTRACTION" in prompt_upper or "REQUEST" in prompt_upper or "TASK" in prompt_upper
        )
        assert has_header

    def test_includes_numbered_instructions(self):
        """Nova prompt should have numbered instructions."""
        prompt = build_nova_extraction_prompt(1)
        # Should have numbered items
        has_numbered = "1." in prompt or "1)" in prompt
        assert has_numbered

    def test_returns_string(self):
        """Function should return a string."""
        prompt = build_nova_extraction_prompt(1)
        assert isinstance(prompt, str)


class TestBuildNovaHybridPrompt:
    """Tests for build_nova_hybrid_prompt() function.

    Note: build_nova_hybrid_prompt now accepts pre-formatted strings (textract_context: str),
    not ParsedEntry objects. Tests use format_textract_for_prompt to prepare context.
    """

    @pytest.fixture
    def sample_entries(self) -> list[ParsedEntry]:
        """Sample parsed entries for testing."""
        return [
            ParsedEntry(
                entry_index=0,
                entry_type="ad",
                raw_rows=[
                    ["FAA 2022-02-15", "Wing inspection", "", "", "15-FEB-2022"],
                ],
            ),
            ParsedEntry(
                entry_index=1,
                entry_type="sb",
                raw_rows=[
                    ["ASL560XL-72-19", "Engine maintenance"],
                ],
            ),
        ]

    @pytest.fixture
    def sample_textract_context(self, sample_entries) -> str:
        """Pre-formatted Textract context from sample entries."""
        return format_textract_for_prompt(sample_entries)

    def test_includes_page_num(self, sample_textract_context):
        """Page number should appear in prompt."""
        prompt = build_nova_hybrid_prompt(5, sample_textract_context)
        assert "5" in prompt

    def test_includes_textract_data(self, sample_textract_context):
        """Formatted Textract entries should appear in prompt."""
        prompt = build_nova_hybrid_prompt(1, sample_textract_context)
        assert "FAA 2022-02-15" in prompt or "2022-02-15" in prompt
        assert "ASL560XL-72-19" in prompt

    def test_empty_context_handling(self):
        """Empty textract_context should be included as-is."""
        empty_context = format_textract_for_prompt([])
        prompt = build_nova_hybrid_prompt(1, empty_context)
        prompt_lower = prompt.lower()
        assert "no textract" in prompt_lower

    def test_hybrid_extraction_header(self, sample_textract_context):
        """Nova hybrid prompt should have HYBRID EXTRACTION header."""
        prompt = build_nova_hybrid_prompt(1, sample_textract_context)
        prompt_upper = prompt.upper()
        has_header = "HYBRID" in prompt_upper or "EXTRACTION" in prompt_upper
        assert has_header

    def test_textract_reference_section(self, sample_textract_context):
        """Prompt should have TEXTRACT REFERENCE DATA section."""
        prompt = build_nova_hybrid_prompt(1, sample_textract_context)
        prompt_upper = prompt.upper()
        has_section = (
            "TEXTRACT" in prompt_upper or "REFERENCE" in prompt_upper or "DATA" in prompt_upper
        )
        assert has_section

    def test_returns_string(self, sample_textract_context):
        """Function should return a string."""
        prompt = build_nova_hybrid_prompt(1, sample_textract_context)
        assert isinstance(prompt, str)


class TestNovaFormatPageTextractForLlm:
    """Tests for Nova-specific format_textract_for_prompt() helper."""

    def test_empty_entries(self):
        """Empty list should return 'No Textract entries' message."""
        result = format_textract_for_prompt([])
        result_lower = result.lower()
        assert "no textract" in result_lower or "no entries" in result_lower

    def test_single_entry(self):
        """Single entry formats correctly."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="ad",
                raw_rows=[["FAA 2022-02-15", "Test description"]],
            )
        ]
        result = format_textract_for_prompt(entries)
        assert "FAA 2022-02-15" in result

    def test_multiple_entries(self):
        """Multiple entries are included."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="ad",
                raw_rows=[["AD-001", "First AD"]],
            ),
            ParsedEntry(
                entry_index=1,
                entry_type="sb",
                raw_rows=[["SB-001", "First SB"]],
            ),
        ]
        result = format_textract_for_prompt(entries)
        assert "AD-001" in result
        assert "SB-001" in result

    def test_row_formatting(self):
        """Rows should be formatted with separators."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="ad",
                raw_rows=[["Cell1", "Cell2", "Cell3"]],
            ),
        ]
        result = format_textract_for_prompt(entries)
        # Should contain the cells
        assert "Cell1" in result
        assert "|" in result  # Cell separator

    def test_entry_type_shown(self):
        """Entry type should be visible."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="sb",
                raw_rows=[["SB-001", "Test"]],
            ),
        ]
        result = format_textract_for_prompt(entries)
        result_upper = result.upper()
        assert "SB" in result_upper
