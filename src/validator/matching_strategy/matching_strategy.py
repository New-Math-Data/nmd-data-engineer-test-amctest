"""Abstract base class for field matching strategies."""

from __future__ import annotations

from abc import ABC
from abc import abstractmethod
from typing import Any
from typing import ClassVar

from src.validator.models import MatchResult


class MatchingStrategy(ABC):
    """Abstract base class for matching LLM-extracted fields to Textract blocks.

    Different strategies can be used depending on document structure:
    - LineBasedMatcher: Simple fuzzy matching across all LINE blocks
    - TableBasedMatcher: Row-aware matching using TABLE/CELL structure
    - LayoutBasedMatcher: Layout-aware matching (future)

    Example:
        >>> strategy = TableBasedMatcher()
        >>> matches = strategy.match_entry(
        ...     entry={"ad_number": "2018-09-04", "description": "..."},
        ...     textract_blocks=blocks,
        ...     page_num=1,
        ... )
        >>> print(matches["ad_number"].confidence)
    """

    # Metadata fields that should not be matched against Textract
    METADATA_FIELDS: ClassVar[set[str]] = {
        "pdf_locations",
        "extraction_metadata",
        "section",
        "pdf_location_count",
    }

    @abstractmethod
    def match_entry(
        self,
        entry: dict[str, Any],
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> dict[str, MatchResult | None]:
        """Match all fields in an entry to Textract blocks.

        Args:
            entry: Dictionary of field name -> field value from LLM extraction
            textract_blocks: List of Textract blocks for the page
            page_num: Page number (1-indexed)

        Returns:
            Dictionary mapping field names to MatchResult objects (or None if no match)

        Example:
            >>> entry = {
            ...     "ad_number": "2018-09-04",
            ...     "description": "ENGINE INSPECTION",
            ...     "regulatory_authority": "FAA",
            ... }
            >>> matches = strategy.match_entry(entry, blocks, page_num=1)
            >>> assert "ad_number" in matches
            >>> assert matches["ad_number"].confidence > 0.8
        """
        pass

    @abstractmethod
    def can_handle(self, textract_blocks: list[dict[str, Any]]) -> bool:
        """Check if this strategy can handle the given Textract blocks.

        Args:
            textract_blocks: List of Textract blocks for the page

        Returns:
            True if this strategy is suitable for these blocks

        Example:
            >>> has_tables = TableBasedMatcher().can_handle(blocks)
            >>> print(f"Can use table matching: {has_tables}")
        """
        pass

    def _is_matchable_field(self, field_name: str, field_value: Any) -> bool:
        """Check if a field should be matched against Textract blocks.

        Filters out:
        - None or empty values
        - Non-primitive types (dicts, lists, objects)
        - Metadata fields (pdf_locations, extraction_metadata, etc.)

        Args:
            field_name: Name of the field
            field_value: Value of the field

        Returns:
            True if field should be matched, False otherwise

        Example:
            >>> strategy._is_matchable_field("ad_number", "2018-09-04")
            True
            >>> strategy._is_matchable_field("pdf_locations", {...})
            False
            >>> strategy._is_matchable_field("extraction_metadata", {...})
            False
        """
        return (
            field_value  # Not None/empty
            and isinstance(field_value, (str, int, float))  # Matchable type
            and field_name not in self.METADATA_FIELDS  # Not metadata
        )
