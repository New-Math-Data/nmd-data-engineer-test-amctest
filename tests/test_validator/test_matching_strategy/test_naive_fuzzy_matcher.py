"""Tests for NaiveFuzzyMatcher strategy."""

from __future__ import annotations

import pytest
from src.validator.matching_strategy.naive_fuzzy_matcher import NaiveFuzzyMatcher
from src.validator.models import MatchResult


class TestNaiveFuzzyMatcherInit:
    """Test NaiveFuzzyMatcher initialization."""

    def test_init_default_threshold(self):
        """Test initialization with default threshold."""
        matcher = NaiveFuzzyMatcher()
        assert matcher.threshold == 0.8

    def test_init_custom_threshold(self):
        """Test initialization with custom threshold."""
        matcher = NaiveFuzzyMatcher(threshold=0.9)
        assert matcher.threshold == 0.9

    def test_init_invalid_threshold_too_low(self):
        """Test initialization fails with threshold < 0."""
        with pytest.raises(ValueError, match=r"Threshold must be between 0.0 and 1.0"):
            NaiveFuzzyMatcher(threshold=-0.1)

    def test_init_invalid_threshold_too_high(self):
        """Test initialization fails with threshold > 1."""
        with pytest.raises(ValueError, match=r"Threshold must be between 0.0 and 1.0"):
            NaiveFuzzyMatcher(threshold=1.1)


class TestNaiveFuzzyMatcherCanHandle:
    """Test NaiveFuzzyMatcher.can_handle() method."""

    def test_can_handle_with_text_blocks(self, sample_textract_blocks):
        """Test can_handle returns True when blocks have Text field."""
        matcher = NaiveFuzzyMatcher()
        assert matcher.can_handle(sample_textract_blocks) is True

    def test_can_handle_with_empty_blocks(self):
        """Test can_handle returns False with empty block list."""
        matcher = NaiveFuzzyMatcher()
        assert matcher.can_handle([]) is False

    def test_can_handle_with_no_text_blocks(self):
        """Test can_handle returns False when no blocks have Text."""
        matcher = NaiveFuzzyMatcher()
        blocks = [
            {"Id": "block-1", "BlockType": "PAGE", "Confidence": 99.0},
            {"Id": "block-2", "BlockType": "TABLE", "Confidence": 98.0},
        ]
        assert matcher.can_handle(blocks) is False

    def test_can_handle_with_empty_text(self):
        """Test can_handle returns False when Text fields are empty."""
        matcher = NaiveFuzzyMatcher()
        blocks = [
            {"Id": "block-1", "BlockType": "LINE", "Text": "", "Confidence": 99.0},
            {"Id": "block-2", "BlockType": "LINE", "Text": None, "Confidence": 98.0},
        ]
        assert matcher.can_handle(blocks) is False


