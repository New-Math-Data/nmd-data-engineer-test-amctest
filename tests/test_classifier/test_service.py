"""Tests for ClassifierService."""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any
from unittest.mock import MagicMock

from pypdf import PdfWriter
from src.classifier.models import ClassifierConfig
from src.classifier.service import ClassifierService
from src.schemas.enums import ReportFamily

# All service tests pass examples=[] to avoid loading real PDF files
# from disk during unit tests. Example loading is tested separately.


def _make_pdf(num_pages: int = 1) -> bytes:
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
    reasoning: str = "Test reasoning",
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


class TestClassifierService:
    """Tests for ClassifierService.classify()."""

    def _make_service(
        self,
        response: dict[str, Any] | None = None,
        config: ClassifierConfig | None = None,
    ) -> ClassifierService:
        client = MagicMock()
        if response is not None:
            client.invoke_model.return_value = response
        return ClassifierService(bedrock_client=client, config=config, examples=[])

    def test_classify_adsi(self) -> None:
        response = _mock_bedrock_response("adsi", 0.95, "Contains AD/SB columns")
        service = self._make_service(response)
        result = service.classify(_make_pdf())

        assert result.report_family == ReportFamily.ADSI
        assert result.confidence == 0.95
        assert result.reasoning == "Contains AD/SB columns"
        assert result.is_classified is True
        assert result.pages_analyzed == 1

    def test_classify_status(self) -> None:
        response = _mock_bedrock_response("status", 0.88, "Inspection tracking format")
        service = self._make_service(response)
        result = service.classify(_make_pdf())

        assert result.report_family == ReportFamily.STATUS
        assert result.confidence == 0.88
        assert result.is_classified is True

    def test_classify_unknown(self) -> None:
        response = _mock_bedrock_response("unknown", 0.3, "Cannot determine")
        service = self._make_service(response)
        result = service.classify(_make_pdf())

        assert result.report_family is None
        assert result.raw_classification == "unknown"
        assert result.is_classified is False

    def test_below_threshold_returns_none(self) -> None:
        response = _mock_bedrock_response("adsi", 0.5, "Uncertain")
        service = self._make_service(response)
        result = service.classify(_make_pdf())

        assert result.report_family is None
        assert result.raw_classification == "adsi"
        assert result.confidence == 0.5
        assert result.is_classified is False

    def test_custom_threshold(self) -> None:
        config = ClassifierConfig(confidence_threshold=0.5)
        response = _mock_bedrock_response("status", 0.6, "Likely status")
        service = self._make_service(response, config)
        result = service.classify(_make_pdf())

        assert result.report_family == ReportFamily.STATUS
        assert result.is_classified is True

    def test_exactly_at_threshold(self) -> None:
        config = ClassifierConfig(confidence_threshold=0.8)
        response = _mock_bedrock_response("adsi", 0.8, "At threshold")
        service = self._make_service(response, config)
        result = service.classify(_make_pdf())

        assert result.report_family == ReportFamily.ADSI
        assert result.is_classified is True


class TestPageExtraction:
    """Tests for PDF page extraction behavior."""

    def _make_service(self, config: ClassifierConfig | None = None) -> ClassifierService:
        response = _mock_bedrock_response()
        client = MagicMock()
        client.invoke_model.return_value = response
        return ClassifierService(bedrock_client=client, config=config, examples=[])

    def test_respects_max_pages(self) -> None:
        config = ClassifierConfig(max_pages=2)
        service = self._make_service(config)
        result = service.classify(_make_pdf(num_pages=10))

        assert result.pages_analyzed == 2

    def test_fewer_pages_than_max(self) -> None:
        config = ClassifierConfig(max_pages=5)
        service = self._make_service(config)
        result = service.classify(_make_pdf(num_pages=2))

        assert result.pages_analyzed == 2

    def test_single_page_pdf(self) -> None:
        service = self._make_service()
        result = service.classify(_make_pdf(num_pages=1))

        assert result.pages_analyzed == 1

    def test_empty_pdf(self) -> None:
        service = self._make_service()
        # An empty/invalid PDF will fail to parse
        result = service.classify(b"not a pdf")

        assert result.report_family is None
        assert result.pages_analyzed == 0
        assert result.confidence == 0.0


