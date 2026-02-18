"""Report classifier service.

Uses a direct boto3 Bedrock client (not BedrockService) to classify
PDF reports as ADSI or Status based on the first N pages.
"""

from __future__ import annotations

import base64
import json
import logging
from io import BytesIO
from typing import Any

from pypdf import PdfReader
from pypdf import PdfWriter
from src.classifier.examples import ClassifierExample
from src.classifier.examples import load_examples
from src.classifier.models import ClassificationResult
from src.classifier.models import ClassifierConfig
from src.classifier.prompts import FEW_SHOT_USER_PROMPT
from src.classifier.prompts import SYSTEM_PROMPT
from src.classifier.prompts import USER_PROMPT
from src.common.json_utils import parse_json_safely
from src.common.json_utils import strip_markdown_json
from src.schemas.enums import ReportFamily

logger = logging.getLogger(__name__)

# Anthropic API version for Claude models
_ANTHROPIC_VERSION = "bedrock-2023-05-31"

# Valid classification values from the LLM
_VALID_FAMILIES = {"adsi", "status"}


class ClassifierService:
    """Classifies PDF reports by sending the first N pages to Bedrock."""

    def __init__(
        self,
        bedrock_client: Any,
        config: ClassifierConfig | None = None,
        examples: list[ClassifierExample] | None = None,
    ) -> None:
        self._client = bedrock_client
        self._config = config or ClassifierConfig()
        self._examples = examples if examples is not None else load_examples()

    def classify(self, pdf_bytes: bytes) -> ClassificationResult:
        """Classify a PDF report by analyzing its first N pages.

        Args:
            pdf_bytes: Complete PDF file content.

        Returns:
            ClassificationResult with report_family, confidence, and reasoning.
        """
        page_pdfs = self._extract_first_pages(pdf_bytes)
        pages_analyzed = len(page_pdfs)

        if pages_analyzed == 0:
            logger.warning("PDF has zero pages, returning unknown")
            return ClassificationResult(
                report_family=None,
                raw_classification="unknown",
                confidence=0.0,
                reasoning="PDF contains no pages",
                model_id=self._config.model_id,
                pages_analyzed=0,
            )

        request_body = self._build_request(page_pdfs)
        raw_response = self._invoke_bedrock(request_body)
        return self._parse_response(raw_response, pages_analyzed)

    def _extract_first_pages(self, pdf_bytes: bytes) -> list[bytes]:
        """Extract the first N pages as individual PDF byte arrays.

        Args:
            pdf_bytes: Complete PDF file content.

        Returns:
            List of PDF byte arrays, one per page (up to max_pages).
        """
        try:
            reader = PdfReader(BytesIO(pdf_bytes))
        except Exception:
            logger.exception("Failed to read PDF")
            return []

        num_pages = min(len(reader.pages), self._config.max_pages)
        pages: list[bytes] = []

        for i in range(num_pages):
            writer = PdfWriter()
            writer.add_page(reader.pages[i])
            buffer = BytesIO()
            writer.write(buffer)
            pages.append(buffer.getvalue())

        logger.info(
            "Extracted %d pages from PDF (total pages: %d, max: %d)",
            num_pages,
            len(reader.pages),
            self._config.max_pages,
        )
        return pages

    def _build_request(self, page_pdfs: list[bytes]) -> dict[str, Any]:
        """Build the Bedrock API request body.

        If few-shot examples are available, builds a multi-turn conversation:
          user: [example PDF] "Classify this report."
          assistant: {"report_family": "adsi", ...}
          user: [example PDF] "Classify this report."
          assistant: {"report_family": "status", ...}
          ...
          user: [actual PDF pages] <USER_PROMPT>

        Without examples, sends a single user message with the PDF pages.
        """
        messages: list[dict[str, Any]] = []

        # Add few-shot examples as user/assistant turns
        for example in self._examples:
            pdf_b64 = base64.b64encode(example.pdf_bytes).decode("utf-8")
            messages.append(
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "document",
                            "source": {
                                "type": "base64",
                                "media_type": "application/pdf",
                                "data": pdf_b64,
                            },
                        },
                        {"type": "text", "text": FEW_SHOT_USER_PROMPT},
                    ],
                }
            )
            messages.append(
                {
                    "role": "assistant",
                    "content": json.dumps(example.expected_output),
                }
            )

        # Build the actual classification request
        content: list[dict[str, Any]] = []

        for i, page_bytes in enumerate(page_pdfs):
            pdf_b64 = base64.b64encode(page_bytes).decode("utf-8")

            if len(page_pdfs) > 1:
                content.append({"type": "text", "text": f"--- Page {i + 1} ---"})

            content.append(
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": pdf_b64,
                    },
                }
            )

        content.append({"type": "text", "text": USER_PROMPT})
        messages.append({"role": "user", "content": content})

        return {
            "anthropic_version": _ANTHROPIC_VERSION,
            "max_tokens": self._config.max_tokens,
            "temperature": self._config.temperature,
            "system": SYSTEM_PROMPT,
            "messages": messages,
        }

    def _invoke_bedrock(self, request_body: dict[str, Any]) -> dict[str, Any]:
        """Send classification request to Bedrock and return parsed response."""
        response = self._client.invoke_model(
            modelId=self._config.model_id,
            body=json.dumps(request_body),
            contentType="application/json",
            accept="application/json",
        )
        return json.loads(response["body"].read())

    def _parse_response(
        self,
        raw_response: dict[str, Any],
        pages_analyzed: int,
    ) -> ClassificationResult:
        """Parse Bedrock response into a ClassificationResult.

        Handles malformed LLM output gracefully -- any parse failure
        results in an unknown classification with zero confidence.
        """
        try:
            text = raw_response["content"][0]["text"]
            cleaned = strip_markdown_json(text)
            data = parse_json_safely(cleaned)
            raw_family = str(data.get("report_family", "unknown")).lower().strip()
            confidence = float(data.get("confidence", 0.0))
            reasoning = str(data.get("reasoning", ""))
        except (KeyError, IndexError, json.JSONDecodeError, ValueError, TypeError):
            logger.exception("Failed to parse classifier LLM response")
            return ClassificationResult(
                report_family=None,
                raw_classification="unknown",
                confidence=0.0,
                reasoning="Failed to parse LLM response",
                model_id=self._config.model_id,
                pages_analyzed=pages_analyzed,
            )

        # Determine report_family: must be a valid value AND above threshold
        report_family: ReportFamily | None = None
        if raw_family in _VALID_FAMILIES and confidence >= self._config.confidence_threshold:
            report_family = ReportFamily(raw_family)
        elif raw_family in _VALID_FAMILIES:
            logger.warning(
                "Classification '%s' below confidence threshold (%.2f < %.2f)",
                raw_family,
                confidence,
                self._config.confidence_threshold,
            )

        return ClassificationResult(
            report_family=report_family,
            raw_classification=raw_family,
            confidence=confidence,
            reasoning=reasoning,
            model_id=self._config.model_id,
            pages_analyzed=pages_analyzed,
        )
