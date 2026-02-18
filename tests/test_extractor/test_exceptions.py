"""Tests for src/extractor/exceptions.py custom exceptions."""

from __future__ import annotations

import pytest
from src.common.exceptions import BluetailError
from src.extractor.exceptions import PageProcessingError
from src.extractor.exceptions import ParserError
from src.extractor.exceptions import SectionDetectionError


class TestParserError:
    """Tests for ParserError base class."""

    def test_is_bluetail_error(self) -> None:
        """Test ParserError inherits from BluetailError."""
        error = ParserError("Test parser error")
        assert isinstance(error, BluetailError)
        assert isinstance(error, Exception)

    def test_error_message(self) -> None:
        """Test error message is preserved."""
        error = ParserError("Custom parser error message")
        assert str(error) == "Custom parser error message"

    def test_raise_and_catch(self) -> None:
        """Test raising and catching ParserError."""
        with pytest.raises(ParserError, match="Test error"):
            raise ParserError("Test error")


class TestPageProcessingError:
    """Tests for PageProcessingError."""

    def test_is_parser_error(self) -> None:
        """Test PageProcessingError inherits from ParserError."""
        error = PageProcessingError("Page processing failed")
        assert isinstance(error, ParserError)
        assert isinstance(error, BluetailError)

    def test_error_message(self) -> None:
        """Test error message is preserved."""
        error = PageProcessingError("Failed to process page 5")
        assert str(error) == "Failed to process page 5"

    def test_raise_and_catch_specific(self) -> None:
        """Test catching PageProcessingError specifically."""
        with pytest.raises(PageProcessingError, match="page 3"):
            raise PageProcessingError("Error on page 3")

    def test_catch_as_parser_error(self) -> None:
        """Test catching PageProcessingError as ParserError."""
        with pytest.raises(ParserError):
            raise PageProcessingError("Page error")


class TestSectionDetectionError:
    """Tests for SectionDetectionError."""

    def test_is_parser_error(self) -> None:
        """Test SectionDetectionError inherits from ParserError."""
        error = SectionDetectionError("Section detection failed")
        assert isinstance(error, ParserError)
        assert isinstance(error, BluetailError)

    def test_error_message(self) -> None:
        """Test error message is preserved."""
        error = SectionDetectionError("Could not detect AD section")
        assert str(error) == "Could not detect AD section"

    def test_raise_and_catch_specific(self) -> None:
        """Test catching SectionDetectionError specifically."""
        with pytest.raises(SectionDetectionError, match="section"):
            raise SectionDetectionError("Missing section header")

    def test_catch_as_parser_error(self) -> None:
        """Test catching SectionDetectionError as ParserError."""
        with pytest.raises(ParserError):
            raise SectionDetectionError("Section error")


class TestExceptionHierarchy:
    """Tests for exception class hierarchy."""

    def test_all_inherit_from_bluetail_error(self) -> None:
        """Test all custom exceptions inherit from BluetailError."""
        exceptions = [
            ParserError("test"),
            PageProcessingError("test"),
            SectionDetectionError("test"),
        ]

        for exc in exceptions:
            assert isinstance(exc, BluetailError), (
                f"{type(exc).__name__} should inherit from BluetailError"
            )

    def test_specific_errors_inherit_from_parser_error(self) -> None:
        """Test specific errors inherit from ParserError."""
        specific_errors = [
            PageProcessingError("test"),
            SectionDetectionError("test"),
        ]

        for exc in specific_errors:
            assert isinstance(exc, ParserError), (
                f"{type(exc).__name__} should inherit from ParserError"
            )

    def test_exception_chaining(self) -> None:
        """Test exception chaining works correctly."""
        original = ValueError("Original error")

        try:
            try:
                raise original
            except ValueError as e:
                raise PageProcessingError("Page processing failed") from e
        except PageProcessingError as e:
            assert e.__cause__ is original
            assert "Page processing failed" in str(e)
