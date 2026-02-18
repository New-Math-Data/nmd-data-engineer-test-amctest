"""Tests for BaseResponseParser multi-page guardrails."""

from __future__ import annotations

import json

import pytest
from src.bedrock.exceptions import BedrockResponseError
from src.bedrock.models import TokenUsage
from src.bedrock.response_parsers.base import BaseResponseParser


class DummyResponseParser(BaseResponseParser):
    """Minimal parser for testing BaseResponseParser behavior."""

    def __init__(self, text_content: str | None) -> None:
        super().__init__()
        self._text_content = text_content

    @property
    def model_family(self) -> str:
        return "dummy"

    def extract_text_content(self, raw_response: dict[str, object]) -> str | None:  # noqa: ARG002
        return self._text_content

    def extract_token_usage(self, raw_response: dict[str, object]) -> TokenUsage:  # noqa: ARG002
        return TokenUsage(
            input_tokens=1,
            output_tokens=1,
            cache_read_input_tokens=0,
            cache_creation_input_tokens=0,
        )


class TestBaseResponseParserMultiPage:
    """Tests for BaseResponseParser.parse_multi_page_response."""

    def test_missing_pages_array_raises(self) -> None:
        """Missing pages array should raise BedrockResponseError."""
        parser = DummyResponseParser(text_content=json.dumps({"page": []}))
        with pytest.raises(
            BedrockResponseError, match="Response missing 'pages' array or empty pages"
        ):
            parser.parse_multi_page_response({}, expected_page_nums=[1])

    def test_missing_page_num_raises(self) -> None:
        """Missing page_num should raise BedrockResponseError."""
        payload = {"pages": [{"ads": [], "sbs": [], "incomplete_entries": []}]}
        parser = DummyResponseParser(text_content=json.dumps(payload))
        with pytest.raises(BedrockResponseError, match="Page entry missing page_num"):
            parser.parse_multi_page_response({}, expected_page_nums=[1])

    def test_missing_expected_pages_raises(self) -> None:
        """Missing expected pages should raise BedrockResponseError."""
        payload = {"pages": [{"page_num": 1, "ads": [], "sbs": [], "incomplete_entries": []}]}
        parser = DummyResponseParser(text_content=json.dumps(payload))
        with pytest.raises(BedrockResponseError, match="Missing pages in response"):
            parser.parse_multi_page_response({}, expected_page_nums=[1, 2])
