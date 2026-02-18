"""Nova-specific response parser for AWS Bedrock.

This module handles parsing of responses from Nova models (amazon.nova-*)
which use the messages-v1 schema response format.
"""

from __future__ import annotations

from typing import Any

from src.bedrock.response_parsers.base import BaseResponseParser
from src.schemas.records import TokenUsage


class NovaResponseParser(BaseResponseParser):
    """Response parser for Nova models (amazon.nova-*).

    Nova responses use a different structure than Claude:
    - Text content is at output.message.content[].text
    - Token usage uses camelCase: inputTokens, outputTokens
    - Cache tokens: cacheWriteInputTokenCount, cacheReadInputTokenCount

    Example:
        >>> parser = NovaResponseParser()
        >>> text = parser.extract_text_content(raw_response)
        >>> usage = parser.extract_token_usage(raw_response)
    """

    @property
    def model_family(self) -> str:
        """Return model family identifier."""
        return "nova"

    def extract_text_content(self, raw_response: dict[str, Any]) -> str | None:
        """Extract text content from Nova response format.

        Nova response structure:
        {
            "output": {
                "message": {
                    "content": [
                        {"text": "...extracted content..."},
                        ...
                    ]
                }
            },
            "usage": {...}
        }

        Args:
            raw_response: Raw response from Bedrock invoke_model

        Returns:
            Extracted text content or None if not found
        """
        output = raw_response.get("output", {})
        message = output.get("message", {})
        content = message.get("content", [])

        for item in content:
            if "text" in item:
                return item["text"]

        return None

    def extract_token_usage(self, raw_response: dict[str, Any]) -> TokenUsage:
        """Extract token usage from Nova response format.

        Nova uses camelCase for token fields:
        {
            "usage": {
                "inputTokens": 1000,
                "outputTokens": 500,
                "cacheWriteInputTokenCount": 0,
                "cacheReadInputTokenCount": 0
            }
        }

        Args:
            raw_response: Raw response from Bedrock invoke_model

        Returns:
            TokenUsage with input, output, and cache token counts
        """
        usage = raw_response.get("usage", {})

        return TokenUsage(
            input_tokens=usage.get("inputTokens", 0),
            output_tokens=usage.get("outputTokens", 0),
            cache_creation_input_tokens=usage.get("cacheWriteInputTokenCount", 0),
            cache_read_input_tokens=usage.get("cacheReadInputTokenCount", 0),
        )
