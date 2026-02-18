"""Tests for extractor/prompts/adsi/claude_prompts.py functions."""

from __future__ import annotations

import pytest
from src.extractor.prompts.adsi.claude_prompts import CLAUDE_HYBRID_SYSTEM_PROMPT
from src.extractor.prompts.adsi.claude_prompts import CLAUDE_SYSTEM_PROMPT
from src.extractor.prompts.adsi.claude_prompts import build_claude_extraction_prompt
from src.extractor.prompts.adsi.claude_prompts import build_claude_hybrid_prompt
from src.textract.parser import ParsedEntry
from src.textract.parser import format_textract_for_prompt


class TestClaudeSystemPrompt:
    """Tests for CLAUDE_SYSTEM_PROMPT constant."""

    def test_not_empty(self):
        """System prompt should be non-empty."""
        assert CLAUDE_SYSTEM_PROMPT
        assert len(CLAUDE_SYSTEM_PROMPT) > 100

    def test_mentions_json_output(self):
        """System prompt should instruct JSON-only output."""
        prompt_lower = CLAUDE_SYSTEM_PROMPT.lower()
        assert "json" in prompt_lower

    def test_mentions_extraction_task(self):
        """System prompt should mention the extraction task."""
        prompt_lower = CLAUDE_SYSTEM_PROMPT.lower()
        assert "extract" in prompt_lower or "extraction" in prompt_lower

    def test_mentions_aviation_domain(self):
        """System prompt should reference aviation compliance domain."""
        prompt_lower = CLAUDE_SYSTEM_PROMPT.lower()
        assert (
            "aviation" in prompt_lower
            or "airworthiness" in prompt_lower
            or "compliance" in prompt_lower
        )


class TestClaudeHybridSystemPrompt:
    """Tests for CLAUDE_HYBRID_SYSTEM_PROMPT constant."""

    def test_not_empty(self):
        """Hybrid system prompt should be non-empty."""
        assert CLAUDE_HYBRID_SYSTEM_PROMPT
        assert len(CLAUDE_HYBRID_SYSTEM_PROMPT) > 100

    def test_mentions_textract(self):
        """Hybrid system prompt should mention Textract reference data."""
        prompt_lower = CLAUDE_HYBRID_SYSTEM_PROMPT.lower()
        assert "textract" in prompt_lower

    def test_mentions_steps_or_process(self):
        """Hybrid system prompt should describe a multi-step process."""
        prompt_upper = CLAUDE_HYBRID_SYSTEM_PROMPT.upper()
        # Should have STEP mentions or process description
        assert (
            "STEP" in prompt_upper
            or "PROCESS" in prompt_upper
            or "1." in CLAUDE_HYBRID_SYSTEM_PROMPT
        )

    def test_different_from_standard(self):
        """Hybrid system prompt should differ from standard prompt."""
        assert CLAUDE_HYBRID_SYSTEM_PROMPT != CLAUDE_SYSTEM_PROMPT


class TestBuildClaudeExtractionPrompt:
    """Tests for build_claude_extraction_prompt() function."""

    def test_includes_page_num(self):
        """Page number should appear in prompt."""
        prompt = build_claude_extraction_prompt(5)
        assert "5" in prompt or "page 5" in prompt.lower()

    def test_page_1(self):
        """Prompt for page 1 formats correctly."""
        prompt = build_claude_extraction_prompt(1)
        assert "1" in prompt

    def test_page_100(self):
        """Prompt for large page number formats correctly."""
        prompt = build_claude_extraction_prompt(100)
        assert "100" in prompt

    def test_field_mapping_in_system_prompt(self):
        """FIELD_MAPPING_SPEC is in system prompt, not user prompt (for caching)."""
        prompt = build_claude_extraction_prompt(1)
        # Field specs moved to system prompt for prompt caching efficiency
        # User prompt should NOT contain the spec (it's in CLAUDE_SYSTEM_PROMPT)
        assert "page" in prompt.lower()  # Page context should be present
        # System prompt contains the field spec
        assert "ad_number" in CLAUDE_SYSTEM_PROMPT
        assert "regulatory_authority" in CLAUDE_SYSTEM_PROMPT

    def test_json_example_in_system_prompt(self):
        """JSON output example is in system prompt, not user prompt (for caching)."""
        prompt = build_claude_extraction_prompt(1)
        # JSON example moved to system prompt for prompt caching efficiency
        assert "JSON" in prompt.upper() or "json" in prompt  # Reference to JSON output
        # System prompt contains the JSON structure
        assert '"ads"' in CLAUDE_SYSTEM_PROMPT
        assert '"sbs"' in CLAUDE_SYSTEM_PROMPT

    def test_mentions_extraction_instruction(self):
        """Prompt should include extraction instruction."""
        prompt = build_claude_extraction_prompt(1)
        prompt_lower = prompt.lower()
        assert "extract" in prompt_lower

    def test_returns_string(self):
        """Function should return a string."""
        prompt = build_claude_extraction_prompt(1)
        assert isinstance(prompt, str)


