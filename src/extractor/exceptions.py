"""Exceptions for parser operations."""

from __future__ import annotations

from src.common.exceptions import BluetailError


class ParserError(BluetailError):
    """Base exception for parser-related errors."""

    pass


class PageProcessingError(ParserError):
    """Exception raised when page processing fails."""

    pass


class SectionDetectionError(ParserError):
    """Exception raised when section detection fails."""

    pass
