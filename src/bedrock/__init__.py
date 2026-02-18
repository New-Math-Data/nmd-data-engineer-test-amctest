"""Bedrock module for multi-model PDF extraction.

This module provides integration with AWS Bedrock for extracting structured
data from aviation reports using Claude and Nova models.
"""

from __future__ import annotations

from src.bedrock.exceptions import BedrockError
from src.bedrock.exceptions import BedrockInvocationError
from src.bedrock.exceptions import BedrockResponseError
from src.bedrock.exceptions import BedrockValidationError
from src.bedrock.models import ExtractionConfig
from src.bedrock.models import ExtractionRequest
from src.bedrock.models import PageInput
from src.bedrock.models import RawExtractionResult
from src.bedrock.service import BedrockService

__all__ = [
    "BedrockService",
    "ExtractionConfig",
    "ExtractionRequest",
    "PageInput",
    "RawExtractionResult",
    "BedrockError",
    "BedrockInvocationError",
    "BedrockResponseError",
    "BedrockValidationError",
]
