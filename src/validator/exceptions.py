"""Exceptions for validation operations."""

from __future__ import annotations

from src.common.exceptions import BluetailError


class ValidationError(BluetailError):
    """Base exception for validation-related errors."""

    pass


class FuzzyMatchError(ValidationError):
    """Exception raised when fuzzy matching fails."""

    pass


class FieldValidationError(ValidationError):
    """Exception raised when field validation fails."""

    pass


class EnumerationError(FieldValidationError):
    """Exception raised when enumeration value is invalid."""

    pass


class DateFormatError(FieldValidationError):
    """Exception raised when date format is invalid."""

    pass
