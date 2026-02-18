"""Exceptions for Bedrock operations."""

from __future__ import annotations

from src.common.exceptions import BluetailError


class BedrockError(BluetailError):
    """Base exception for Bedrock-related errors."""

    pass


class BedrockInvocationError(BedrockError):
    """Exception raised when Bedrock model invocation fails."""

    pass


class BedrockResponseError(BedrockError):
    """Exception raised when Bedrock response cannot be parsed."""

    pass


class BedrockValidationError(BedrockError):
    """Exception raised when Bedrock input validation fails."""

    pass
