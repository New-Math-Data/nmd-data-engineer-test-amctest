"""Response parser registry for model-specific Bedrock response parsing.

This package provides model-aware response parsing. Each model family
(Claude, Nova) has different response formats that are normalized to
common output types.

Usage:
    from src.bedrock.response_parsers import get_response_parser

    # Get parser for a specific model
    parser = get_response_parser(model_id)
    result = parser.parse_single_page_response(raw_response, page_num)
"""

from __future__ import annotations

from src.bedrock.response_parsers.base import ResponseParserProtocol
from src.bedrock.utils import get_model_family

# Lazy imports to avoid circular dependencies
_RESPONSE_PARSERS: dict[str, type[ResponseParserProtocol]] = {}


def _ensure_parsers_loaded() -> None:
    """Lazily load parser implementations."""
    if not _RESPONSE_PARSERS:
        from src.bedrock.response_parsers.claude_parser import ClaudeResponseParser
        from src.bedrock.response_parsers.nova_parser import NovaResponseParser

        _RESPONSE_PARSERS["claude"] = ClaudeResponseParser
        _RESPONSE_PARSERS["nova"] = NovaResponseParser


def get_response_parser(model_id: str) -> ResponseParserProtocol:
    """Get the appropriate response parser for a model.

    Args:
        model_id: Bedrock model ID (e.g., "anthropic.claude-sonnet-4-20250514-v1:0")

    Returns:
        Response parser instance for the model family

    Raises:
        ValueError: If model family is unknown

    Example:
        >>> parser = get_response_parser("anthropic.claude-sonnet-4-20250514-v1:0")
        >>> result = parser.parse_single_page_response(raw_response, page_num=1)
    """
    _ensure_parsers_loaded()
    family = get_model_family(model_id)
    if family not in _RESPONSE_PARSERS:
        raise ValueError(f"Unknown model family: {family}")
    return _RESPONSE_PARSERS[family]()


__all__ = [
    "get_response_parser",
    "ResponseParserProtocol",
]
