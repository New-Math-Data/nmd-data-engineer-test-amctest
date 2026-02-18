"""Spatial line-based matching strategy using Y-coordinate filtering."""

from __future__ import annotations

import logging
from typing import Any

from rapidfuzz import fuzz
from src.validator.matching_strategy.matching_strategy import MatchingStrategy
from src.validator.models import BoundingBox
from src.validator.models import MatchResult
from src.validator.models import PDFLocation


class SpatialLineMatcher(MatchingStrategy):
    """Matching strategy that uses spatial filtering around primary field anchor.

    This strategy addresses the cross-row contamination problem by:
    1. Finding the LINE block containing the primary field (ad_number/sb_number)
    2. Using that block's Y-coordinate as an anchor point
    3. Filtering all LINE blocks to only those within a Y-range of the anchor
    4. Performing fuzzy matching only within the filtered set

    This prevents matching fields from other AD/SI entries while being simpler
    than full table parsing. Works well for tabular documents where entries
    span multiple rows (e.g., rows 3-4 for a single AD entry).

    Example:
        >>> matcher = SpatialLineMatcher(threshold=0.8, y_range=0.05)
        >>> entry = {"ad_number": "2018-09-04", "description": "..."}
        >>> matches = matcher.match_entry(entry, blocks, page_num=1)
    """

    def __init__(self, threshold: float = 0.8, y_range: float = 0.05):
        """Initialize spatial line matcher.

        Args:
            threshold: Minimum confidence threshold for matches (0.0-1.0)
            y_range: Y-coordinate range above/below anchor (0.0-1.0, as fraction of page height)
                    Default 0.05 = ±5% of page height, covers ~2-3 table rows
        """
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"Threshold must be between 0.0 and 1.0, got {threshold}")

        if not 0.0 <= y_range <= 1.0:
            raise ValueError(f"Y-range must be between 0.0 and 1.0, got {y_range}")

        self.threshold = threshold
        self.y_range = y_range
        self.logger = logging.getLogger(__name__)

    def can_handle(self, textract_blocks: list[dict[str, Any]]) -> bool:
        """Check if textract blocks contain LINE blocks.

        Args:
            textract_blocks: List of Textract blocks

        Returns:
            True if LINE blocks are present
        """
        return any(block.get("BlockType") == "LINE" for block in textract_blocks)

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
        # Filter to LINE blocks only
        line_blocks = [b for b in textract_blocks if b.get("BlockType") == "LINE"]

        if not line_blocks:
            self.logger.warning(f"No LINE blocks found on page {page_num}")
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
        anchor_block = self._find_anchor(primary_value, line_blocks)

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

        # Get Y-coordinate range around anchor
        anchor_y = anchor_block["Geometry"]["BoundingBox"]["Top"]
        y_min = anchor_y - self.y_range
        y_max = anchor_y + self.y_range

        # Filter LINE blocks to Y-range
        filtered_blocks = [
            b for b in line_blocks if y_min <= b["Geometry"]["BoundingBox"]["Top"] <= y_max
        ]

        self.logger.info(
            f"Found anchor at Y={anchor_y:.4f}, filtered to {len(filtered_blocks)} LINE blocks "
            f"(Y range: [{y_min:.4f}, {y_max:.4f}]) for {primary_field}='{primary_value}'"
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
        self, primary_value: str, line_blocks: list[dict[str, Any]]
    ) -> dict[str, Any] | None:
        """Find the LINE block containing the primary field value.

        Args:
            primary_value: Value to search for (e.g., "2018-09-04")
            line_blocks: List of LINE blocks

        Returns:
            Best matching LINE block, or None if not found
        """
        best_block = None
        best_score = 0.0

        primary_normalized = primary_value.strip()

        for block in line_blocks:
            block_text = block.get("Text", "")
            if not block_text:
                continue

            # Use fuzzy matching
            score = fuzz.token_sort_ratio(primary_normalized, block_text.strip()) / 100.0

            if score > best_score and score >= self.threshold:
                best_score = score
                best_block = block

        return best_block

    def _match_field(
        self,
        field_value: str,
        line_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> MatchResult | None:
        """Match a single field value to best LINE block.

        Args:
            field_value: Value to match
            line_blocks: List of LINE blocks (pre-filtered to Y-range)
            page_num: Page number

        Returns:
            MatchResult if match found above threshold, None otherwise
        """
        if not field_value or not field_value.strip():
            return None

        best_score = 0.0
        best_block = None

        # Normalize field value
        field_normalized = field_value.strip()

        for block in line_blocks:
            block_text = block.get("Text", "")
            if not block_text:
                continue

            # Use token_sort_ratio for handling word order variations
            score = fuzz.token_sort_ratio(field_normalized, block_text.strip()) / 100.0

            if score > best_score:
                best_score = score
                best_block = block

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
                matched_text=best_block["Text"],
            )

            return MatchResult(
                llm_value=field_value,
                matched_value=best_block["Text"],
                confidence=best_score,
                pdf_location=location,
                verified=best_score >= self.threshold,
            )

        return None
