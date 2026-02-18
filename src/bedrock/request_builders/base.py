"""Base classes and protocols for request builders.

This module defines the interface contract for model-specific request builders
and provides shared functionality used by all implementations.
"""

from __future__ import annotations

import base64
from abc import ABC
from abc import abstractmethod
from typing import Any

from src.schemas.examples import FewShotExample


class RequestBuilderProtocol(ABC):
    """Protocol defining the interface for model-specific request builders.

    Each model family (Claude, Nova) implements this protocol with its own
    request format while maintaining a consistent interface.
    """

    @property
    @abstractmethod
    def model_family(self) -> str:
        """Return model family identifier ('claude' or 'nova')."""
        ...

    @abstractmethod
    def build_single_page_request(
        self,
        pdf_base64: str,
        prompt: str,
        system_prompt: str,
        examples: list[FewShotExample] | None = None,
        enable_caching: bool = False,
    ) -> dict[str, Any]:
        """Build request body for single-page extraction.

        Args:
            pdf_base64: Base64-encoded PDF content
            prompt: User prompt for extraction
            system_prompt: System prompt for the model
            examples: Optional few-shot examples for in-context learning
            enable_caching: Whether to enable prompt caching

        Returns:
            Complete request body dict ready for Bedrock invoke_model
        """
        ...

    @abstractmethod
    def build_multi_page_request(
        self,
        pages_data: list[tuple[bytes, int]],
        prompt: str,
        system_prompt: str,
        examples: list[FewShotExample] | None = None,
        enable_caching: bool = False,
    ) -> dict[str, Any]:
        """Build request body for multi-page extraction.

        Args:
            pages_data: List of (pdf_bytes, page_num) tuples
            prompt: User prompt for extraction
            system_prompt: System prompt for the model
            examples: Optional few-shot examples
            enable_caching: Whether to enable prompt caching

        Returns:
            Complete request body dict ready for Bedrock invoke_model
        """
        ...


class BaseRequestBuilder(RequestBuilderProtocol):
    """Base class providing shared functionality for request builders.

    Extends RequestBuilderProtocol so concrete builders are proper subtypes.
    Subclasses must implement the abstract methods while inheriting common
    utilities from this class.
    """

    # Default token limits (can be overridden in subclasses)
    DEFAULT_MAX_TOKENS: int = 16000
    DEFAULT_MULTI_PAGE_MAX_TOKENS: int = 32000
    DEFAULT_TEMPERATURE: float = 0.0

    def __init__(
        self,
        max_tokens: int = DEFAULT_MAX_TOKENS,
        multi_page_max_tokens: int = DEFAULT_MULTI_PAGE_MAX_TOKENS,
        temperature: float = DEFAULT_TEMPERATURE,
    ) -> None:
        """Initialize base request builder.

        Args:
            max_tokens: Max tokens for single-page requests
            multi_page_max_tokens: Max tokens for multi-page requests
            temperature: Temperature setting for model inference
        """
        self.max_tokens = max_tokens
        self.multi_page_max_tokens = multi_page_max_tokens
        self.temperature = temperature

    @staticmethod
    def encode_pdf(pdf_bytes: bytes) -> str:
        """Encode PDF bytes to base64 string.

        Args:
            pdf_bytes: Raw PDF content as bytes

        Returns:
            Base64-encoded string
        """
        return base64.b64encode(pdf_bytes).decode("utf-8")

    def _format_expected_output(self, example: FewShotExample) -> str:
        """Format expected output JSON for a few-shot example.

        Args:
            example: Few-shot example containing expected output

        Returns:
            Formatted string with JSON code block
        """
        import json

        expected_json = json.dumps(example.expected_output, indent=2)
        return f"Expected extraction result for the above annotated image:\n```json\n{expected_json}\n```"
