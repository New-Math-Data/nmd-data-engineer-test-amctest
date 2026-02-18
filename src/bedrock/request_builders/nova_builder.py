"""Nova-specific request builder for AWS Bedrock.

This module handles the construction of request bodies for Nova models
(amazon.nova-*) using the messages-v1 schema format.
"""

from __future__ import annotations

import json
from typing import Any

from src.bedrock.request_builders.base import BaseRequestBuilder
from src.schemas.examples import FewShotExample


class NovaRequestBuilder(BaseRequestBuilder):
    """Request builder for Nova models (amazon.nova-*).

    Nova uses the messages-v1 schema format with different content block
    structures compared to Claude. Key differences:
    - Uses "schemaVersion": "messages-v1"
    - Documents use "document" block with "format" and "source.bytes"
    - Images use "image" block with "format" and "source.bytes"
    - Caching uses "cachePoint" markers instead of "cache_control"
    - InferenceConfig uses camelCase: maxTokens, temperature

    Example:
        >>> builder = NovaRequestBuilder()
        >>> request = builder.build_single_page_request(
        ...     pdf_base64=encoded_pdf,
        ...     prompt="Extract ADs from this page",
        ...     system_prompt="You are an expert...",
        ... )
    """

    # Nova schema version
    SCHEMA_VERSION = "messages-v1"

    @property
    def model_family(self) -> str:
        """Return model family identifier."""
        return "nova"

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
        # Build system block with optional cachePoint
        if examples and enable_caching:
            system_blocks = [
                {"text": system_prompt, "cachePoint": {"type": "default"}},
            ]
        else:
            system_blocks = [{"text": system_prompt}]

        # Build message content
        content: list[dict[str, Any]] = []

        # Add few-shot examples if provided
        if examples:
            content.extend(self._build_examples_content(examples, enable_caching))

        # Add each page PDF with a label
        for pdf_bytes, page_num in pages_data:
            pdf_base64 = self.encode_pdf(pdf_bytes)

            # Add page label
            content.append({"text": f"--- Page {page_num} ---"})

            # Add page PDF
            content.append(
                {
                    "document": {
                        "format": "pdf",
                        "name": f"page_{page_num}",
                        "source": {"bytes": pdf_base64},
                    }
                }
            )

        # Add final extraction prompt
        content.append({"text": prompt})

        return {
            "schemaVersion": self.SCHEMA_VERSION,
            "system": system_blocks,
            "messages": [{"role": "user", "content": content}],
            "inferenceConfig": {
                "maxTokens": self.multi_page_max_tokens,
                "temperature": self.temperature,
            },
        }

    def _build_request_without_examples(
        self,
        pdf_base64: str,
        prompt: str,
        system_prompt: str,
    ) -> dict[str, Any]:
        """Build request body without few-shot examples.

        Args:
            pdf_base64: Base64-encoded PDF content
            prompt: User prompt for extraction
            system_prompt: System prompt for the model

        Returns:
            Request body dict
        """
        return {
            "schemaVersion": self.SCHEMA_VERSION,
            "system": [{"text": system_prompt}],
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "document": {
                                "format": "pdf",
                                "name": "extraction_page",
                                "source": {"bytes": pdf_base64},
                            }
                        },
                        {"text": prompt},
                    ],
                }
            ],
            "inferenceConfig": {
                "maxTokens": self.max_tokens,
                "temperature": self.temperature,
            },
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
        - System prompt: marked with cachePoint
        - Examples (images + expected outputs): last example marked with cachePoint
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
        # Build system block with optional cachePoint
        if enable_caching:
            system_blocks = [
                {"text": system_prompt, "cachePoint": {"type": "default"}},
            ]
        else:
            system_blocks = [{"text": system_prompt}]

        # Build message content
        content: list[dict[str, Any]] = []

        # Add few-shot examples
        content.extend(self._build_examples_content(examples, enable_caching))

        # Add current page PDF (NOT cached - varies per request)
        content.append(
            {
                "document": {
                    "format": "pdf",
                    "name": "extraction_page",
                    "source": {"bytes": pdf_base64},
                }
            }
        )

        # Add extraction prompt
        content.append({"text": prompt})

        return {
            "schemaVersion": self.SCHEMA_VERSION,
            "system": system_blocks,
            "messages": [{"role": "user", "content": content}],
            "inferenceConfig": {
                "maxTokens": self.max_tokens,
                "temperature": self.temperature,
            },
        }

    def _build_examples_content(
        self,
        examples: list[FewShotExample],
        enable_caching: bool = False,
    ) -> list[dict[str, Any]]:
        """Build content blocks for few-shot examples.

        Args:
            examples: List of few-shot examples
            enable_caching: Whether to add cachePoint to last example

        Returns:
            List of content blocks for examples
        """
        content: list[dict[str, Any]] = []

        for i, example in enumerate(examples):
            # Extract format from media_type (image/png -> png)
            img_format = example.image_media_type.split("/")[-1]

            # Add example image
            content.append(
                {
                    "image": {
                        "format": img_format,
                        "source": {"bytes": example.image_base64},
                    }
                }
            )

            # Add expected output
            expected_json = json.dumps(example.expected_output, indent=2)
            text_block: dict[str, Any] = {
                "text": (
                    f"Expected extraction result for the above image:\n```json\n{expected_json}\n```"
                )
            }

            # Mark last example with cachePoint (caches everything before current page)
            if enable_caching and i == len(examples) - 1:
                text_block["cachePoint"] = {"type": "default"}

            content.append(text_block)

        return content
