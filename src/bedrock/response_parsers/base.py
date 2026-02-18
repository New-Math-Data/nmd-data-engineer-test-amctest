"""Base classes and protocols for response parsers.

This module defines the interface contract for model-specific response parsers
and provides shared JSON parsing utilities used by all implementations.
"""

from __future__ import annotations

import json
import logging
from abc import ABC
from abc import abstractmethod
from typing import Any

from src.bedrock.exceptions import BedrockResponseError
from src.bedrock.models import RawExtractionResult
from src.common.json_utils import parse_json_safely as _parse_json_safely
from src.common.json_utils import strip_markdown_json as _strip_markdown_json
from src.schemas.records import TokenUsage


class ResponseParserProtocol(ABC):
    """Protocol defining the interface for model-specific response parsers.

    Each model family (Claude, Nova) implements this protocol with its own
    response format parsing while maintaining a consistent interface.
    """

    @property
    @abstractmethod
    def model_family(self) -> str:
        """Return model family identifier ('claude' or 'nova')."""
        ...

    @abstractmethod
    def extract_text_content(self, raw_response: dict[str, Any]) -> str | None:
        """Extract text content from model-specific response format.

        Args:
            raw_response: Raw response from Bedrock invoke_model

        Returns:
            Extracted text content or None if not found
        """
        ...

    @abstractmethod
    def extract_token_usage(self, raw_response: dict[str, Any]) -> TokenUsage:
        """Extract token usage from model-specific response format.

        Args:
            raw_response: Raw response from Bedrock invoke_model

        Returns:
            TokenUsage with input, output, and cache token counts
        """
        ...

    @abstractmethod
    def parse_single_page_response(
        self,
        raw_response: dict[str, Any],
        page_num: int,
    ) -> RawExtractionResult:
        """Parse single-page Bedrock response into RawExtractionResult.

        Args:
            raw_response: Raw response from Bedrock invoke_model
            page_num: Page number being processed

        Returns:
            RawExtractionResult with parsed JSON data and token usage

        Raises:
            BedrockResponseError: If response cannot be parsed
        """
        ...

    @abstractmethod
    def parse_multi_page_response(
        self,
        raw_response: dict[str, Any],
        expected_page_nums: list[int],
    ) -> dict[int, RawExtractionResult]:
        """Parse multi-page Bedrock response into per-page RawExtractionResults.

        Args:
            raw_response: Raw response from Bedrock invoke_model
            expected_page_nums: List of page numbers that were requested

        Returns:
            Dict mapping page_num to RawExtractionResult

        Raises:
            BedrockResponseError: If response cannot be parsed
        """
        ...


class BaseResponseParser(ResponseParserProtocol):
    """Base class providing shared functionality for response parsers.

    Extends ResponseParserProtocol so concrete parsers are proper subtypes.
    Subclasses must implement the abstract methods while inheriting common
    JSON parsing utilities from this class.
    """

    def __init__(self) -> None:
        """Initialize base response parser."""
        self.logger = logging.getLogger(__name__)

    def strip_markdown_json(self, text: str) -> str:
        """Remove markdown code block wrappers from JSON text."""
        return _strip_markdown_json(text)

    def parse_json_safely(self, json_text: str) -> dict[str, Any]:
        """Parse JSON, handling extra content after the object."""
        return _parse_json_safely(json_text)

    def parse_single_page_response(
        self,
        raw_response: dict[str, Any],
        page_num: int,
    ) -> RawExtractionResult:
        """Parse single-page Bedrock response into RawExtractionResult.

        Returns the parsed JSON dict as-is without constructing domain models.
        The caller is responsible for interpreting the data based on report_family.

        Args:
            raw_response: Raw response from Bedrock invoke_model
            page_num: Page number being processed

        Returns:
            RawExtractionResult with parsed JSON data and token usage

        Raises:
            BedrockResponseError: If response cannot be parsed
        """
        try:
            # Extract text content using model-specific parsing
            text_content = self.extract_text_content(raw_response)

            if not text_content:
                raise BedrockResponseError("No text content in Bedrock response")

            # Strip markdown wrappers and parse JSON
            json_text = self.strip_markdown_json(text_content)

            # Log raw response for debugging
            self.logger.debug(
                "Raw JSON text before parsing",
                extra={"json_length": len(json_text), "preview": json_text[:200]},
            )

            parsed_data = self.parse_json_safely(json_text)

            # Extract token usage from response
            token_usage = self.extract_token_usage(raw_response)

            return RawExtractionResult(
                page_num=parsed_data.get("page_num", page_num),
                parsed_data=parsed_data,
                raw_response=raw_response,
                token_usage=token_usage,
            )

        except json.JSONDecodeError as e:
            self.logger.error("Failed to parse JSON from Bedrock response", exc_info=True)
            raise BedrockResponseError(f"Invalid JSON in Bedrock response: {e}") from e

        except Exception as e:
            self.logger.error("Failed to parse Bedrock response", exc_info=True)
            raise BedrockResponseError(f"Failed to parse Bedrock response: {e}") from e

    def parse_multi_page_response(
        self,
        raw_response: dict[str, Any],
        expected_page_nums: list[int],
    ) -> dict[int, RawExtractionResult]:
        """Parse multi-page Bedrock response into per-page RawExtractionResults.

        Expected response format:
        {
            "pages": [
                {"page_num": 1, "ads": [...], "sbs": [...], "incomplete_entries": []},
                {"page_num": 2, "ads": [...], "sbs": [...], "incomplete_entries": []},
                ...
            ]
        }

        Args:
            raw_response: Raw response from Bedrock invoke_model
            expected_page_nums: List of page numbers that were requested

        Returns:
            Dict mapping page_num to RawExtractionResult

        Raises:
            BedrockResponseError: If response cannot be parsed
        """
        try:
            # Extract text content
            text_content = self.extract_text_content(raw_response)

            if not text_content:
                raise BedrockResponseError("No text content in Bedrock response")

            # Strip markdown wrappers and parse JSON
            json_text = self.strip_markdown_json(text_content)
            parsed_data = self.parse_json_safely(json_text)

            # Extract token usage (shared across all pages)
            token_usage = self.extract_token_usage(raw_response)

            # Parse pages array
            pages_array = parsed_data.get("pages", [])
            if not pages_array:
                raise BedrockResponseError("Response missing 'pages' array or empty pages")

            # Build results dict
            results: dict[int, RawExtractionResult] = {}

            for page_data in pages_array:
                page_num = page_data.get("page_num")
                if page_num is None:
                    raise BedrockResponseError("Page entry missing page_num")

                result = RawExtractionResult(
                    page_num=page_num,
                    parsed_data=page_data,
                    raw_response={},  # Don't duplicate full response per page
                    token_usage=token_usage,  # Share token usage across pages
                )
                results[page_num] = result

            # Warn if we didn't get results for all expected pages
            missing_pages = set(expected_page_nums) - set(results.keys())
            if missing_pages:
                raise BedrockResponseError(f"Missing pages in response: {sorted(missing_pages)}")

            return results

        except json.JSONDecodeError as e:
            self.logger.error(
                "Failed to parse JSON from multi-page Bedrock response",
                exc_info=True,
            )
            raise BedrockResponseError(f"Invalid JSON in multi-page Bedrock response: {e}") from e

        except Exception as e:
            self.logger.error(
                "Failed to parse multi-page Bedrock response",
                exc_info=True,
            )
            raise BedrockResponseError(f"Failed to parse multi-page Bedrock response: {e}") from e
