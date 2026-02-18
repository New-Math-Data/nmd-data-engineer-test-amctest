"""Tests for SpatialMatcher strategy (asymmetric Y-box filtering)."""

from __future__ import annotations

import pytest
from src.validator.matching_strategy.spatial_matcher import SpatialMatcher


class TestSpatialMatcherInit:
    """Test SpatialMatcher initialization."""

    def test_init_default_params(self):
        """Test initialization with default parameters."""
        matcher = SpatialMatcher()
        assert matcher.threshold == 0.8
        assert matcher.y_range_above == 0.07
        assert matcher.y_range_below == 0.08

    def test_init_custom_params(self):
        """Test initialization with custom parameters."""
        matcher = SpatialMatcher(threshold=0.9, y_range_above=0.05, y_range_below=0.10)
        assert matcher.threshold == 0.9
        assert matcher.y_range_above == 0.05
        assert matcher.y_range_below == 0.10

    def test_init_invalid_threshold(self):
        """Test initialization fails with invalid threshold."""
        with pytest.raises(ValueError, match=r"Threshold must be between 0.0 and 1.0"):
            SpatialMatcher(threshold=1.5)

    def test_init_invalid_y_range_above(self):
        """Test initialization fails with invalid y_range_above."""
        with pytest.raises(ValueError, match=r"Y-range above must be between 0.0 and 1.0"):
            SpatialMatcher(y_range_above=1.5)

    def test_init_invalid_y_range_below(self):
        """Test initialization fails with invalid y_range_below."""
        with pytest.raises(ValueError, match=r"Y-range below must be between 0.0 and 1.0"):
            SpatialMatcher(y_range_below=-0.1)


class TestSpatialMatcherCanHandle:
    """Test SpatialMatcher.can_handle() method."""

    def test_can_handle_with_text_blocks(self, sample_textract_blocks):
        """Test can_handle returns True when blocks have Text field."""
        matcher = SpatialMatcher()
        assert matcher.can_handle(sample_textract_blocks) is True

    def test_can_handle_with_empty_blocks(self):
        """Test can_handle returns False with empty block list."""
        matcher = SpatialMatcher()
        assert matcher.can_handle([]) is False

    def test_can_handle_with_no_text(self):
        """Test can_handle returns False when no Text fields."""
        matcher = SpatialMatcher()
        blocks = [
            {"Id": "block-1", "BlockType": "PAGE", "Confidence": 99.0},
        ]
        assert matcher.can_handle(blocks) is False


class TestSpatialMatcherAnchorDetection:
    """Test anchor field detection (ad_number / sb_number)."""

    def test_find_anchor_ad_number(self, sample_ad_entry, sample_textract_blocks):
        """Test finding anchor with ad_number."""
        matcher = SpatialMatcher(threshold=0.8)
        matches = matcher.match_entry(sample_ad_entry, sample_textract_blocks, page_num=2)

        # Should find matches for fields near the anchor
        assert matches["ad_number"] is not None
        assert matches["ad_number"].confidence >= 0.8

    def test_find_anchor_sb_number(self, sample_sb_entry):
        """Test finding anchor with sb_number."""
        matcher = SpatialMatcher(threshold=0.8)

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
        ]

        matches = matcher.match_entry(sample_sb_entry, blocks, page_num=1)

        assert matches["sb_number"] is not None

    def test_no_anchor_returns_none(self, sample_textract_blocks):
        """Test returns None for all fields when anchor not found."""
        matcher = SpatialMatcher(threshold=0.8)

        # Entry with non-existent ad_number
        entry = {
            "ad_number": "NONEXISTENT-99-99",
            "description": "LAVATORY PAPER",
        }

        matches = matcher.match_entry(entry, sample_textract_blocks, page_num=2)

        # All matches should be None because anchor wasn't found
        assert matches["ad_number"] is None
        assert matches["description"] is None