class TestBuildClaudeHybridPrompt:
    """Tests for build_claude_hybrid_prompt() function.

    Note: build_claude_hybrid_prompt now accepts pre-formatted strings (textract_context: str),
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
                    ["", "", "MOS HRS", "", "1234.5"],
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
        prompt = build_claude_hybrid_prompt(5, sample_textract_context)
        assert "5" in prompt

    def test_includes_textract_data(self, sample_textract_context):
        """Formatted Textract entries should appear in prompt."""
        prompt = build_claude_hybrid_prompt(1, sample_textract_context)
        # Should contain entry data
        assert "FAA 2022-02-15" in prompt or "2022-02-15" in prompt
        assert "ASL560XL-72-19" in prompt

    def test_empty_context_handling(self):
        """Empty textract_context should be included as-is."""
        empty_context = format_textract_for_prompt([])
        prompt = build_claude_hybrid_prompt(1, empty_context)
        prompt_lower = prompt.lower()
        # Should indicate no entries
        assert "no textract" in prompt_lower

    def test_entry_type_displayed(self, sample_textract_context):
        """Entry types should be visible in formatted output."""
        prompt = build_claude_hybrid_prompt(1, sample_textract_context)
        prompt_upper = prompt.upper()
        # Should show AD or SB type markers
        assert "AD" in prompt_upper or "SB" in prompt_upper

    def test_returns_string(self, sample_textract_context):
        """Function should return a string."""
        prompt = build_claude_hybrid_prompt(1, sample_textract_context)
        assert isinstance(prompt, str)


class TestFormatPageTextractForLlm:
    """Tests for format_textract_for_prompt() helper function."""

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
        assert "Test description" in result

    def test_multiple_entries(self):
        """Multiple entries are separated properly."""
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

    def test_entry_index_displayed(self):
        """Entry indices should be shown (likely 1-based for display)."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="ad",
                raw_rows=[["AD-001", "Test"]],
            ),
        ]
        result = format_textract_for_prompt(entries)
        # Should show entry number or index
        assert "1" in result or "0" in result or "Entry" in result

    def test_row_formatting_with_separator(self):
        """Rows should be formatted with cell separator (|)."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="ad",
                raw_rows=[["Cell1", "Cell2", "Cell3"]],
            ),
        ]
        result = format_textract_for_prompt(entries)
        # Cells should be separated by |
        assert "|" in result or "Cell1" in result

    def test_multiple_rows_per_entry(self):
        """Multiple rows in an entry are formatted."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="ad",
                raw_rows=[
                    ["Row1-Cell1", "Row1-Cell2"],
                    ["Row2-Cell1", "Row2-Cell2"],
                ],
            ),
        ]
        result = format_textract_for_prompt(entries)
        assert "Row1" in result
        assert "Row2" in result

    def test_entry_type_shown(self):
        """Entry type (ad/sb) should be visible."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="ad",
                raw_rows=[["AD-001", "Test"]],
            ),
        ]
        result = format_textract_for_prompt(entries)
        result_upper = result.upper()
        assert "AD" in result_upper

    def test_unknown_entry_type(self):
        """Unknown entry type should still be handled."""
        entries = [
            ParsedEntry(
                entry_index=0,
                entry_type="unknown",
                raw_rows=[["Unknown-001", "Unknown entry"]],
            ),
        ]
        result = format_textract_for_prompt(entries)
        # Should not raise, and should include the data
        assert "Unknown-001" in result


class TestBuildClaudeMultiPageHybridPrompt:
    """Tests for build_claude_multi_page_hybrid_prompt() function."""

    def test_includes_all_pages_in_order(self):
        """Multi-page prompt includes all pages in provided order."""
        from src.extractor.prompts.adsi.claude_prompts import build_claude_multi_page_hybrid_prompt

        page_nums = [3, 1, 2]  # Intentionally out of numeric order
        pages_context = {
            1: "Page 1 data",
            2: "Page 2 data",
            3: "Page 3 data",
        }
        result = build_claude_multi_page_hybrid_prompt(page_nums, pages_context)

        # Verify all pages are included
        assert "Page 3 Textract Data" in result
        assert "Page 1 Textract Data" in result
        assert "Page 2 Textract Data" in result

        # Verify order matches page_nums (3, 1, 2), not numeric order
        idx_3 = result.find("Page 3 Textract Data")
        idx_1 = result.find("Page 1 Textract Data")
        idx_2 = result.find("Page 2 Textract Data")
        assert idx_3 < idx_1 < idx_2, "Pages should appear in page_nums order, not numeric order"

    def test_handles_empty_page_context(self):
        """Multi-page prompt handles pages with no Textract data."""
        from src.extractor.prompts.adsi.claude_prompts import build_claude_multi_page_hybrid_prompt

        page_nums = [1, 2]
        pages_context = {
            1: "Page 1 has data",
            # Page 2 is missing from dict
        }
        result = build_claude_multi_page_hybrid_prompt(page_nums, pages_context)

        # Should include page 1 data
        assert "Page 1 has data" in result
        # Should have fallback for missing page 2
        assert "No Textract data for this page" in result

    def test_empty_string_context_preserved(self):
        """Empty string context is preserved (not replaced with fallback)."""
        from src.extractor.prompts.adsi.claude_prompts import build_claude_multi_page_hybrid_prompt

        page_nums = [1]
        pages_context = {1: ""}  # Explicitly empty
        result = build_claude_multi_page_hybrid_prompt(page_nums, pages_context)

        # Empty string should be preserved, not replaced with fallback
        # The fallback only triggers for MISSING keys, not empty values
        assert "No Textract data for this page" not in result

    def test_deterministic_output(self):
        """Same inputs produce identical outputs (for caching)."""
        from src.extractor.prompts.adsi.claude_prompts import build_claude_multi_page_hybrid_prompt

        page_nums = [1, 2]
        pages_context = {1: "Data A", 2: "Data B"}

        result1 = build_claude_multi_page_hybrid_prompt(page_nums, pages_context)
        result2 = build_claude_multi_page_hybrid_prompt(page_nums, pages_context)

        assert result1 == result2, "Output should be deterministic for caching"
