"""Naive fuzzy matching strategy (global search, no spatial filtering)."""

from __future__ import annotations

import logging
from typing import Any

from rapidfuzz import fuzz
from src.common.timing import log_timing
from src.validator.exceptions import FuzzyMatchError
from src.validator.matching_strategy.matching_strategy import MatchingStrategy
from src.validator.models import BoundingBox
from src.validator.models import MatchResult
from src.validator.models import PDFLocation


class NaiveFuzzyMatcher(MatchingStrategy):
    """Naive fuzzy matching strategy using global search without spatial filtering.

    This is the original/legacy implementation that searches all text blocks globally
    using fuzzy string matching (token_sort_ratio). Unlike spatial strategies, it does
    not filter blocks by Y-coordinate proximity, which can lead to cross-entry
    contamination in multi-entry documents.

    Use Case: Simple documents with well-separated entries or single-entry pages.

    Example:
        >>> matcher = NaiveFuzzyMatcher(threshold=0.8)
        >>> matches = matcher.match_entry(
        ...     entry={"ad_number": "FAA 2022-02-15", "description": "..."},
        ...     textract_blocks=blocks,
        ...     page_num=1,
        ... )
        >>> print(f"Confidence: {matches['ad_number'].confidence}")

    Attributes:
        threshold: Minimum confidence threshold for matches (0.0-1.0)
        logger: Logger instance
    """

    def __init__(self, threshold: float = 0.8) -> None:
        """Initialize fuzzy matcher.

        Args:
            threshold: Minimum confidence threshold (0.0-1.0). Default 0.8.

        Raises:
            ValueError: If threshold is not in range [0.0, 1.0]
        """
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"Threshold must be between 0.0 and 1.0, got {threshold}")

        self.threshold = threshold
        self.logger = logging.getLogger(__name__)

    def match_field(
        self,
        llm_value: str,
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> MatchResult | None:
        """Match LLM-extracted value to best Textract block.

        Args:
            llm_value: Value extracted by LLM
            textract_blocks: List of Textract blocks from the same page
            page_num: Page number (1-indexed)

        Returns:
            MatchResult if match found above threshold, None otherwise

        Raises:
            FuzzyMatchError: If matching fails unexpectedly

        Example:
            >>> matcher = FuzzyMatcher(threshold=0.8)
            >>> blocks = [
            ...     {"Id": "123", "Text": "FAA 2022-02-15", "Geometry": {...}},
            ...     {"Id": "456", "Text": "Engine Model", "Geometry": {...}},
            ... ]
            >>> match = matcher.match_field("FAA 2022-02-15", blocks, page_num=1)
            >>> assert match.confidence >= 0.8
        """
        if not llm_value or not llm_value.strip():
            self.logger.debug("Empty LLM value, skipping match")
            return None

        if not textract_blocks:
            self.logger.warning("No Textract blocks provided for matching")
            return None

        try:
            best_match = None
            best_score = 0.0
            best_block = None

            # Normalize LLM value for comparison
            llm_normalized = llm_value.strip()

            for block in textract_blocks:
                # Skip blocks without text
                block_text = block.get("Text", "")
                if not block_text:
                    continue

                # Use token_sort_ratio for handling word order variations
                # This is robust to whitespace and word order differences
                score = fuzz.token_sort_ratio(llm_normalized, block_text) / 100.0

                if score > best_score:
                    best_score = score
                    best_block = block
                    best_match = block_text

            # Check if best match meets threshold
            if best_score < self.threshold:
                self.logger.debug(
                    "No match above threshold",
                    extra={
                        "llm_value": llm_value,
                        "best_score": best_score,
                        "threshold": self.threshold,
                    },
                )
                return None

            # Extract bounding box from Textract block
            bounding_box = self._extract_bounding_box(best_block)

            # Create PDF location
            pdf_location = PDFLocation(
                page=page_num,
                bounding_box=bounding_box,
                textract_block_id=best_block["Id"],
                matched_text=best_match or "",
            )

            # Create match result
            match_result = MatchResult(
                llm_value=llm_value,
                matched_value=best_match or "",
                confidence=best_score,
                pdf_location=pdf_location,
                verified=best_score >= self.threshold,
            )

            self.logger.debug(
                "Match found",
                extra={
                    "llm_value": llm_value,
                    "matched_value": best_match,
                    "confidence": best_score,
                },
            )

            return match_result

        except Exception as e:
            self.logger.error(f"Fuzzy matching failed (error: {str(e)})", exc_info=True)
            raise FuzzyMatchError(f"Failed to match field '{llm_value}': {e}") from e

    @log_timing("Fuzzy matching multiple fields")
    def match_multiple_fields(
        self,
        field_values: dict[str, str],
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> dict[str, MatchResult | None]:
        """Match multiple LLM-extracted fields to Textract blocks.

        Args:
            field_values: Dict of field name to LLM-extracted value
            textract_blocks: List of Textract blocks from the same page
            page_num: Page number (1-indexed)

        Returns:
            Dict of field name to MatchResult (or None if no match)

        Example:
            >>> matcher = FuzzyMatcher(threshold=0.8)
            >>> fields = {
            ...     "ad_number": "FAA 2022-02-15",
            ...     "description": "Engine inspection required",
            ... }
            >>> matches = matcher.match_multiple_fields(fields, blocks, page_num=1)
            >>> print(matches["ad_number"].confidence)
        """
        matches = {}

        for field_name, field_value in field_values.items():
            if field_value:  # Only match non-empty values
                match = self.match_field(field_value, textract_blocks, page_num)
                matches[field_name] = match
            else:
                matches[field_name] = None

        return matches

    def match_entry(
        self,
        entry: dict[str, Any],
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> dict[str, MatchResult | None]:
        """Match entry fields to Textract blocks (strategy-compatible interface).

        This method provides a strategy-compatible interface that filters fields
        internally and delegates to match_multiple_fields().

        Args:
            entry: Dictionary of field names to values
            textract_blocks: List of Textract blocks from the same page
            page_num: Page number (1-indexed)

        Returns:
            Dict of field name to MatchResult (or None if no match)

        Example:
            >>> matcher = FuzzyMatcher(threshold=0.8)
            >>> entry = {
            ...     "ad_number": "FAA 2022-02-15",
            ...     "description": "Engine inspection required",
            ...     "pdf_locations": {...},  # Ignored
            ... }
            >>> matches = matcher.match_entry(entry, blocks, page_num=1)
            >>> print(matches["ad_number"].confidence)
        """
        # Filter to matchable fields (strings, ints, floats)
        # Skip None values, dicts, lists, metadata fields, and other non-matchable types
        field_values = {k: str(v) for k, v in entry.items() if self._is_matchable_field(k, v)}

        # Delegate to existing method
        return self.match_multiple_fields(field_values, textract_blocks, page_num)

    def can_handle(self, textract_blocks: list[dict[str, Any]]) -> bool:
        """Check if this strategy can handle the given Textract blocks.

        NaiveFuzzyMatcher can handle any blocks with "Text" field - it's the
        most permissive strategy since it doesn't require specific block types.

        Args:
            textract_blocks: List of Textract blocks

        Returns:
            True if any blocks with "Text" field are present, False otherwise

        Example:
            >>> matcher = NaiveFuzzyMatcher()
            >>> can_process = matcher.can_handle(blocks)
            >>> print(f"Can process: {can_process}")
        """
        return any("Text" in block and block.get("Text") for block in textract_blocks)

    def _extract_bounding_box(self, textract_block: dict[str, Any]) -> BoundingBox:
        """Extract bounding box from Textract block.

        Args:
            textract_block: Textract block with Geometry information

        Returns:
            BoundingBox: Normalized bounding box coordinates

        Raises:
            FuzzyMatchError: If bounding box cannot be extracted
        """
        try:
            geometry = textract_block.get("Geometry", {})
            bbox = geometry.get("BoundingBox", {})

            return BoundingBox(
                left=bbox.get("Left", 0.0),
                top=bbox.get("Top", 0.0),
                width=bbox.get("Width", 0.0),
                height=bbox.get("Height", 0.0),
            )

        except Exception as e:
            raise FuzzyMatchError(f"Failed to extract bounding box: {e}") from e
