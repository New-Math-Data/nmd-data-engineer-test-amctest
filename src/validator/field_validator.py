"""Field validator for enumerations, dates, and required fields."""

from __future__ import annotations

import logging
import re
from typing import Any

from src.validator.models import FieldValidationResult

# Allowed values (CASE SENSITIVE)
REGULATORY_AUTHORITIES: set[str] = {"FAA", "TCCA", "EASA", "CAA-UK", "ANAC", "CASA"}

COMPLIANCE_STATUSES: set[str] = {
    "Open",
    "Complied With",
    "Recurring",
    "N/A",
    "Superseded",
    "Terminated",
    "Deferred",
}

SB_TYPES: set[str] = {
    "Mandatory",
    "Recommended",
    "Informational",
    "Optional",
    "Alert",
    "Temporary",
}

# Date format patterns
DATE_PATTERNS = [
    r"^\d{1,2}-[A-Z]{3}-\d{4}$",  # DD-MMM-YYYY or D-MMM-YYYY
    r"^[A-Z]{3}/\d{1,2}/\d{4}$",  # MMM/DD/YYYY or MMM/D/YYYY
]


class FieldValidator:
    """Validator for field-level validation rules.

    Validates enumerations, date formats, required fields, and other constraints
    according to the AD/SI field mapping specification.

    Example:
        >>> validator = FieldValidator()
        >>> result = validator.validate_regulatory_authority("FAA")
        >>> assert result.valid
        >>> result = validator.validate_regulatory_authority("faa")
        >>> assert not result.valid  # Case sensitive!

    Attributes:
        logger: Logger instance
    """

    def __init__(self) -> None:
        """Initialize field validator."""
        self.logger = logging.getLogger(__name__)

    def validate_regulatory_authority(self, value: str | None) -> FieldValidationResult:
        """Validate regulatory authority enumeration.

        Args:
            value: Regulatory authority value

        Returns:
            FieldValidationResult: Validation result

        Example:
            >>> validator = FieldValidator()
            >>> result = validator.validate_regulatory_authority("FAA")
            >>> assert result.valid
        """
        errors: list[str] = []
        warnings: list[str] = []

        if value is None:
            warnings.append("Regulatory authority is None (optional for SBs)")
            return FieldValidationResult(
                field_name="regulatory_authority",
                value=value,
                valid=True,
                errors=errors,
                warnings=warnings,
            )

        if value not in REGULATORY_AUTHORITIES:
            errors.append(
                f"Invalid regulatory authority '{value}'. "
                f"Must be one of: {', '.join(sorted(REGULATORY_AUTHORITIES))} (case sensitive)"
            )
            return FieldValidationResult(
                field_name="regulatory_authority",
                value=value,
                valid=False,
                errors=errors,
                warnings=warnings,
            )

        return FieldValidationResult(
            field_name="regulatory_authority",
            value=value,
            valid=True,
            errors=errors,
            warnings=warnings,
        )

    def validate_compliance_status(self, value: str | None) -> FieldValidationResult:
        """Validate compliance status enumeration.

        Args:
            value: Compliance status value

        Returns:
            FieldValidationResult: Validation result

        Example:
            >>> validator = FieldValidator()
            >>> result = validator.validate_compliance_status("Complied With")
            >>> assert result.valid
        """
        errors: list[str] = []
        warnings: list[str] = []

        if value is None:
            warnings.append("Compliance status is None")
            return FieldValidationResult(
                field_name="compliance_status",
                value=value,
                valid=True,
                errors=errors,
                warnings=warnings,
            )

        if value not in COMPLIANCE_STATUSES:
            errors.append(
                f"Invalid compliance status '{value}'. "
                f"Must be one of: {', '.join(sorted(COMPLIANCE_STATUSES))} (case sensitive)"
            )
            return FieldValidationResult(
                field_name="compliance_status",
                value=value,
                valid=False,
                errors=errors,
                warnings=warnings,
            )

        return FieldValidationResult(
            field_name="compliance_status",
            value=value,
            valid=True,
            errors=errors,
            warnings=warnings,
        )

    def validate_sb_type(self, value: str | None) -> FieldValidationResult:
        """Validate SB type enumeration.

        Args:
            value: SB type value

        Returns:
            FieldValidationResult: Validation result

        Example:
            >>> validator = FieldValidator()
            >>> result = validator.validate_sb_type("Mandatory")
            >>> assert result.valid
        """
        errors: list[str] = []
        warnings: list[str] = []

        if value is None:
            warnings.append("SB type is None")
            return FieldValidationResult(
                field_name="sb_type",
                value=value,
                valid=True,
                errors=errors,
                warnings=warnings,
            )

        if value not in SB_TYPES:
            errors.append(
                f"Invalid SB type '{value}'. Must be one of: {', '.join(sorted(SB_TYPES))} (case sensitive)"
            )
            return FieldValidationResult(
                field_name="sb_type",
                value=value,
                valid=False,
                errors=errors,
                warnings=warnings,
            )

        return FieldValidationResult(
            field_name="sb_type",
            value=value,
            valid=True,
            errors=errors,
            warnings=warnings,
        )

    def validate_date_format(
        self, value: str | None, field_name: str = "date"
    ) -> FieldValidationResult:
        """Validate date format.

        Accepts 4 formats:
        - DD-MMM-YYYY (e.g., 23-JAN-2025)
        - MMM/DD/YYYY (e.g., JAN/23/2025)
        - D-MMM-YYYY (e.g., 4-DEC-2020)
        - MMM/D/YYYY (e.g., DEC/4/2020)

        Args:
            value: Date string
            field_name: Name of the date field (for error messages)

        Returns:
            FieldValidationResult: Validation result

        Example:
            >>> validator = FieldValidator()
            >>> result = validator.validate_date_format("23-JAN-2025", "effective_date")
            >>> assert result.valid
        """
        errors: list[str] = []
        warnings: list[str] = []

        if value is None:
            return FieldValidationResult(
                field_name=field_name,
                value=value,
                valid=True,
                errors=errors,
                warnings=warnings,
            )

        # Check against all allowed date patterns
        valid_format = any(re.match(pattern, value) for pattern in DATE_PATTERNS)

        if not valid_format:
            errors.append(
                f"Invalid date format '{value}'. Must be one of: DD-MMM-YYYY, MMM/DD/YYYY, D-MMM-YYYY, MMM/D/YYYY"
            )
            return FieldValidationResult(
                field_name=field_name,
                value=value,
                valid=False,
                errors=errors,
                warnings=warnings,
            )

        return FieldValidationResult(
            field_name=field_name,
            value=value,
            valid=True,
            errors=errors,
            warnings=warnings,
        )

    def validate_required_field(self, value: Any, field_name: str) -> FieldValidationResult:
        """Validate that a required field is not None/empty.

        Args:
            value: Field value
            field_name: Name of the field

        Returns:
            FieldValidationResult: Validation result

        Example:
            >>> validator = FieldValidator()
            >>> result = validator.validate_required_field("FAA 2022-02-15", "ad_number")
            >>> assert result.valid
        """
        errors: list[str] = []
        warnings: list[str] = []

        if value is None or (isinstance(value, str) and not value.strip()):
            errors.append(f"Required field '{field_name}' is missing or empty")
            return FieldValidationResult(
                field_name=field_name,
                value=value,
                valid=False,
                errors=errors,
                warnings=warnings,
            )

        return FieldValidationResult(
            field_name=field_name,
            value=value,
            valid=True,
            errors=errors,
            warnings=warnings,
        )

    def validate_ad_fields(self, ad_data: dict[str, Any]) -> list[FieldValidationResult]:
        """Validate all fields in an AD entry.

        Args:
            ad_data: Dict containing AD field values

        Returns:
            List of FieldValidationResult for each validated field

        Example:
            >>> validator = FieldValidator()
            >>> ad_data = {
            ...     "ad_number": "FAA 2022-02-15",
            ...     "description": "Engine inspection",
            ...     "regulatory_authority": "FAA",
            ...     "compliance_status": "Open",
            ... }
            >>> results = validator.validate_ad_fields(ad_data)
            >>> assert all(r.valid for r in results)
        """
        results = []

        # Required fields
        results.append(self.validate_required_field(ad_data.get("ad_number"), "ad_number"))
        results.append(self.validate_required_field(ad_data.get("description"), "description"))
        results.append(
            self.validate_required_field(
                ad_data.get("regulatory_authority"), "regulatory_authority"
            )
        )

        # Enumerations
        results.append(self.validate_regulatory_authority(ad_data.get("regulatory_authority")))
        results.append(self.validate_compliance_status(ad_data.get("compliance_status")))

        # Date fields
        results.append(self.validate_date_format(ad_data.get("effective_date"), "effective_date"))
        results.append(self.validate_date_format(ad_data.get("compliance_date"), "compliance_date"))
        results.append(self.validate_date_format(ad_data.get("next_due_date"), "next_due_date"))

        return results

    def validate_sb_fields(self, sb_data: dict[str, Any]) -> list[FieldValidationResult]:
        """Validate all fields in an SB entry.

        Args:
            sb_data: Dict containing SB field values

        Returns:
            List of FieldValidationResult for each validated field

        Example:
            >>> validator = FieldValidator()
            >>> sb_data = {
            ...     "sb_number": "ASL560XL-72-19",
            ...     "description": "Engine maintenance",
            ...     "sb_type": "Mandatory",
            ...     "compliance_status": "Open",
            ... }
            >>> results = validator.validate_sb_fields(sb_data)
            >>> assert all(r.valid for r in results)
        """
        results = []

        # Required fields
        results.append(self.validate_required_field(sb_data.get("sb_number"), "sb_number"))
        results.append(self.validate_required_field(sb_data.get("description"), "description"))

        # Enumerations
        results.append(self.validate_sb_type(sb_data.get("sb_type")))
        results.append(self.validate_compliance_status(sb_data.get("compliance_status")))

        # Date fields
        results.append(self.validate_date_format(sb_data.get("compliance_date"), "compliance_date"))
        results.append(self.validate_date_format(sb_data.get("next_due_date"), "next_due_date"))

        return results
