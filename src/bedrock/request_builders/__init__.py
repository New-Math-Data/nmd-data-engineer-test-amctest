"""Request builder registry for model-specific Bedrock request formatting.

This package provides model-aware request body building. Each model family
(Claude, Nova) has specific request formats while sharing common patterns.

Usage:
    from src.bedrock.request_builders import get_request_builder

    # Get builder for a specific model
    builder = get_request_builder(model_id)
    request_body = builder.build_single_page_request(
        pdf_base64=pdf_base64,
        prompt=prompt,
        system_prompt=system_prompt,
    )
"""

from __future__ import annotations

from src.bedrock.request_builders.base import RequestBuilderProtocol
from src.bedrock.utils import get_model_family

# Lazy imports to avoid circular dependencies
_REQUEST_BUILDERS: dict[str, type[RequestBuilderProtocol]] = {}


def _ensure_builders_loaded() -> None:
    """Lazily load builder implementations."""
    if not _REQUEST_BUILDERS:
        from src.bedrock.request_builders.claude_builder import ClaudeRequestBuilder
        from src.bedrock.request_builders.nova_builder import NovaRequestBuilder

        _REQUEST_BUILDERS["claude"] = ClaudeRequestBuilder
        _REQUEST_BUILDERS["nova"] = NovaRequestBuilder


def get_request_builder(model_id: str) -> RequestBuilderProtocol:
    """Get the appropriate request builder for a model.

    Args:
        model_id: Bedrock model ID (e.g., "anthropic.claude-sonnet-4-20250514-v1:0")

    Returns:
        Request builder instance for the model family

    Raises:
        ValueError: If model family is unknown

    Example:
        >>> builder = get_request_builder("anthropic.claude-sonnet-4-20250514-v1:0")
        >>> request = builder.build_single_page_request(pdf_base64, prompt, system_prompt)
    """
    _ensure_builders_loaded()
    family = get_model_family(model_id)
    if family not in _REQUEST_BUILDERS:
        raise ValueError(f"Unknown model family: {family}")
    return _REQUEST_BUILDERS[family]()


__all__ = [
    "get_request_builder",
    "RequestBuilderProtocol",
]
