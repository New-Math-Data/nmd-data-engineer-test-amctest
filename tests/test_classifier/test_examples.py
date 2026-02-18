"""Tests for classifier example loading."""

from __future__ import annotations

import pytest
from src.classifier.examples import ClassifierExample
from src.classifier.examples import load_examples


@pytest.fixture(scope="module")
def examples() -> list[ClassifierExample]:
    """Load examples once for all tests in this module."""
    return load_examples()


class TestLoadExamples:
    """Tests for loading few-shot examples from disk."""

    def test_loads_all_examples(self, examples: list[ClassifierExample]) -> None:
        # Manifest has 4 entries
        assert len(examples) == 4

    def test_example_families(self, examples: list[ClassifierExample]) -> None:
        families = {e.report_family for e in examples}
        assert families == {"adsi", "status"}

    def test_adsi_count(self, examples: list[ClassifierExample]) -> None:
        adsi = [e for e in examples if e.report_family == "adsi"]
        assert len(adsi) == 2

    def test_status_count(self, examples: list[ClassifierExample]) -> None:
        status = [e for e in examples if e.report_family == "status"]
        assert len(status) == 2

    def test_max_examples(self) -> None:
        # This test calls load_examples directly with a different arg
        limited = load_examples(max_examples=2)
        assert len(limited) == 2

    def test_pdf_bytes_are_valid(self, examples: list[ClassifierExample]) -> None:
        for ex in examples:
            assert len(ex.pdf_bytes) > 0
            assert ex.pdf_bytes[:5] == b"%PDF-"

    def test_expected_output_shape(self, examples: list[ClassifierExample]) -> None:
        for ex in examples:
            output = ex.expected_output
            assert "report_family" in output
            assert "confidence" in output
            assert "reasoning" in output
            assert output["confidence"] == 1.0

    def test_reasoning_is_non_empty(self, examples: list[ClassifierExample]) -> None:
        for ex in examples:
            assert len(ex.reasoning) > 0


class TestClassifierExample:
    """Tests for the ClassifierExample data class."""

    def test_expected_output_structure(self) -> None:
        example = ClassifierExample(
            filename="test.pdf",
            report_family="adsi",
            reasoning="Test reasoning",
            pdf_bytes=b"%PDF-test",
        )
        output = example.expected_output
        assert output == {
            "report_family": "adsi",
            "confidence": 1.0,
            "reasoning": "Test reasoning",
        }