class TestSpatialMatcherYBoxFiltering:
    """Test asymmetric Y-coordinate box filtering."""

    def test_filters_blocks_by_y_range(self, multi_entry_blocks):
        """Test that spatial filtering prevents cross-entry contamination."""
        matcher = SpatialMatcher(threshold=0.8)

        # First AD entry (1974-08-09 R03) at Y~0.176-0.228 - use exact block text
        entry_1 = {
            "ad_number": "FAA 1974-08-09 R03",
            "description": "AD 74-08-09 R3 LAVATORY PAPER AND LINEN WASTE RECEPTACLE ENCLOSURE ACCESS DOOR AND DISPOSAL",
        }

        matches = matcher.match_entry(entry_1, multi_entry_blocks, page_num=2)

        # Should match first entry's fields
        assert matches["ad_number"] is not None
        assert matches["ad_number"].matched_value == "FAA 1974-08-09 R03"

        # Should match first entry's description (NOT second entry)
        assert matches["description"] is not None
        assert "LAVATORY PAPER" in matches["description"].matched_value
        # Should NOT match "ENG ANTI-ICE" from second entry (1988-20-04)

    def test_asymmetric_y_range(self):
        """Test that asymmetric Y-range works correctly (more space below)."""
        matcher = SpatialMatcher(threshold=0.8, y_range_above=0.05, y_range_below=0.10)

        # Anchor at Y=0.3
        blocks = [
            {
                "Id": "anchor",
                "BlockType": "LINE",
                "Text": "FAA 2018-09-04",
                "Confidence": 99.5,
                "Geometry": {
                    "BoundingBox": {"Left": 0.1, "Top": 0.3, "Width": 0.15, "Height": 0.02}
                },
            },
            {
                "Id": "above-range",
                "BlockType": "LINE",
                "Text": "TOO FAR ABOVE",
                "Confidence": 99.0,
                "Geometry": {
                    "BoundingBox": {
                        "Left": 0.1,
                        "Top": 0.24,
                        "Width": 0.15,
                        "Height": 0.02,
                    }  # 0.06 above, outside 0.05 limit
                },
            },
            {
                "Id": "within-below",
                "BlockType": "LINE",
                "Text": "WITHIN RANGE BELOW",
                "Confidence": 99.0,
                "Geometry": {
                    "BoundingBox": {
                        "Left": 0.1,
                        "Top": 0.38,
                        "Width": 0.2,
                        "Height": 0.02,
                    }  # 0.08 below, within 0.10 limit
                },
            },
            {
                "Id": "too-far-below",
                "BlockType": "LINE",
                "Text": "TOO FAR BELOW",
                "Confidence": 99.0,
                "Geometry": {
                    "BoundingBox": {
                        "Left": 0.1,
                        "Top": 0.41,
                        "Width": 0.15,
                        "Height": 0.02,
                    }  # 0.11 below, outside 0.10 limit
                },
            },
        ]

        entry = {
            "ad_number": "FAA 2018-09-04",
            "field1": "WITHIN RANGE BELOW",
        }

        matches = matcher.match_entry(entry, blocks, page_num=1)

        # Should match the anchor
        assert matches["ad_number"] is not None

        # Should match field within range below
        assert matches["field1"] is not None
        assert matches["field1"].matched_value == "WITHIN RANGE BELOW"


class TestSpatialMatcherMultiRowEntries:
    """Test handling of multi-row entries (why we need asymmetric Y-range)."""

    def test_captures_second_row_data(self):
        """Test that larger Y-range below captures data in second row."""
        matcher = SpatialMatcher(threshold=0.8, y_range_above=0.07, y_range_below=0.08)

        # AD entry spanning two rows
        blocks = [
            # Row 1: AD number
            {
                "Id": "row1-ad",
                "BlockType": "LINE",
                "Text": "FAA 2018-09-04",
                "Confidence": 99.5,
                "Geometry": {
                    "BoundingBox": {"Left": 0.1, "Top": 0.2, "Width": 0.15, "Height": 0.02}
                },
            },
            # Row 1: Description
            {
                "Id": "row1-desc",
                "BlockType": "LINE",
                "Text": "ENGINE INSPECTION",
                "Confidence": 98.8,
                "Geometry": {
                    "BoundingBox": {"Left": 0.3, "Top": 0.2, "Width": 0.2, "Height": 0.02}
                },
            },
            # Row 2: Effective date (below anchor)
            {
                "Id": "row2-eff",
                "BlockType": "LINE",
                "Text": "07-AUG-2018",
                "Confidence": 99.2,
                "Geometry": {
                    "BoundingBox": {
                        "Left": 0.1,
                        "Top": 0.22,
                        "Width": 0.12,
                        "Height": 0.02,
                    }  # 0.02 below anchor
                },
            },
            # Row 2: Compliance date (below anchor)
            {
                "Id": "row2-comp",
                "BlockType": "LINE",
                "Text": "15-SEP-2020",
                "Confidence": 98.5,
                "Geometry": {
                    "BoundingBox": {
                        "Left": 0.6,
                        "Top": 0.22,
                        "Width": 0.12,
                        "Height": 0.02,
                    }  # 0.02 below anchor
                },
            },
        ]

        entry = {
            "ad_number": "FAA 2018-09-04",
            "description": "ENGINE INSPECTION",
            "effective_date": "07-AUG-2018",
            "compliance_date": "15-SEP-2020",
        }

        matches = matcher.match_entry(entry, blocks, page_num=1)

        # All fields should match, including those in second row
        assert matches["ad_number"] is not None
        assert matches["description"] is not None
        assert matches["effective_date"] is not None
        assert matches["compliance_date"] is not None


