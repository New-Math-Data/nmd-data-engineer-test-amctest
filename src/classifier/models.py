"""Pydantic models for the report classifier."""

from __future__ import annotations

from pydantic import BaseModel
from pydantic import Field
from src.schemas.enums import ReportFamily


class ClassifierConfig(BaseModel):
    """Configuration for the report classifier."""

    model_id: str = Field(
        default="us.anthropic.claude-haiku-4-5-20251001-v1:0",
        description="Bedrock model ID for classification",
    )
    max_pages: int = Field(
        default=3,
        ge=1,
        le=10,
        description="Number of PDF pages to send for classification",
    )
    confidence_threshold: float = Field(
        default=0.8,
        ge=0.0,
        le=1.0,
        description="Minimum confidence to accept a classification",
    )
    max_tokens: int = Field(
        default=256,
        description="Max tokens for Bedrock response",
    )
    temperature: float = Field(
        default=0.0,
        ge=0.0,
        le=1.0,
        description="Temperature for Bedrock inference",
    )


class ClassificationResult(BaseModel):
    """Result of report classification."""

    report_family: ReportFamily | None = Field(
        default=None,
        description="Classified report family, or None if unknown/below threshold",
    )
    raw_classification: str = Field(
        description="Raw classification string returned by the LLM",
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="LLM confidence in the classification",
    )
    reasoning: str = Field(
        default="",
        description="LLM explanation for the classification",
    )
    model_id: str = Field(
        default="",
        description="Bedrock model ID used for classification",
    )
    pages_analyzed: int = Field(
        default=0,
        ge=0,
        description="Number of PDF pages sent to the classifier",
    )

    @property
    def is_classified(self) -> bool:
        """Whether a report family was determined."""
        return self.report_family is not None