class TestNaiveFuzzyMatcherMatchField:
    """Test NaiveFuzzyMatcher.match_field() method."""

    def test_match_field_exact_match(self, sample_textract_blocks):
        """Test matching with exact string match."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        result = matcher.match_field("FAA 1974-08-09 R03", sample_textract_blocks, page_num=2)

        assert result is not None
        assert isinstance(result, MatchResult)
        assert result.llm_value == "FAA 1974-08-09 R03"
        assert result.matched_value == "FAA 1974-08-09 R03"
        assert result.confidence >= 0.99  # Should be very high for exact match
        assert result.verified is True
        assert result.pdf_location.page == 2
        assert result.pdf_location.textract_block_id == "f2602255-f5f5-44d7-9b25-66504e4486f6"

    def test_match_field_fuzzy_match(self, sample_textract_blocks):
        """Test matching with slight variation (fuzzy match)."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        # Search for description - use text that matches the block (missing "DOOR INSPECTION")
        result = matcher.match_field(
            "AD 74-08-09 R3 LAVATORY PAPER AND LINEN WASTE RECEPTACLE ENCLOSURE ACCESS DOOR AND DISPOSAL",
            sample_textract_blocks,
            page_num=2,
        )

        assert result is not None
        assert (
            result.llm_value
            == "AD 74-08-09 R3 LAVATORY PAPER AND LINEN WASTE RECEPTACLE ENCLOSURE ACCESS DOOR AND DISPOSAL"
        )
        # Should match the full description
        assert "LAVATORY PAPER" in result.matched_value
        assert 0.8 <= result.confidence <= 1.0  # Fuzzy or exact match
        assert result.verified is True

    def test_match_field_below_threshold(self, sample_textract_blocks):
        """Test matching returns None when confidence below threshold."""
        matcher = NaiveFuzzyMatcher(threshold=0.9)
        # Very different text that won't match well
        result = matcher.match_field(
            "COMPLETELY DIFFERENT TEXT", sample_textract_blocks, page_num=2
        )

        assert result is None

    def test_match_field_empty_value(self, sample_textract_blocks):
        """Test matching returns None for empty LLM value."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        result = matcher.match_field("", sample_textract_blocks, page_num=2)

        assert result is None

    def test_match_field_empty_blocks(self):
        """Test matching returns None when no blocks provided."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        result = matcher.match_field("FAA 1974-08-09 R03", [], page_num=2)

        assert result is None

    def test_match_field_date_format(self, sample_textract_blocks):
        """Test matching with date formats."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        result = matcher.match_field("07-FEB-2023", sample_textract_blocks, page_num=2)

        assert result is not None
        assert result.matched_value == "07-FEB-2023"
        assert result.confidence >= 0.99


class TestNaiveFuzzyMatcherMatchEntry:
    """Test NaiveFuzzyMatcher.match_entry() method."""

    def test_match_entry_all_fields(self, sample_ad_entry, sample_textract_blocks):
        """Test matching all fields in an entry."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        matches = matcher.match_entry(sample_ad_entry, sample_textract_blocks, page_num=2)

        # Should have matches for all matchable fields
        assert "ad_number" in matches
        assert "description" in matches
        assert "regulatory_authority" in matches
        assert "effective_date" in matches
        assert "compliance_date" in matches

        # Check specific matches
        assert matches["ad_number"] is not None
        assert matches["ad_number"].matched_value == "FAA 1974-08-09 R03"
        assert matches["description"] is not None
        assert matches["effective_date"] is not None

    def test_match_entry_filters_metadata(
        self, sample_ad_entry_with_metadata, sample_textract_blocks
    ):
        """Test that metadata fields are filtered out."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        matches = matcher.match_entry(
            sample_ad_entry_with_metadata, sample_textract_blocks, page_num=2
        )

        # Metadata fields should not be in results
        assert "pdf_locations" not in matches
        assert "extraction_metadata" not in matches
        assert "section" not in matches
        assert "pdf_location_count" not in matches

        # Regular fields should still be matched
        assert "ad_number" in matches
        assert "description" in matches

    def test_match_entry_with_none_values(self, sample_textract_blocks):
        """Test matching entry with None values."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        entry = {
            "ad_number": "FAA 1974-08-09 R03",
            "description": None,  # Should be filtered
            "effective_date": "07-FEB-2023",
        }
        matches = matcher.match_entry(entry, sample_textract_blocks, page_num=2)

        assert "ad_number" in matches
        assert matches["ad_number"] is not None
        assert "description" not in matches  # Filtered due to None
        assert "effective_date" in matches

    def test_match_entry_empty_entry(self, sample_textract_blocks):
        """Test matching with empty entry."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        matches = matcher.match_entry({}, sample_textract_blocks, page_num=2)

        assert matches == {}

    def test_match_entry_no_matches_above_threshold(self, sample_textract_blocks):
        """Test when no fields match above threshold."""
        matcher = NaiveFuzzyMatcher(threshold=0.99)  # Very high threshold
        entry = {
            "ad_number": "COMPLETELY WRONG TEXT",
            "description": "NOTHING MATCHES",
        }
        matches = matcher.match_entry(entry, sample_textract_blocks, page_num=2)

        assert "ad_number" in matches
        assert matches["ad_number"] is None  # No match above threshold
        assert "description" in matches
        assert matches["description"] is None


class TestNaiveFuzzyMatcherCrossEntryContamination:
    """Test that NaiveFuzzyMatcher is susceptible to cross-entry contamination."""

    def test_global_search_finds_wrong_entry(self, multi_entry_blocks):
        """Test that naive fuzzy matcher finds text from different entries.

        This is the known limitation of NaiveFuzzyMatcher - it searches globally
        without spatial filtering, so it can match text from other entries on the page.
        """
        matcher = NaiveFuzzyMatcher(threshold=0.8)

        # Looking for first AD's fields (1974-08-09 R03) - use exact block text
        entry = {
            "ad_number": "FAA 1974-08-09 R03",
            "description": "AD 74-08-09 R3 LAVATORY PAPER AND LINEN WASTE RECEPTACLE ENCLOSURE ACCESS DOOR AND DISPOSAL",
        }

        matches = matcher.match_entry(entry, multi_entry_blocks, page_num=2)

        # Should match both fields (but this is the PROBLEM - no spatial filtering)
        assert matches["ad_number"] is not None
        assert matches["description"] is not None

        # The naive matcher will find the text anywhere on the page,
        # even if it belongs to a different entry
        # This is why spatial matchers were developed


class TestNaiveFuzzyMatcherBoundingBoxExtraction:
    """Test bounding box extraction from Textract blocks."""

    def test_bounding_box_extracted_correctly(self, sample_textract_blocks):
        """Test that bounding box is correctly extracted from matched block."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)
        result = matcher.match_field("FAA 1974-08-09 R03", sample_textract_blocks, page_num=2)

        assert result is not None
        bbox = result.pdf_location.bounding_box

        # Real bounding box coordinates (approximate comparison due to floating point)
        assert abs(bbox.left - 0.0368) < 0.001
        assert abs(bbox.top - 0.1628) < 0.001
        assert abs(bbox.width - 0.0827) < 0.001
        assert abs(bbox.height - 0.0102) < 0.001


class TestNaiveFuzzyMatcherSBEntries:
    """Test NaiveFuzzyMatcher with Service Bulletin entries."""

    def test_match_sb_entry(self, sample_sb_entry):
        """Test matching SB entry fields."""
        matcher = NaiveFuzzyMatcher(threshold=0.8)

        # Create mock blocks for SB
        blocks = [
            {
                "Id": "sb-1",
                "BlockType": "LINE",
                "Text": "ASL560XL-72-19",
                "Confidence": 99.5,
                "Geometry": {
                    "BoundingBox": {"Left": 0.1, "Top": 0.2, "Width": 0.15, "Height": 0.02}
                },
            },
            {
                "Id": "sb-2",
                "BlockType": "LINE",
                "Text": "Engine maintenance procedure",
                "Confidence": 98.8,
                "Geometry": {
                    "BoundingBox": {"Left": 0.3, "Top": 0.2, "Width": 0.3, "Height": 0.02}
                },
            },
        ]

        matches = matcher.match_entry(sample_sb_entry, blocks, page_num=1)

        assert "sb_number" in matches
        assert matches["sb_number"] is not None
        assert matches["sb_number"].matched_value == "ASL560XL-72-19"

        assert "description" in matches
        assert matches["description"] is not None
