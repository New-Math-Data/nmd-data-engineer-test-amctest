"""Pydantic models for Bedrock extraction operations.

After Phase 2, domain-specific record models (ADField, SBField) and the old
ExtractionResult live in src/schemas/. This module retains only the models
needed by BedrockService itself: config, request input, and raw output.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from pydantic import Field
from src.schemas.records import TokenUsage


class ModelConfig(BaseModel):
    """Configuration for Bedrock model invocation.

    Attributes:
        model_id: Bedrock model ID (e.g., "anthropic.claude-sonnet-4-20250514-v1:0")
        max_tokens: Maximum tokens for single-page extraction
        max_tokens_multi_page: Maximum tokens for multi-page batch extraction
        temperature: Sampling temperature (0.0 for deterministic)
    """

    model_id: str = Field(description="Bedrock model ID")
    max_tokens: int = Field(default=16000, ge=1, description="Max tokens for single-page")
    max_tokens_multi_page: int = Field(default=32000, ge=1, description="Max tokens for multi-page")
    temperature: float = Field(default=0.0, ge=0.0, le=1.0, description="Sampling temperature")


class ExtractionConfig(BaseModel):
    """Configuration for extraction operations.

    Attributes:
        model: Model configuration (ID, max_tokens, temperature)
        few_shot: Whether to include few-shot examples in prompts
        prompt_caching: Whether to enable Bedrock prompt caching
        example_names: Optional list of specific example names for few-shot
    """

    model: ModelConfig = Field(description="Model configuration")
    few_shot: bool = Field(default=False, description="Use few-shot examples")
    prompt_caching: bool = Field(default=True, description="Enable prompt caching")
    example_names: list[str] | None = Field(default=None, description="Specific example names")


class ExtractionRequest(BaseModel):
    """Request model for Bedrock extraction.

    Attributes:
        pdf_bytes: PDF content as bytes
        page_num: Page number being processed
        model_id: Optional override for Bedrock model ID
    """

    pdf_bytes: bytes
    page_num: int = Field(ge=1, description="Page number (1-indexed)")
    model_id: str | None = Field(default=None, description="Optional Bedrock model ID override")


class PageInput(BaseModel):
    """Input for a single page extraction.

    Attributes:
        pdf_bytes: PDF content as bytes
        page_num: Page number (1-indexed)
        textract_entries: Optional parsed Textract entries (for hybrid mode)
    """

    pdf_bytes: bytes = Field(description="PDF page content as bytes")
    page_num: int = Field(ge=1, description="Page number (1-indexed)")
    textract_entries: list[Any] | None = Field(
        default=None,
        description="Parsed Textract entries for hybrid mode",
    )


class RawExtractionResult(BaseModel):
    """Raw result from Bedrock extraction -- model-agnostic.

    Contains the parsed JSON dict from the LLM response without any
    domain-specific Pydantic model construction. The caller (PageProcessor)
    is responsible for interpreting parsed_data based on report_family.

    Attributes:
        page_num: Page number processed.
        parsed_data: Raw parsed JSON from the LLM (keys vary by report family).
        raw_response: Full raw Bedrock response for debugging.
        token_usage: Token usage from the LLM invocation.
    """

    page_num: int = Field(ge=1, description="Page number processed")
    parsed_data: dict[str, Any] = Field(description="Raw parsed JSON from LLM")
    raw_response: dict[str, Any] = Field(default_factory=dict, description="Raw Bedrock response")
    token_usage: TokenUsage | None = Field(default=None, description="Token usage from Bedrock")
