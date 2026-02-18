"""Claude-specific request builder for AWS Bedrock.

This module handles the construction of request bodies for Claude models
(anthropic.claude-*) using the Anthropic API format.
"""

from __future__ import annotations

import json
from typing import Any

from src.bedrock.request_builders.base import BaseRequestBuilder
from src.schemas.examples import FewShotExample


class ClaudeRequestBuilder(BaseRequestBuilder):
    """Request builder for Claude models (anthropic.claude-*).

    Claude uses the anthropic_version API format with specific content block
    structures for documents, images, and text.

    Example:
        >>> builder = ClaudeRequestBuilder()
        >>> request = builder.build_single_page_request(
        ...     pdf_base64=encoded_pdf,
        ...     prompt="Extract ADs from this page",
        ...     system_prompt="You are an expert...",
        ... )
    """

    # Claude API version
    ANTHROPIC_VERSION = "bedrock-2023-05-31"

    @property
    def model_family(self) -> str:
        """Return model family identifier."""
        return "claude"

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
        if examples:
            return self._build_request_with_examples(
                pdf_base64=pdf_base64,
                prompt=prompt,
                system_prompt=system_prompt,
                examples=examples,
                enable_caching=enable_caching,
            )
        return self._build_request_without_examples(
            pdf_base64=pdf_base64,
            prompt=prompt,
            system_prompt=system_prompt,
            enable_caching=enable_caching,
        )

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
        # Build system block with optional cache_control
        if enable_caching:
            system_blocks = [
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        else:
            system_blocks = [{"type": "text", "text": system_prompt}]

        # Build message content
        content: list[dict[str, Any]] = []

        # Add few-shot examples if provided
        if examples:
            content.extend(self._build_examples_content(examples, enable_caching))

        # Add each page PDF with a label
        for pdf_bytes, page_num in pages_data:
            pdf_base64 = self.encode_pdf(pdf_bytes)

            # Add page label
            content.append(
                {
                    "type": "text",
                    "text": f"--- Page {page_num} ---",
                }
            )

            # Add page PDF
            content.append(
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": pdf_base64,
                    },
                }
            )

        # Add final extraction prompt
        content.append({"type": "text", "text": prompt})

        return {
            "anthropic_version": self.ANTHROPIC_VERSION,
            "max_tokens": self.multi_page_max_tokens,
            "temperature": self.temperature,
            "system": system_blocks,
            "messages": [{"role": "user", "content": content}],
        }

    def _build_request_without_examples(
        self,
        pdf_base64: str,
        prompt: str,
        system_prompt: str,
        enable_caching: bool = False,
    ) -> dict[str, Any]:
        """Build request body without few-shot examples.

        Args:
            pdf_base64: Base64-encoded PDF content
            prompt: User prompt for extraction
            system_prompt: System prompt for the model
            enable_caching: Whether to enable prompt caching

        Returns:
            Request body dict
        """
        # Build system block with optional cache_control
        if enable_caching:
            system_blocks = [
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        else:
            system_blocks = system_prompt

        return {
            "anthropic_version": self.ANTHROPIC_VERSION,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "system": system_blocks,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "document",
                            "source": {
                                "type": "base64",
                                "media_type": "application/pdf",
                                "data": pdf_base64,
                            },
                        },
                        {"type": "text", "text": prompt},
                    ],
                }
            ],
        }

    def _build_request_with_examples(
        self,
        pdf_base64: str,
        prompt: str,
        system_prompt: str,
        examples: list[FewShotExample],
        enable_caching: bool = False,
    ) -> dict[str, Any]:
        """Build request body with few-shot examples.

        Cache structure (when enable_caching=True):
        - System prompt: marked for caching
        - Examples (images + expected outputs): last example marked for caching
        - Current page PDF + extraction prompt: NOT cached (varies per request)

        Args:
            pdf_base64: Base64-encoded PDF content
            prompt: User prompt for extraction
            system_prompt: System prompt for the model
            examples: Few-shot examples
            enable_caching: Whether to enable prompt caching

        Returns:
            Request body dict
        """
        # Build system block with optional cache_control
        if enable_caching:
            system_blocks = [
                {
                    "type": "text",
                    "text": system_prompt,
                    "cache_control": {"type": "ephemeral"},
                }
            ]
        else:
            system_blocks = [{"type": "text", "text": system_prompt}]

        # Build message content
        content: list[dict[str, Any]] = []

        # Add few-shot examples
        content.extend(self._build_examples_content(examples, enable_caching))

        # Add current page to extract (NOT cached - varies per request)
        content.extend(
            [
                {
                    "type": "document",
                    "source": {
                        "type": "base64",
                        "media_type": "application/pdf",
                        "data": pdf_base64,
                    },
                },
                {"type": "text", "text": prompt},
            ]
        )

        return {
            "anthropic_version": self.ANTHROPIC_VERSION,
            "max_tokens": self.max_tokens,
            "temperature": self.temperature,
            "system": system_blocks,
            "messages": [{"role": "user", "content": content}],
        }

    def _build_examples_content(
        self,
        examples: list[FewShotExample],
        enable_caching: bool = False,
    ) -> list[dict[str, Any]]:
        """Build content blocks for few-shot examples.

        Args:
            examples: List of few-shot examples
            enable_caching: Whether to add cache_control to last example

        Returns:
            List of content blocks for examples
        """
        content: list[dict[str, Any]] = []

        for i, example in enumerate(examples):
            # Add annotated example image
            content.append(
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": example.image_media_type,
                        "data": example.image_base64,
                    },
                }
            )

            # Add expected output for this example
            expected_json = json.dumps(example.expected_output, indent=2)
            example_text_block: dict[str, Any] = {
                "type": "text",
                "text": (
                    f"Expected extraction result for the above annotated image:\n```json\n{expected_json}\n```"
                ),
            }

            # Mark the LAST example with cache_control (caches everything before it)
            if enable_caching and i == len(examples) - 1:
                example_text_block["cache_control"] = {"type": "ephemeral"}

            content.append(example_text_block)

        return content
