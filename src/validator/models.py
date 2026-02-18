"""Pydantic models for validation operations."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from pydantic import Field

# Canonical definitions live in src/schemas/pdf; re-exported for backward compat
from src.schemas.pdf import BoundingBox  # noqa: F401
from src.schemas.pdf import PDFLocation


class MatchResult(BaseModel):
    """Result of fuzzy matching between LLM field and Textract blocks.

    Attributes:
        llm_value: Value extracted by LLM
        matched_value: Best matching value from Textract
        confidence: Match confidence score (0.0-1.0)
        pdf_location: PDF location metadata
        verified: Whether match confidence meets threshold
    """

    llm_value: str = Field(description="Value extracted by LLM")
    matched_value: str = Field(description="Best matching value from Textract")
    confidence: float = Field(ge=0.0, le=1.0, description="Match confidence score")
    pdf_location: PDFLocation = Field(description="PDF location metadata")
    verified: bool = Field(description="Whether match meets confidence threshold")


class FieldValidationResult(BaseModel):
    """Result of field-level validation.

    Attributes:
        field_name: Name of the field
        value: Field value
        valid: Whether field passes validation
        errors: List of validation error messages
        warnings: List of validation warnings
    """

    field_name: str = Field(description="Name of the field")
    value: Any = Field(description="Field value")
    valid: bool = Field(description="Whether field passes validation")
    errors: list[str] = Field(default_factory=list, description="Validation error messages")
    warnings: list[str] = Field(default_factory=list, description="Validation warnings")


class ValidationResult(BaseModel):
    """Complete validation result for an AD or SB entry.

    Attributes:
        entry_id: Entry identifier (AD number or SB number)
        entry_type: Type of entry ("AD" or "SB")
        field_matches: Dict of field name to MatchResult
        field_validations: Dict of field name to FieldValidationResult
        overall_confidence: Overall confidence score (0.0-1.0)
        verified: Whether entry passes all validation checks
        discrepancies: List of discrepancy descriptions
    """

    entry_id: str = Field(description="Entry identifier (AD/SB number)")
    entry_type: str = Field(description="Entry type (AD or SB)")
    field_matches: dict[str, MatchResult | None] = Field(
        default_factory=dict,
        description="Field name to MatchResult mapping (None if no match found)",
    )
    field_validations: dict[str, FieldValidationResult] = Field(
        default_factory=dict, description="Field name to FieldValidationResult mapping"
    )
    overall_confidence: float = Field(ge=0.0, le=1.0, description="Overall confidence score")
    verified: bool = Field(description="Whether entry passes all validations")
    discrepancies: list[str] = Field(default_factory=list, description="List of discrepancies")
