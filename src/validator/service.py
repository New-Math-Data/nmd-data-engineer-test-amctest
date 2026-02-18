"""Validation service for orchestrating field matching and validation."""

from __future__ import annotations

import logging
from typing import Any

from src.common.settings import get_settings
from src.common.timing import log_timing
from src.validator.field_validator import FieldValidator
from src.validator.matching_strategy.matching_strategy import MatchingStrategy
from src.validator.matching_strategy.naive_fuzzy_matcher import NaiveFuzzyMatcher
from src.validator.matching_strategy.spatial_line_matcher import SpatialLineMatcher
from src.validator.matching_strategy.spatial_matcher import SpatialMatcher
from src.validator.matching_strategy.table_matcher import TableMatcher
from src.validator.models import ValidationResult
from src.validator.strategy_selector import StrategySelector


class ValidationService:
    """Service for validating and enriching extracted AD/SB data.

    Orchestrates field matching (LLM → Textract) and field validation to produce
    enriched, validated results with PDF location metadata.

    The matching strategy is configurable via environment variables (see MATCHING_STRATEGY)
    or can be injected directly via the field_matcher parameter.

    Example:
        >>> from src.validator import ValidationService
        >>> service = ValidationService()  # Uses MATCHING_STRATEGY env var
        >>> result = service.validate_ad_entry(
        ...     ad_data={"ad_number": "FAA 2022-02-15", ...},
        ...     textract_blocks=blocks,
        ...     page_num=1
        ... )
        >>> print(f"Overall confidence: {result.overall_confidence}")

    Attributes:
        field_matcher: MatchingStrategy instance for matching fields
        field_validator: FieldValidator instance for validation
        logger: Logger instance
    """

    def __init__(
        self,
        field_matcher: MatchingStrategy | None = None,
        field_validator: FieldValidator | None = None,
    ) -> None:
        """Initialize validation service.

        Args:
            field_matcher: Optional MatchingStrategy instance. If None, creates based on
                          MATCHING_STRATEGY environment variable (default: 'spatial').
            field_validator: Optional FieldValidator instance. If None, creates new instance.
        """
        self.logger = logging.getLogger(__name__)
        self.field_matcher = field_matcher or self._create_default_matcher()
        self.field_validator = field_validator or FieldValidator()

    def _create_default_matcher(self) -> MatchingStrategy:
        """Create default matcher based on configuration.

        Reads the MATCHING_STRATEGY environment variable to determine which
        matching strategy to instantiate. Also applies strategy-specific
        configuration (e.g., Y-range parameters for spatial matchers).

        Returns:
            MatchingStrategy: Configured matcher instance

        Raises:
            ValueError: If unknown strategy type specified in configuration

        Example:
            >>> # With MATCHING_STRATEGY=spatial (default)
            >>> service = ValidationService()
            >>> isinstance(service.field_matcher, SpatialMatcher)
            True

            >>> # With MATCHING_STRATEGY=selector
            >>> service = ValidationService()
            >>> isinstance(service.field_matcher, StrategySelector)
            True
        """
        settings = get_settings()
        threshold = settings.fuzzy_match_threshold
        strategy_type = settings.matching_strategy.lower()

        if strategy_type == "spatial":
            self.logger.info(
                "Creating SpatialMatcher",
                extra={
                    "threshold": threshold,
                    "y_range_above": settings.spatial_matcher_y_range_above,
                    "y_range_below": settings.spatial_matcher_y_range_below,
                },
            )
            return SpatialMatcher(
                threshold=threshold,
                y_range_above=settings.spatial_matcher_y_range_above,
                y_range_below=settings.spatial_matcher_y_range_below,
            )

        elif strategy_type == "selector":
            self.logger.info(f"Creating StrategySelector (threshold: {threshold})")
            return StrategySelector(threshold=threshold)

        elif strategy_type == "naive":
            self.logger.info(f"Creating NaiveFuzzyMatcher (threshold: {threshold})")
            return NaiveFuzzyMatcher(threshold=threshold)

        elif strategy_type == "table":
            self.logger.info(f"Creating TableMatcher (threshold: {threshold})")
            return TableMatcher(threshold=threshold)

        elif strategy_type == "line":
            self.logger.info(
                f"Creating SpatialLineMatcher (threshold: {threshold}, "
                f"y_range: {settings.spatial_line_matcher_y_range})"
            )
            return SpatialLineMatcher(
                threshold=threshold,
                y_range=settings.spatial_line_matcher_y_range,
            )

        else:
            raise ValueError(
                f"Unknown matching strategy: '{strategy_type}'. Valid options: spatial, selector, naive, table, line"
            )

    @log_timing("AD entry validation")
    def validate_ad_entry(
        self,
        ad_data: dict[str, Any],
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> ValidationResult:
        """Validate and enrich an AD entry.

        Args:
            ad_data: Dict containing AD field values
            textract_blocks: List of Textract blocks from the same page
            page_num: Page number (1-indexed)

        Returns:
            ValidationResult: Complete validation result with matches and validations

        Example:
            >>> service = ValidationService()
            >>> ad_data = {
            ...     "ad_number": "FAA 2022-02-15",
            ...     "description": "Engine inspection required",
            ...     "regulatory_authority": "FAA",
            ... }
            >>> result = service.validate_ad_entry(ad_data, textract_blocks, page_num=1)
            >>> print(result.verified)
        """
        entry_id = ad_data.get("ad_number", "Unknown")

        self.logger.debug(
            "Validating AD entry",
            extra={"entry_id": entry_id, "page_num": page_num},
        )

        # Step 1: Match fields to Textract blocks using spatial filtering
        field_matches = self.field_matcher.match_entry(ad_data, textract_blocks, page_num)

        # Step 2: Validate fields
        validation_results = self.field_validator.validate_ad_fields(ad_data)
        field_validations = {result.field_name: result for result in validation_results}

        # Step 3: Calculate overall confidence
        match_confidences = [m.confidence for m in field_matches.values() if m is not None]
        avg_match_confidence = (
            sum(match_confidences) / len(match_confidences) if match_confidences else 0.0
        )

        llm_confidence = ad_data.get("llm_confidence", 1.0)
        overall_confidence = (avg_match_confidence + llm_confidence) / 2.0

        # Step 4: Check if verified (all validations pass and confidence above threshold)
        all_validations_pass = all(v.valid for v in validation_results)
        verified = all_validations_pass and overall_confidence >= self.field_matcher.threshold

        # Step 5: Collect discrepancies
        discrepancies = []
        for result in validation_results:
            if not result.valid:
                discrepancies.extend(result.errors)

        for field_name, match_result in field_matches.items():
            if match_result and not match_result.verified:
                discrepancies.append(
                    f"Low confidence match for {field_name}: "
                    f"{match_result.confidence:.2f} < {self.field_matcher.threshold}"
                )

        result = ValidationResult(
            entry_id=entry_id,
            entry_type="AD",
            field_matches=field_matches,
            field_validations=field_validations,
            overall_confidence=overall_confidence,
            verified=verified,
            discrepancies=discrepancies,
        )

        self.logger.debug(
            "AD validation completed",
            extra={
                "entry_id": entry_id,
                "overall_confidence": overall_confidence,
                "verified": verified,
                "discrepancy_count": len(discrepancies),
            },
        )

        return result

    @log_timing("SB entry validation")
    def validate_sb_entry(
        self,
        sb_data: dict[str, Any],
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> ValidationResult:
        """Validate and enrich an SB entry.

        Args:
            sb_data: Dict containing SB field values
            textract_blocks: List of Textract blocks from the same page
            page_num: Page number (1-indexed)

        Returns:
            ValidationResult: Complete validation result with matches and validations

        Example:
            >>> service = ValidationService()
            >>> sb_data = {
            ...     "sb_number": "ASL560XL-72-19",
            ...     "description": "Engine maintenance procedure",
            ...     "sb_type": "Mandatory",
            ... }
            >>> result = service.validate_sb_entry(sb_data, textract_blocks, page_num=1)
            >>> print(result.verified)
        """
        entry_id = sb_data.get("sb_number", "Unknown")

        self.logger.debug(
            "Validating SB entry",
            extra={"entry_id": entry_id, "page_num": page_num},
        )

        # Step 1: Match fields to Textract blocks using spatial filtering
        field_matches = self.field_matcher.match_entry(sb_data, textract_blocks, page_num)

        # Step 2: Validate fields
        validation_results = self.field_validator.validate_sb_fields(sb_data)
        field_validations = {result.field_name: result for result in validation_results}

        # Step 3: Calculate overall confidence
        match_confidences = [m.confidence for m in field_matches.values() if m is not None]
        avg_match_confidence = (
            sum(match_confidences) / len(match_confidences) if match_confidences else 0.0
        )

        llm_confidence = sb_data.get("llm_confidence", 1.0)
        overall_confidence = (avg_match_confidence + llm_confidence) / 2.0

        # Step 4: Check if verified
        all_validations_pass = all(v.valid for v in validation_results)
        verified = all_validations_pass and overall_confidence >= self.field_matcher.threshold

        # Step 5: Collect discrepancies
        discrepancies = []
        for result in validation_results:
            if not result.valid:
                discrepancies.extend(result.errors)

        for field_name, match_result in field_matches.items():
            if match_result and not match_result.verified:
                discrepancies.append(
                    f"Low confidence match for {field_name}: "
                    f"{match_result.confidence:.2f} < {self.field_matcher.threshold}"
                )

        result = ValidationResult(
            entry_id=entry_id,
            entry_type="SB",
            field_matches=field_matches,
            field_validations=field_validations,
            overall_confidence=overall_confidence,
            verified=verified,
            discrepancies=discrepancies,
        )

        self.logger.debug(
            "SB validation completed",
            extra={
                "entry_id": entry_id,
                "overall_confidence": overall_confidence,
                "verified": verified,
                "discrepancy_count": len(discrepancies),
            },
        )

        return result
