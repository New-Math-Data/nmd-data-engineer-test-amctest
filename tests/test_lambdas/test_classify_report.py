"""Tests for classify_report Lambda handler."""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from pypdf import PdfWriter
from src.lambdas.classify_report.handler import _build_config
from src.lambdas.classify_report.handler import handler


def _make_pdf(num_pages: int = 3) -> bytes:
    """Create a minimal valid PDF with the given number of pages."""
    writer = PdfWriter()
    for _ in range(num_pages):
        writer.add_blank_page(width=612, height=792)
    buf = BytesIO()
    writer.write(buf)
    return buf.getvalue()


def _mock_bedrock_response(
    report_family: str = "adsi",
    confidence: float = 0.95,
    reasoning: str = "Header contains AD/SB Status",
) -> dict[str, Any]:
    """Build a mock Bedrock API response."""
    body = json.dumps(
        {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "report_family": report_family,
                            "confidence": confidence,
                            "reasoning": reasoning,
                        }
                    ),
                }
            ]
        }
    )
    mock_response = MagicMock()
    mock_response.read.return_value = body.encode()
    return {"body": mock_response}


def _base_event() -> dict[str, Any]:
    """Return a minimal valid event dict."""
    return {
        "bucket": "test-bucket",
        "key": "client-123/job-456/input/report.pdf",
        "report_id": "client-123/job-456/input/report.pdf",
        "relative_path": "report.pdf",
        "output_s3_prefix": "s3://test-bucket/client-123/job-456/output",
        "cached_results_prefix": "s3://test-bucket/client-123/job-456/cached-results",
        "bluetail_job_id": "job-456",
        "client_id": "client-123",
        "max_concurrency_cap": None,
    }