class TestRequestBuilding:
    """Tests for the Bedrock request structure."""

    def test_request_contains_pdf_document_blocks(self) -> None:
        client = MagicMock()
        client.invoke_model.return_value = _mock_bedrock_response()
        service = ClassifierService(bedrock_client=client, examples=[])

        service.classify(_make_pdf(num_pages=2))

        call_args = client.invoke_model.call_args
        body = json.loads(call_args.kwargs["body"])

        # Should have system prompt, messages with content blocks
        assert "system" in body
        assert body["anthropic_version"] == "bedrock-2023-05-31"
        assert len(body["messages"]) == 1
        assert body["messages"][0]["role"] == "user"

        content = body["messages"][0]["content"]
        # 2 pages = 2 page labels + 2 PDF blocks + 1 user prompt = 5 blocks
        doc_blocks = [b for b in content if b.get("type") == "document"]
        assert len(doc_blocks) == 2

    def test_single_page_no_labels(self) -> None:
        client = MagicMock()
        client.invoke_model.return_value = _mock_bedrock_response()
        service = ClassifierService(bedrock_client=client, examples=[])

        service.classify(_make_pdf(num_pages=1))

        call_args = client.invoke_model.call_args
        body = json.loads(call_args.kwargs["body"])
        content = body["messages"][0]["content"]

        # Single page: no page labels, just PDF + user prompt = 2 blocks
        text_blocks = [b for b in content if b.get("type") == "text"]
        assert len(text_blocks) == 1  # Only user prompt, no page label

    def test_uses_configured_model_id(self) -> None:
        config = ClassifierConfig(model_id="custom-model-id")
        client = MagicMock()
        client.invoke_model.return_value = _mock_bedrock_response()
        service = ClassifierService(bedrock_client=client, config=config, examples=[])

        service.classify(_make_pdf())

        call_args = client.invoke_model.call_args
        assert call_args.kwargs["modelId"] == "custom-model-id"

    def test_temperature_is_zero(self) -> None:
        client = MagicMock()
        client.invoke_model.return_value = _mock_bedrock_response()
        service = ClassifierService(bedrock_client=client, examples=[])

        service.classify(_make_pdf())

        body = json.loads(client.invoke_model.call_args.kwargs["body"])
        assert body["temperature"] == 0.0

    def test_few_shot_examples_create_multi_turn(self) -> None:
        """When examples are provided, request has user/assistant turns."""
        from src.classifier.examples import ClassifierExample

        example = ClassifierExample(
            filename="test.pdf",
            report_family="adsi",
            reasoning="Test example",
            pdf_bytes=_make_pdf(1),
        )
        client = MagicMock()
        client.invoke_model.return_value = _mock_bedrock_response()
        service = ClassifierService(bedrock_client=client, examples=[example])

        service.classify(_make_pdf(num_pages=1))

        body = json.loads(client.invoke_model.call_args.kwargs["body"])
        messages = body["messages"]

        # 1 example = user + assistant + actual user = 3 messages
        assert len(messages) == 3
        assert messages[0]["role"] == "user"
        assert messages[1]["role"] == "assistant"
        assert messages[2]["role"] == "user"

        # Assistant message contains expected output JSON
        assistant_content = json.loads(messages[1]["content"])
        assert assistant_content["report_family"] == "adsi"
        assert assistant_content["confidence"] == 1.0


