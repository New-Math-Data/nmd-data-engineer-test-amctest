"""Claude-specific response parser for AWS Bedrock.

This module handles parsing of responses from Claude models (anthropic.claude-*)
which use the Anthropic API response format.
"""

from __future__ import annotations

from typing import Any

from src.bedrock.response_parsers.base import BaseResponseParser
from src.schemas.records import TokenUsage


class ClaudeResponseParser(BaseResponseParser):
    """Response parser for Claude models (anthropic.claude-*).

    Claude responses use the following structure:
    - content[]: Array of content blocks with "type" field
    - Text content has type="text" and "text" field
    - Token usage uses snake_case: input_tokens, output_tokens
    - Cache tokens: cache_creation_input_tokens, cache_read_input_tokens

    Example:
        >>> parser = ClaudeResponseParser()
        >>> text = parser.extract_text_content(raw_response)
        >>> usage = parser.extract_token_usage(raw_response)
    """

    @property
    def model_family(self) -> str:
        """Return model family identifier."""
        return "claude"

    def extract_text_content(self, raw_response: dict[str, Any]) -> str | None:
        """Extract text content from Claude response format.

        Claude response structure:
        {
            "content": [
                {"type": "text", "text": "...extracted content..."},
                ...
            ],
            "usage": {...}
        }

        Args:
            raw_response: Raw response from Bedrock invoke_model

        Returns:
            Extracted text content or None if not found
        """
        content = raw_response.get("content", [])

        for item in content:
            if item.get("type") == "text":
                return item.get("text", "")

        return None

    def extract_token_usage(self, raw_response: dict[str, Any]) -> TokenUsage:
        """Extract token usage from Claude response format.

        Claude uses snake_case for token fields:
        {
            "usage": {
                "input_tokens": 1000,
                "output_tokens": 500,
                "cache_creation_input_tokens": 0,
                "cache_read_input_tokens": 0
            }
        }

        Args:
            raw_response: Raw response from Bedrock invoke_model

        Returns:
            TokenUsage with input, output, and cache token counts
        """
        usage = raw_response.get("usage", {})

        return TokenUsage(
            input_tokens=usage.get("input_tokens", 0),
            output_tokens=usage.get("output_tokens", 0),
            cache_creation_input_tokens=usage.get("cache_creation_input_tokens", 0),
            cache_read_input_tokens=usage.get("cache_read_input_tokens", 0),
        )
