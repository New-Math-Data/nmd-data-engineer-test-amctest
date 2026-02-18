"""Validator module for field matching and validation.

Matches LLM-extracted AD/SB data against Textract OCR output to verify accuracy
and provide PDF location coordinates (bounding boxes) for each matched field.

Example:
    >>> from src.validator import ValidationService, SpatialMatcher
    >>> service = ValidationService()
    >>> result = service.validate_ad_entry(ad_data, textract_blocks, page_num=1)
    >>> print(f"Verified: {result.verified}")
"""

from __future__ import annotations

from src.validator.exceptions import DateFormatError
from src.validator.exceptions import EnumerationError
from src.validator.exceptions import FieldValidationError
from src.validator.exceptions import FuzzyMatchError
from src.validator.exceptions import ValidationError
from src.validator.field_validator import FieldValidator
from src.validator.matching_strategy.matching_strategy import MatchingStrategy
from src.validator.matching_strategy.naive_fuzzy_matcher import NaiveFuzzyMatcher
from src.validator.matching_strategy.spatial_line_matcher import SpatialLineMatcher
from src.validator.matching_strategy.spatial_matcher import SpatialMatcher
from src.validator.matching_strategy.table_matcher import TableMatcher
from src.validator.models import BoundingBox
from src.validator.models import FieldValidationResult
from src.validator.models import MatchResult
from src.validator.models import PDFLocation
from src.validator.models import ValidationResult
from src.validator.service import ValidationService
from src.validator.strategy_selector import StrategySelector

__all__ = [
    # Service
    "ValidationService",
    "FieldValidator",
    # Matching Strategies
    "MatchingStrategy",
    "SpatialMatcher",
    "StrategySelector",
    "TableMatcher",
    "SpatialLineMatcher",
    "NaiveFuzzyMatcher",
    # Models
    "BoundingBox",
    "PDFLocation",
    "MatchResult",
    "FieldValidationResult",
    "ValidationResult",
    # Exceptions
    "ValidationError",
    "FuzzyMatchError",
    "FieldValidationError",
    "EnumerationError",
    "DateFormatError",
]