class TestResponseParsing:
    """Tests for handling malformed LLM responses."""

    def _make_service_with_raw_response(self, raw_body: str) -> ClassifierService:
        client = MagicMock()
        mock_response = MagicMock()
        mock_response.read.return_value = raw_body.encode()
        client.invoke_model.return_value = {"body": mock_response}
        return ClassifierService(bedrock_client=client, examples=[])

    def test_malformed_json_returns_unknown(self) -> None:
        service = self._make_service_with_raw_response('{"content": [{"text": "not json"}]}')
        result = service.classify(_make_pdf())

        assert result.report_family is None
        assert result.confidence == 0.0

    def test_missing_content_key_returns_unknown(self) -> None:
        service = self._make_service_with_raw_response('{"wrong_key": []}')
        result = service.classify(_make_pdf())

        assert result.report_family is None
        assert result.confidence == 0.0

    def test_empty_content_array_returns_unknown(self) -> None:
        service = self._make_service_with_raw_response('{"content": []}')
        result = service.classify(_make_pdf())

        assert result.report_family is None
        assert result.confidence == 0.0

    def test_invalid_family_value_returns_unknown(self) -> None:
        response = _mock_bedrock_response("nonsense", 0.9, "Bad value")
        client = MagicMock()
        client.invoke_model.return_value = response
        service = ClassifierService(bedrock_client=client, examples=[])
        result = service.classify(_make_pdf())

        assert result.report_family is None
        assert result.raw_classification == "nonsense"

    def test_missing_confidence_defaults_to_zero(self) -> None:
        body = json.dumps(
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({"report_family": "adsi"}),
                    }
                ]
            }
        )
        service = self._make_service_with_raw_response(body)
        result = service.classify(_make_pdf())

        # Confidence defaults to 0.0, which is below 0.8 threshold
        assert result.report_family is None
        assert result.confidence == 0.0

    def test_confidence_string_value_returns_unknown(self) -> None:
        """LLM returns confidence as a string like 'high' instead of a number."""
        body = json.dumps(
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({"report_family": "adsi", "confidence": "high"}),
                    }
                ]
            }
        )
        service = self._make_service_with_raw_response(body)
        result = service.classify(_make_pdf())

        assert result.report_family is None
        assert result.confidence == 0.0

    def test_confidence_null_returns_unknown(self) -> None:
        """LLM returns confidence as null."""
        body = json.dumps(
            {
                "content": [
                    {
                        "type": "text",
                        "text": json.dumps({"report_family": "adsi", "confidence": None}),
                    }
                ]
            }
        )
        service = self._make_service_with_raw_response(body)
        result = service.classify(_make_pdf())

        assert result.report_family is None
        assert result.confidence == 0.0

    def test_case_insensitive_family(self) -> None:
        response = _mock_bedrock_response("ADSI", 0.95, "Uppercase")
        # The service lowercases the value
        client = MagicMock()
        client.invoke_model.return_value = response
        service = ClassifierService(bedrock_client=client, examples=[])
        result = service.classify(_make_pdf())

        assert result.report_family == ReportFamily.ADSI

    def test_markdown_wrapped_json(self) -> None:
        """LLMs sometimes wrap JSON in markdown code blocks."""
        inner = json.dumps({"report_family": "status", "confidence": 0.9, "reasoning": "Wrapped"})
        wrapped = f"```json\n{inner}\n```"
        body = json.dumps({"content": [{"type": "text", "text": wrapped}]})
        client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.read.return_value = body.encode()
        client.invoke_model.return_value = {"body": mock_resp}
        service = ClassifierService(bedrock_client=client, examples=[])
        result = service.classify(_make_pdf())

        assert result.report_family == ReportFamily.STATUS
        assert result.confidence == 0.9

    def test_trailing_text_after_json(self) -> None:
        """LLMs sometimes add commentary after the JSON object."""
        inner = json.dumps({"report_family": "adsi", "confidence": 0.95, "reasoning": "Clear"})
        with_trailing = f"{inner}\n\nHope this helps!"
        body = json.dumps({"content": [{"type": "text", "text": with_trailing}]})
        client = MagicMock()
        mock_resp = MagicMock()
        mock_resp.read.return_value = body.encode()
        client.invoke_model.return_value = {"body": mock_resp}
        service = ClassifierService(bedrock_client=client, examples=[])
        result = service.classify(_make_pdf())

        assert result.report_family == ReportFamily.ADSI
        assert result.confidence == 0.95
