"""Spatial matching strategy using asymmetric Y-coordinate filtering on all text blocks."""

from __future__ import annotations

import logging
from typing import Any

from rapidfuzz import fuzz
from src.validator.matching_strategy.matching_strategy import MatchingStrategy
from src.validator.models import BoundingBox
from src.validator.models import MatchResult
from src.validator.models import PDFLocation


class SpatialMatcher(MatchingStrategy):
    """Matching strategy using original fuzzy logic with spatial Y-range filtering.

    This is the "fourth strategy" - takes the original FuzzyMatcher approach
    (search ALL text blocks: WORD, LINE, CELL) but adds spatial filtering
    around the anchor field (AD number / SB number).

    Key features:
    1. Searches ALL blocks with "Text" field (not just LINE blocks)
    2. Uses asymmetric Y-range: small above anchor, larger below
    3. Accounts for multi-row entries (AD entries span 2 rows)

    This combines the breadth of the original matcher with spatial isolation
    to prevent cross-entry contamination.

    Example:
        >>> matcher = SpatialMatcher(threshold=0.8)
        >>> entry = {"ad_number": "2018-09-04", "description": "..."}
        >>> matches = matcher.match_entry(entry, blocks, page_num=1)
    """

    def __init__(
        self,
        threshold: float = 0.8,
        y_range_above: float = 0.07,
        y_range_below: float = 0.08,
    ):
        """Initialize spatial matcher.

        Args:
            threshold: Minimum confidence threshold for matches (0.0-1.0)
            y_range_above: Y-coordinate range above anchor (0.0-1.0, as fraction of page height)
                          Default 0.07 = 7% above anchor (includes table header rows)
            y_range_below: Y-coordinate range below anchor (0.0-1.0, as fraction of page height)
                          Default 0.08 = 8% below anchor (captures full multi-row entries)
        """
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"Threshold must be between 0.0 and 1.0, got {threshold}")

        if not 0.0 <= y_range_above <= 1.0:
            raise ValueError(f"Y-range above must be between 0.0 and 1.0, got {y_range_above}")

        if not 0.0 <= y_range_below <= 1.0:
            raise ValueError(f"Y-range below must be between 0.0 and 1.0, got {y_range_below}")

        self.threshold = threshold
        self.y_range_above = y_range_above
        self.y_range_below = y_range_below
        self.logger = logging.getLogger(__name__)

    def can_handle(self, textract_blocks: list[dict[str, Any]]) -> bool:
        """Check if textract blocks contain any text blocks.

        Args:
            textract_blocks: List of Textract blocks

        Returns:
            True if any blocks with "Text" field are present
        """
        return any("Text" in block and block.get("Text") for block in textract_blocks)

    def match_entry(
        self,
        entry: dict[str, Any],
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> dict[str, MatchResult | None]:
        """Match entry fields using spatial filtering around anchor point.

        Args:
            entry: Dictionary of field names to values
            textract_blocks: Textract blocks for the page
            page_num: Page number (1-indexed)

        Returns:
            Dictionary mapping field names to MatchResult objects
        """
        # Filter to blocks with text
        text_blocks = [b for b in textract_blocks if b.get("Text")]

        if not text_blocks:
            self.logger.warning(f"No text blocks found on page {page_num}")
            # Return None only for matchable fields
            return {
                field: None
                for field, value in entry.items()
                if self._is_matchable_field(field, value)
            }

        # Determine primary field for anchor
        primary_field = self._get_primary_field(entry)

        if not primary_field or primary_field not in entry:
            self.logger.warning(f"No primary field found in entry: {list(entry.keys())}")
            # Return None only for matchable fields
            return {
                field: None
                for field, value in entry.items()
                if self._is_matchable_field(field, value)
            }

        primary_value = entry[primary_field]

        # Find anchor block
        anchor_block = self._find_anchor(primary_value, text_blocks)

        if not anchor_block:
            self.logger.warning(
                f"Could not find anchor for {primary_field}='{primary_value}' on page {page_num}"
            )
            # Return None only for matchable fields
            return {
                field: None
                for field, value in entry.items()
                if self._is_matchable_field(field, value)
            }

        # Get asymmetric Y-coordinate range around anchor
        anchor_y = anchor_block["Geometry"]["BoundingBox"]["Top"]
        y_min = anchor_y - self.y_range_above  # Small range above
        y_max = anchor_y + self.y_range_below  # Larger range below (for multi-row entries)

        # Filter text blocks to Y-range
        filtered_blocks = [
            b for b in text_blocks if y_min <= b["Geometry"]["BoundingBox"]["Top"] <= y_max
        ]

        self.logger.info(
            f"Found anchor at Y={anchor_y:.4f}, filtered to {len(filtered_blocks)} text blocks "
            f"(Y range: [{y_min:.4f}, {y_max:.4f}], asymmetric: -{self.y_range_above:.3f}/+{self.y_range_below:.3f}) "
            f"for {primary_field}='{primary_value}'"
        )

        # Match each field within filtered blocks
        results: dict[str, MatchResult | None] = {}

        for field_name, field_value in entry.items():
            # Skip non-matchable fields (None, dicts, lists, metadata, etc.)
            if not self._is_matchable_field(field_name, field_value):
                results[field_name] = None
                continue

            match = self._match_field(str(field_value), filtered_blocks, page_num)
            results[field_name] = match

        return results

    def _get_primary_field(self, entry: dict[str, Any]) -> str | None:
        """Determine the primary field for anchor identification.

        Args:
            entry: Entry dictionary

        Returns:
            Field name to use for anchor (ad_number or sb_number)
        """
        if "ad_number" in entry:
            return "ad_number"
        elif "sb_number" in entry:
            return "sb_number"
        return None

    def _find_anchor(
        self, primary_value: str, text_blocks: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        """Find the block containing the primary field value.

        Args:
            primary_value: Value to search for (e.g., "2018-09-04")
            text_blocks: List of text blocks

        Returns:
            Best matching block, or None if not found
        """
        best_block = None
        best_score = 0.0

        primary_normalized = primary_value.strip()

        for block in text_blocks:
            block_text = block.get("Text", "")
            if not block_text:
                continue

            # Use token_sort_ratio for fuzzy matching (same as original FuzzyMatcher)
            score = fuzz.token_sort_ratio(primary_normalized, block_text.strip()) / 100.0

            if score > best_score and score >= self.threshold:
                best_score = score
                best_block = block

        return best_block

    def _match_field(
        self,
        field_value: str,
        text_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> MatchResult | None:
        """Match a single field value to best text block.

        This uses the same logic as the original FuzzyMatcher but on
        a spatially filtered set of blocks.

        Args:
            field_value: Value to match
            text_blocks: List of text blocks (pre-filtered to Y-range)
            page_num: Page number

        Returns:
            MatchResult if match found above threshold, None otherwise
        """
        if not field_value or not field_value.strip():
            return None

        best_match = None
        best_score = 0.0
        best_block = None

        # Normalize field value
        field_normalized = field_value.strip()

        for block in text_blocks:
            block_text = block.get("Text", "")
            if not block_text:
                continue

            # Use token_sort_ratio (same as original FuzzyMatcher)
            score = fuzz.token_sort_ratio(field_normalized, block_text.strip()) / 100.0

            if score > best_score:
                best_score = score
                best_block = block
                best_match = block_text

        # Check if best match exceeds threshold
        if best_block and best_score >= self.threshold:
            # Extract bounding box
            bbox_dict = best_block["Geometry"]["BoundingBox"]
            bbox = BoundingBox(
                left=bbox_dict["Left"],
                top=bbox_dict["Top"],
                width=bbox_dict["Width"],
                height=bbox_dict["Height"],
            )

            location = PDFLocation(
                page=page_num,
                bounding_box=bbox,
                textract_block_id=best_block["Id"],
                matched_text=best_match or "",
            )

            return MatchResult(
                llm_value=field_value,
                matched_value=best_match or "",
                confidence=best_score,
                pdf_location=location,
                verified=best_score >= self.threshold,
            )

        return None