class TestBuildConfig:
    """Tests for _build_config from environment variables."""

    def test_defaults(self) -> None:
        config = _build_config()
        assert "haiku" in config.model_id.lower()
        assert config.max_pages == 3
        assert config.confidence_threshold == 0.8

    def test_env_overrides(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("CLASSIFIER_MODEL_ID", "custom-model")
        monkeypatch.setenv("CLASSIFIER_MAX_PAGES", "5")
        monkeypatch.setenv("CLASSIFIER_CONFIDENCE_THRESHOLD", "0.9")

        config = _build_config()
        assert config.model_id == "custom-model"
        assert config.max_pages == 5
        assert config.confidence_threshold == 0.9


class TestHandler:
    """Tests for the Lambda handler function."""

    def _run_handler(
        self,
        event: dict[str, Any] | None = None,
        bedrock_response: dict[str, Any] | None = None,
        pdf_bytes: bytes | None = None,
    ) -> dict[str, Any]:
        """Helper to run handler with mocked S3 and Bedrock."""
        if event is None:
            event = _base_event()
        if bedrock_response is None:
            bedrock_response = _mock_bedrock_response()
        if pdf_bytes is None:
            pdf_bytes = _make_pdf()

        mock_s3 = MagicMock()
        s3_body = MagicMock()
        s3_body.read.return_value = pdf_bytes
        mock_s3.get_object.return_value = {"Body": s3_body}

        mock_bedrock = MagicMock()
        mock_bedrock.invoke_model.return_value = bedrock_response

        with (
            patch("src.lambdas.classify_report.handler.boto3") as mock_boto3,
            patch("src.classifier.service.load_examples", return_value=[]),
        ):

            def client_factory(service_name: str, **kwargs: Any) -> MagicMock:  # noqa: ARG001
                if service_name == "s3":
                    return mock_s3
                if service_name == "bedrock-runtime":
                    return mock_bedrock
                raise ValueError(f"Unexpected service: {service_name}")

            mock_boto3.client.side_effect = client_factory
            return handler(event, None)

    def test_successful_adsi_classification(self) -> None:
        result = self._run_handler(
            bedrock_response=_mock_bedrock_response("adsi", 0.95, "AD/SB report"),
        )
        assert result["report_family"] == "adsi"
        assert result["classification_confidence"] == 0.95
        assert "classification_error" not in result

    def test_successful_status_classification(self) -> None:
        result = self._run_handler(
            bedrock_response=_mock_bedrock_response("status", 0.88, "Status report"),
        )
        assert result["report_family"] == "status"
        assert result["classification_confidence"] == 0.88
        assert "classification_error" not in result

    def test_unknown_classification_includes_error(self) -> None:
        result = self._run_handler(
            bedrock_response=_mock_bedrock_response("unknown", 0.3, "Unclear"),
        )
        assert result["report_family"] == "unknown"
        assert result["classification_confidence"] == 0.3
        assert "classification_error" in result

    def test_below_threshold_includes_error(self) -> None:
        result = self._run_handler(
            bedrock_response=_mock_bedrock_response("adsi", 0.5, "Uncertain"),
        )
        assert result["report_family"] == "unknown"
        assert "classification_error" in result
        assert "below confidence threshold" in result["classification_error"]

    def test_passthrough_fields(self) -> None:
        """All input event fields should be present in the output."""
        event = _base_event()
        result = self._run_handler(event=event)

        assert result["bucket"] == event["bucket"]
        assert result["key"] == event["key"]
        assert result["bluetail_job_id"] == event["bluetail_job_id"]
        assert result["client_id"] == event["client_id"]
        assert result["output_s3_prefix"] == event["output_s3_prefix"]

    def test_missing_bucket_raises(self) -> None:
        event = _base_event()
        del event["bucket"]
        with pytest.raises(ValueError, match="Missing 'bucket' or 'key'"):
            self._run_handler(event=event)

    def test_missing_key_raises(self) -> None:
        event = _base_event()
        del event["key"]
        with pytest.raises(ValueError, match="Missing 'bucket' or 'key'"):
            self._run_handler(event=event)

    def test_s3_called_with_correct_params(self) -> None:
        event = _base_event()
        mock_s3 = MagicMock()
        s3_body = MagicMock()
        s3_body.read.return_value = _make_pdf()
        mock_s3.get_object.return_value = {"Body": s3_body}

        mock_bedrock = MagicMock()
        mock_bedrock.invoke_model.return_value = _mock_bedrock_response()

        with (
            patch("src.lambdas.classify_report.handler.boto3") as mock_boto3,
            patch("src.classifier.service.load_examples", return_value=[]),
        ):
            mock_boto3.client.side_effect = lambda svc, **kw: (  # noqa: ARG005
                mock_s3 if svc == "s3" else mock_bedrock
            )
            handler(event, None)

        mock_s3.get_object.assert_called_once_with(
            Bucket="test-bucket",
            Key="client-123/job-456/input/report.pdf",
        )

    def test_writes_classification_json_to_s3(self) -> None:
        """Handler should write classification.json to cached_results_prefix."""
        event = _base_event()
        mock_s3 = MagicMock()
        s3_body = MagicMock()
        s3_body.read.return_value = _make_pdf()
        mock_s3.get_object.return_value = {"Body": s3_body}

        mock_bedrock = MagicMock()
        mock_bedrock.invoke_model.return_value = _mock_bedrock_response(
            "adsi", 0.95, "AD/SB report"
        )

        with (
            patch("src.lambdas.classify_report.handler.boto3") as mock_boto3,
            patch("src.classifier.service.load_examples", return_value=[]),
        ):
            mock_boto3.client.side_effect = lambda svc, **kw: (  # noqa: ARG005
                mock_s3 if svc == "s3" else mock_bedrock
            )
            handler(event, None)

        mock_s3.put_object.assert_called_once()
        call_kwargs = mock_s3.put_object.call_args.kwargs
        assert call_kwargs["Bucket"] == "test-bucket"
        assert call_kwargs["Key"] == "client-123/job-456/cached-results/classification.json"
        assert call_kwargs["ContentType"] == "application/json"

        written_data = json.loads(call_kwargs["Body"])
        assert written_data["report_family"] == "adsi"
        assert written_data["confidence"] == 0.95
        assert written_data["is_classified"] is True

    def test_skips_s3_write_when_no_cached_prefix(self) -> None:
        """When cached_results_prefix is missing, skip the S3 write."""
        event = _base_event()
        del event["cached_results_prefix"]
        result = self._run_handler(event=event)

        # Should still classify successfully
        assert result["report_family"] == "adsi"