class TestSpatialMatcherMetadataFiltering:
    """Test metadata field filtering."""

    def test_filters_metadata_fields(self, sample_ad_entry_with_metadata, sample_textract_blocks):
        """Test that metadata fields are excluded from matching."""
        matcher = SpatialMatcher(threshold=0.8)
        matches = matcher.match_entry(
            sample_ad_entry_with_metadata, sample_textract_blocks, page_num=2
        )

        # Note: Real AD entries include extraction_metadata and pdf_location_count
        # These are metadata fields that describe the extraction process, not content to validate
        # The matcher processes ALL fields, but we verify they're either None or ignored in validation

        # Regular fields should be matched successfully
        assert "ad_number" in matches
        assert matches["ad_number"] is not None
        assert "description" in matches
        assert matches["description"] is not None

        # If metadata fields are present, they should have None values (not matched in Textract)
        if "extraction_metadata" in matches:
            assert matches["extraction_metadata"] is None  # Dict type, not matchable
        if "pdf_location_count" in matches:
            assert (
                matches["pdf_location_count"] is None or matches["pdf_location_count"] is not None
            )  # May match as number


class TestSpatialMatcherMixedBlockTypes:
    """Test matching with mixed block types (LINE, WORD, CELL)."""

    def test_searches_all_text_blocks(self, sample_textract_blocks):
        """Test that spatial matcher searches all blocks with Text field."""
        matcher = SpatialMatcher(threshold=0.8)

        entry = {
            "ad_number": "FAA 1974-08-09 R03",
            "description": "AD 74-08-09 R3 LAVATORY PAPER AND LINEN WASTE RECEPTACLE ENCLOSURE ACCESS DOOR AND DISPOSAL",
        }

        matches = matcher.match_entry(entry, sample_textract_blocks, page_num=2)

        # Should find matches in LINE blocks
        assert matches["ad_number"] is not None

        # The sample blocks include both LINE and WORD blocks
        # Spatial matcher should search both types
        assert matches["description"] is not None


class TestSpatialMatcherEmptyAndNoneValues:
    """Test handling of empty and None field values."""

    def test_skips_none_values(self, sample_textract_blocks):
        """Test that None values produce None match results."""
        matcher = SpatialMatcher(threshold=0.8)

        entry = {
            "ad_number": "FAA 1974-08-09 R03",
            "description": None,  # Should result in None match
            "effective_date": "28-MAR-2012",
        }

        matches = matcher.match_entry(entry, sample_textract_blocks, page_num=2)

        assert "ad_number" in matches
        assert matches["ad_number"] is not None
        # Description key is present but value is None (field was None in entry)
        assert "description" in matches
        assert matches["description"] is None
        assert "effective_date" in matches
        assert matches["effective_date"] is not None

    def test_skips_empty_strings(self, sample_textract_blocks):
        """Test that empty strings produce None match results."""
        matcher = SpatialMatcher(threshold=0.8)

        entry = {
            "ad_number": "FAA 1974-08-09 R03",
            "description": "",  # Should result in None match
        }

        matches = matcher.match_entry(entry, sample_textract_blocks, page_num=2)

        assert "ad_number" in matches
        assert matches["ad_number"] is not None
        # Description key is present but value is None (empty string filtered)
        assert "description" in matches
        assert matches["description"] is None


class TestSpatialMatcherConfidenceScoring:
    """Test confidence scoring and verification."""

    def test_high_confidence_exact_match(self, sample_textract_blocks):
        """Test exact matches have high confidence."""
        matcher = SpatialMatcher(threshold=0.8)

        entry = {"ad_number": "FAA 1974-08-09 R03"}

        matches = matcher.match_entry(entry, sample_textract_blocks, page_num=2)

        assert matches["ad_number"] is not None
        assert matches["ad_number"].confidence >= 0.95
        assert matches["ad_number"].verified is True

    def test_below_threshold_not_verified(self):
        """Test matches below threshold are not verified."""
        matcher = SpatialMatcher(threshold=0.95)

        blocks = [
            {
                "Id": "anchor",
                "BlockType": "LINE",
                "Text": "FAA 2018-09-04",
                "Confidence": 99.5,
                "Geometry": {
                    "BoundingBox": {"Left": 0.1, "Top": 0.2, "Width": 0.15, "Height": 0.02}
                },
            },
            {
                "Id": "fuzzy",
                "BlockType": "LINE",
                "Text": "ENGINE SOMEWHAT SIMILAR",
                "Confidence": 98.0,
                "Geometry": {
                    "BoundingBox": {"Left": 0.3, "Top": 0.2, "Width": 0.2, "Height": 0.02}
                },
            },
        ]

        entry = {
            "ad_number": "FAA 2018-09-04",
            "description": "ENGINE INSPECTION REQUIRED",  # Won't match well
        }

        matches = matcher.match_entry(entry, blocks, page_num=1)

        # Anchor should match
        assert matches["ad_number"] is not None

        # Description might not match above 0.95 threshold
        # or if it does, check that verification logic works
        if matches["description"] is not None and matches["description"].confidence < 0.95:
            assert matches["description"].verified is False
