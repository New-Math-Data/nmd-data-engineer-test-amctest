"""Tests for classifier models."""

import pytest
from pydantic import ValidationError
from src.classifier.models import ClassificationResult
from src.classifier.models import ClassifierConfig
from src.schemas.enums import ReportFamily


class TestClassifierConfig:
    """Tests for ClassifierConfig defaults and validation."""

    def test_defaults(self) -> None:
        config = ClassifierConfig()
        assert "haiku" in config.model_id.lower()
        assert config.max_pages == 3
        assert config.confidence_threshold == 0.8
        assert config.max_tokens == 256
        assert config.temperature == 0.0

    def test_custom_values(self) -> None:
        config = ClassifierConfig(
            model_id="us.anthropic.claude-3-5-sonnet-20241022-v2:0",
            max_pages=5,
            confidence_threshold=0.9,
            max_tokens=512,
            temperature=0.1,
        )
        assert config.max_pages == 5
        assert config.confidence_threshold == 0.9

    def test_max_pages_validation(self) -> None:
        with pytest.raises(ValidationError):
            ClassifierConfig(max_pages=0)
        with pytest.raises(ValidationError):
            ClassifierConfig(max_pages=11)

    def test_confidence_threshold_validation(self) -> None:
        with pytest.raises(ValidationError):
            ClassifierConfig(confidence_threshold=-0.1)
        with pytest.raises(ValidationError):
            ClassifierConfig(confidence_threshold=1.1)


class TestClassificationResult:
    """Tests for ClassificationResult model."""

    def test_successful_adsi_classification(self) -> None:
        result = ClassificationResult(
            report_family=ReportFamily.ADSI,
            raw_classification="adsi",
            confidence=0.95,
            reasoning="Header says AD/SB Status",
            model_id="us.anthropic.claude-3-5-haiku-20241022-v1:0",
            pages_analyzed=3,
        )
        assert result.report_family == ReportFamily.ADSI
        assert result.is_classified is True
        assert result.confidence == 0.95

    def test_successful_status_classification(self) -> None:
        result = ClassificationResult(
            report_family=ReportFamily.STATUS,
            raw_classification="status",
            confidence=0.88,
            reasoning="Contains inspection and component sections",
            model_id="test-model",
            pages_analyzed=2,
        )
        assert result.report_family == ReportFamily.STATUS
        assert result.is_classified is True

    def test_unknown_classification(self) -> None:
        result = ClassificationResult(
            report_family=None,
            raw_classification="unknown",
            confidence=0.3,
            reasoning="Cannot determine report type",
        )
        assert result.report_family is None
        assert result.is_classified is False

    def test_below_threshold_classification(self) -> None:
        result = ClassificationResult(
            report_family=None,
            raw_classification="adsi",
            confidence=0.5,
            reasoning="Might be ADSI but uncertain",
        )
        assert result.report_family is None
        assert result.is_classified is False

    def test_confidence_validation(self) -> None:
        with pytest.raises(ValidationError):
            ClassificationResult(
                raw_classification="adsi",
                confidence=-0.1,
            )
        with pytest.raises(ValidationError):
            ClassificationResult(
                raw_classification="adsi",
                confidence=1.1,
            )

    def test_defaults(self) -> None:
        result = ClassificationResult(
            raw_classification="adsi",
            confidence=0.9,
        )
        assert result.report_family is None
        assert result.reasoning == ""
        assert result.model_id == ""
        assert result.pages_analyzed == 0
