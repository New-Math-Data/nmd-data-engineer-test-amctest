"""Field matcher orchestrator that selects optimal matching strategy."""

from __future__ import annotations

import logging
from typing import Any

from src.common.timing import log_timing
from src.validator.exceptions import FuzzyMatchError
from src.validator.matching_strategy.matching_strategy import MatchingStrategy
from src.validator.matching_strategy.spatial_line_matcher import SpatialLineMatcher
from src.validator.matching_strategy.spatial_matcher import SpatialMatcher
from src.validator.matching_strategy.table_matcher import TableMatcher
from src.validator.models import MatchResult

# ruff: noqa: C420, SIM118


class StrategySelector:
    """Orchestrator for matching LLM-extracted fields to Textract blocks.

    Automatically selects the best matching strategy based on the Textract blocks:
    - SpatialMatcher: All text blocks + asymmetric Y-box filtering (preferred)
    - SpatialLineMatcher: LINE blocks only + spatial filtering
    - TableBasedMatcher: TABLE/CELL blocks (good for structure but text fragmentation issues)

    The matcher tries each strategy in priority order until one can handle the blocks.

    Example:
        >>> matcher = FieldMatcher(threshold=0.8)
        >>> entry = {"ad_number": "2018-09-04", "description": "..."}
        >>> matches = matcher.match_entry(entry, blocks, page_num=1)
        >>> print(matches["ad_number"].confidence)

    Attributes:
        threshold: Minimum confidence threshold for matches (0.0-1.0)
        strategies: List of available matching strategies (in priority order)
        logger: Logger instance
    """

    def __init__(
        self,
        threshold: float = 0.8,
        strategies: list[MatchingStrategy] | None = None,
    ) -> None:
        """Initialize field matcher.

        Args:
            threshold: Minimum confidence threshold (0.0-1.0). Default 0.8.
            strategies: Optional list of strategies in priority order.
                       If None, uses [SpatialMatcher, SpatialLineMatcher, TableBasedMatcher]

        Raises:
            ValueError: If threshold is not in range [0.0, 1.0]

        Example:
            >>> # Default strategies (table-based, then line-based)
            >>> matcher = FieldMatcher(threshold=0.85)
            >>>
            >>> # Custom strategies
            >>> custom_strategies = [MyCustomMatcher(), LineBasedMatcher()]
            >>> matcher = FieldMatcher(strategies=custom_strategies)
        """
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"Threshold must be between 0.0 and 1.0, got {threshold}")

        self.threshold = threshold
        self.logger = logging.getLogger(__name__)

        # Initialize strategies (spatial with asymmetric Y-box first, then fallbacks)
        if strategies is None:
            self.strategies = [
                SpatialMatcher(threshold=threshold, y_range_above=0.07, y_range_below=0.08),
                SpatialLineMatcher(threshold=threshold, y_range=0.05),
                TableMatcher(threshold=threshold),
            ]
        else:
            self.strategies = strategies

        self.logger.info(
            f"Initialized FieldMatcher with {len(self.strategies)} strategies: "
            f"{[s.__class__.__name__ for s in self.strategies]}"
        )

    @log_timing("Field matching")
    def match_entry(
        self,
        entry: dict[str, Any],
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> dict[str, MatchResult | None]:
        """Match all fields in an entry to Textract blocks.

        Automatically selects the best strategy based on available Textract blocks.

        Args:
            entry: Dictionary of field names to values (from LLM extraction)
            textract_blocks: List of Textract blocks from the same page
            page_num: Page number (1-indexed)

        Returns:
            Dictionary mapping field names to MatchResult objects (or None if no match)

        Raises:
            FuzzyMatchError: If matching fails unexpectedly

        Example:
            >>> entry = {
            ...     "ad_number": "2018-09-04",
            ...     "description": "ENGINE INSPECTION",
            ...     "regulatory_authority": "FAA",
            ...     "compliance_status": "Complied With",
            ... }
            >>> matches = matcher.match_entry(entry, blocks, page_num=1)
            >>> for field, match in matches.items():
            ...     if match:
            ...         print(f"{field}: {match.confidence:.2f}")
        """
        if not entry:
            self.logger.warning("Empty entry provided for matching")
            return {}

        if not textract_blocks:
            self.logger.warning(f"No Textract blocks provided for page {page_num}")
            return {field: None for field in entry.keys()}

        try:
            # Select strategy based on Textract blocks
            strategy = self._select_strategy(textract_blocks)

            if not strategy:
                self.logger.warning(
                    f"No suitable matching strategy found for page {page_num}, "
                    f"available strategies: {[s.__class__.__name__ for s in self.strategies]}"
                )
                return {field: None for field in entry.keys()}

            self.logger.debug(
                f"Using {strategy.__class__.__name__} for page {page_num} with {len(entry)} fields"
            )

            # Delegate to selected strategy
            matches = strategy.match_entry(entry, textract_blocks, page_num)

            # Log matching statistics
            matched_count = sum(1 for m in matches.values() if m is not None)
            self.logger.info(
                f"Matched {matched_count}/{len(entry)} fields using {strategy.__class__.__name__}"
            )

            return matches

        except Exception as e:
            self.logger.error(
                f"Field matching failed for page {page_num}: {str(e)}",
                exc_info=True,
            )
            raise FuzzyMatchError(f"Failed to match entry on page {page_num}: {e}") from e

    def _select_strategy(self, textract_blocks: list[dict[str, Any]]) -> MatchingStrategy | None:
        """Select the best matching strategy for the given Textract blocks.

        Tries strategies in priority order and returns the first one that can handle the blocks.

        Args:
            textract_blocks: List of Textract blocks

        Returns:
            Selected strategy, or None if no strategy can handle the blocks

        Example:
            >>> strategy = matcher._select_strategy(blocks_with_tables)
            >>> print(strategy.__class__.__name__)
            'TableBasedMatcher'
        """
        for strategy in self.strategies:
            if strategy.can_handle(textract_blocks):
                self.logger.debug(f"Selected {strategy.__class__.__name__}")
                return strategy

        return None

    def get_active_strategy(self, textract_blocks: list[dict[str, Any]]) -> str | None:
        """Get the name of the strategy that would be used for these blocks.

        Useful for debugging and logging.

        Args:
            textract_blocks: List of Textract blocks

        Returns:
            Strategy class name, or None if no strategy can handle the blocks

        Example:
            >>> strategy_name = matcher.get_active_strategy(blocks)
            >>> print(f"Will use: {strategy_name}")
            'Will use: TableBasedMatcher'
        """
        strategy = self._select_strategy(textract_blocks)
        return strategy.__class__.__name__ if strategy else None
