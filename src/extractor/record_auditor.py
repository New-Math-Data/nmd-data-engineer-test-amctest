"""Extraction record auditor -- flags discrepancies without modifying values.

Runs after batch outputs are merged in AggregateResults. For each record,
populates ``extraction_metadata.discrepancies`` with human-readable strings
describing issues found. Does NOT modify extracted field values.

``prepare_records`` is also housed here and runs before auditing. It is the
single source of truth for the 50-char name truncation business rule
(inspection_name / component_name). The LLM extracts full-length names
and truncation is applied deterministically in this post-extraction step.

Rules are derived from the AD/SI Report Field Mapping and Status Report
Field Mapping specifications provided by the customer.
"""

from __future__ import annotations

import logging
import re
from datetime import date
from datetime import datetime
from typing import Any
from typing import TypedDict

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Accepted value sets (from field mapping specs -- case-sensitive)
# ---------------------------------------------------------------------------

VALID_REGULATORY_AUTHORITIES = frozenset(
    {
        "FAA",
        "TCCA",
        "EASA",
        "CAA-UK",
        "ANAC",
        "CASA",
    }
)

VALID_COMPLIANCE_STATUSES = frozenset(
    {
        "Open",
        "Complied With",
        "Recurring",
        "N/A",
        "Superseded",
        "Terminated",
        "Deferred",
    }
)

VALID_SB_TYPES = frozenset(
    {
        "Mandatory",
        "Recommended",
        "Informational",
        "Optional",
        "Alert",
        "Temporary",
    }
)

VALID_LIFE_LIMITED = frozenset({"Yes", "No"})

# Max length for inspection/component names (Bluetail compliance tool limit)
_NAME_MAX_LENGTH = 50

# Regex for 2-digit ATA chapter
_ATA_CHAPTER_RE = re.compile(r"^\d{2}$")

# Type alias for audit results: list of (rule_key, human-readable message)
AuditIssue = tuple[str, str]


# ---------------------------------------------------------------------------
# Audit summary
# ---------------------------------------------------------------------------


class AuditSummary(TypedDict):
    """Summary of audit results across all records."""

    total_records_flagged: int
    total_discrepancies: int
    discrepancies_by_rule: dict[str, int]


# ---------------------------------------------------------------------------
# Date parsing
# ---------------------------------------------------------------------------


def _parse_date(value: str) -> date | None:
    """Parse a date string in DD-MMM-YYYY or MMM/DD/YYYY format.

    Returns None if the date cannot be parsed. ``%d`` handles both
    single and zero-padded days, so two format strings cover all four
    documented variants.
    """
    clean = value.strip()
    if not clean:
        return None

    for fmt in ("%d-%b-%Y", "%b/%d/%Y"):
        try:
            return datetime.strptime(clean, fmt).date()
        except ValueError:
            continue

    return None


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def _get_confidence(record: dict[str, Any]) -> float:
    """Extract llm_confidence from extraction_metadata."""
    metadata = record.get("extraction_metadata", {})
    if isinstance(metadata, dict):
        try:
            return float(metadata.get("llm_confidence", 0.0))
        except (ValueError, TypeError):
            return 0.0
    return 0.0


def _check_confidence(
    record: dict[str, Any],
    threshold: float,
) -> list[AuditIssue]:
    """Check if llm_confidence is below the threshold."""
    confidence = _get_confidence(record)
    if confidence < threshold:
        return [
            (
                "low_confidence",
                f"llm_confidence ({confidence:.2f}) is below threshold ({threshold})",
            )
        ]
    return []


def _check_date_order(
    record: dict[str, Any],
    earlier_field: str,
    later_field: str,
) -> list[AuditIssue]:
    """Check that earlier_field date is not after later_field date."""
    earlier_val = record.get(earlier_field)
    later_val = record.get(later_field)

    if not earlier_val or not later_val:
        return []

    earlier_date = _parse_date(str(earlier_val))
    later_date = _parse_date(str(later_val))

    if earlier_date is None or later_date is None:
        return []  # Can't compare -- skip

    if later_date < earlier_date:
        return [("date_order", f"{later_field} is before {earlier_field}")]
    return []


def _check_enum_value(
    record: dict[str, Any],
    field: str,
    valid_values: frozenset[str],
    rule_key: str,
) -> list[AuditIssue]:
    """Check that a field value is in the accepted set (case-sensitive)."""
    value = record.get(field)
    if value is None:
        return []
    if str(value) not in valid_values:
        return [(rule_key, f"{field} '{value}' is not in accepted values")]
    return []


# ---------------------------------------------------------------------------
# Per-type audit functions
# ---------------------------------------------------------------------------


def audit_ad(record: dict[str, Any], confidence_threshold: float) -> list[AuditIssue]:
    """Audit an AD record. Returns list of (rule_key, message) tuples."""
    issues: list[AuditIssue] = []

    issues.extend(_check_confidence(record, confidence_threshold))

    # 1. description is empty
    desc = record.get("description")
    if not desc or (isinstance(desc, str) and not desc.strip()):
        issues.append(("description_empty", "description is empty"))

    # 2. compliance_date is before effective_date
    issues.extend(_check_date_order(record, "effective_date", "compliance_date"))

    # 3. next_due_date is before compliance_date or effective_date
    issues.extend(_check_date_order(record, "compliance_date", "next_due_date"))
    issues.extend(_check_date_order(record, "effective_date", "next_due_date"))

    # 4. recurring is Yes but all next_due fields are empty
    recurring = record.get("recurring")
    if isinstance(recurring, str) and recurring.strip().lower() == "yes":
        ndd = record.get("next_due_date")
        ndh = record.get("next_due_hours")
        ndc = record.get("next_due_cycles")
        if not ndd and ndh is None and ndc is None:
            issues.append(
                (
                    "recurring_no_next_due",
                    "recurring is Yes but next_due_date, next_due_hours, "
                    "and next_due_cycles are all empty",
                )
            )

    # 5. method_of_compliance filled but compliance_status empty
    moc = record.get("method_of_compliance")
    cs = record.get("compliance_status")
    if moc and (isinstance(moc, str) and moc.strip()) and not cs:
        issues.append(
            (
                "moc_without_status",
                "method_of_compliance is populated but compliance_status is empty",
            )
        )

    # 6. regulatory_authority not in accepted set
    issues.extend(
        _check_enum_value(
            record,
            "regulatory_authority",
            VALID_REGULATORY_AUTHORITIES,
            "invalid_enum",
        )
    )

    # 7. compliance_status not in accepted set
    issues.extend(
        _check_enum_value(
            record,
            "compliance_status",
            VALID_COMPLIANCE_STATUSES,
            "invalid_enum",
        )
    )

    return issues


def audit_sb(record: dict[str, Any], confidence_threshold: float) -> list[AuditIssue]:
    """Audit an SB record. Returns list of (rule_key, message) tuples."""
    issues: list[AuditIssue] = []

    issues.extend(_check_confidence(record, confidence_threshold))

    # 1. description is empty
    desc = record.get("description")
    if not desc or (isinstance(desc, str) and not desc.strip()):
        issues.append(("description_empty", "description is empty"))

    # 2+3. sb_type: empty check and enum check are mutually exclusive
    sb_type = record.get("sb_type")
    if not sb_type or (isinstance(sb_type, str) and not sb_type.strip()):
        issues.append(("sb_type_empty", "sb_type is empty"))
    else:
        issues.extend(_check_enum_value(record, "sb_type", VALID_SB_TYPES, "invalid_enum"))

    # 4. next_due_date is before compliance_date
    issues.extend(_check_date_order(record, "compliance_date", "next_due_date"))

    # 5. compliance_status not in accepted set
    issues.extend(
        _check_enum_value(
            record,
            "compliance_status",
            VALID_COMPLIANCE_STATUSES,
            "invalid_enum",
        )
    )

    return issues


def audit_inspection(
    record: dict[str, Any],
    confidence_threshold: float,
) -> list[AuditIssue]:
    """Audit an Inspection record. Returns list of (rule_key, message) tuples."""
    issues: list[AuditIssue] = []

    issues.extend(_check_confidence(record, confidence_threshold))

    # 1. inspection_name is not a substring of description
    name = record.get("inspection_name", "")
    desc = record.get("description")
    if name and desc and isinstance(name, str) and isinstance(desc, str):  # noqa: SIM102
        if name not in desc:
            issues.append(
                (
                    "name_mismatch",
                    "inspection_name is not a substring of description",
                )
            )

    # 2. next_due_date is before compliance_date
    issues.extend(_check_date_order(record, "compliance_date", "next_due_date"))

    # 3. ata_chapter doesn't match first 2 chars of search_keyword
    ata = record.get("ata_chapter")
    keyword = record.get("search_keyword")
    if ata and keyword and isinstance(ata, str) and isinstance(keyword, str):
        expected_prefix = keyword[:2]
        if ata != expected_prefix:
            issues.append(
                (
                    "ata_mismatch",
                    f"ata_chapter '{ata}' does not match first 2 characters "
                    f"of search_keyword '{expected_prefix}'",
                )
            )

    # 4. ata_chapter is not exactly 2 digits
    if ata and isinstance(ata, str) and not _ATA_CHAPTER_RE.match(ata):
        issues.append(
            (
                "invalid_ata_format",
                f"ata_chapter '{ata}' is not exactly 2 digits",
            )
        )

    return issues


def audit_component(
    record: dict[str, Any],
    confidence_threshold: float,
) -> list[AuditIssue]:
    """Audit a Component record. Returns list of (rule_key, message) tuples."""
    issues: list[AuditIssue] = []

    issues.extend(_check_confidence(record, confidence_threshold))

    # 1. component_name is not a substring of description
    name = record.get("component_name", "")
    desc = record.get("description")
    if name and desc and isinstance(name, str) and isinstance(desc, str):  # noqa: SIM102
        if name not in desc:
            issues.append(
                (
                    "name_mismatch",
                    "component_name is not a substring of description",
                )
            )

    # 2. next_due_date is before compliance_date
    issues.extend(_check_date_order(record, "compliance_date", "next_due_date"))

    # 3. ata_chapter doesn't match first 2 chars of search_keyword
    ata = record.get("ata_chapter")
    keyword = record.get("search_keyword")
    if ata and keyword and isinstance(ata, str) and isinstance(keyword, str):
        expected_prefix = keyword[:2]
        if ata != expected_prefix:
            issues.append(
                (
                    "ata_mismatch",
                    f"ata_chapter '{ata}' does not match first 2 characters "
                    f"of search_keyword '{expected_prefix}'",
                )
            )

    # 4. ata_chapter is not exactly 2 digits
    if ata and isinstance(ata, str) and not _ATA_CHAPTER_RE.match(ata):
        issues.append(
            (
                "invalid_ata_format",
                f"ata_chapter '{ata}' is not exactly 2 digits",
            )
        )

    # 5. neither part_number nor serial_number populated
    pn = record.get("part_number")
    sn = record.get("serial_number")
    has_pn = pn and (isinstance(pn, str) and pn.strip())
    has_sn = sn and (isinstance(sn, str) and sn.strip())
    if not has_pn and not has_sn:
        issues.append(
            (
                "missing_pn_sn",
                "neither part_number nor serial_number is populated",
            )
        )

    # 6. life_limited not in accepted values when populated
    issues.extend(_check_enum_value(record, "life_limited", VALID_LIFE_LIMITED, "invalid_enum"))

    return issues


def audit_other(record: dict[str, Any], confidence_threshold: float) -> list[AuditIssue]:
    """Audit an Other record. Returns list of (rule_key, message) tuples."""
    return _check_confidence(record, confidence_threshold)


# ---------------------------------------------------------------------------
# Preparation (minimal deterministic mutations)
# ---------------------------------------------------------------------------

# Mapping from record type key to the name field that needs truncation
_NAME_FIELDS: dict[str, str] = {
    "inspections": "inspection_name",
    "components": "component_name",
}


def prepare_records(all_records: dict[str, list[dict[str, Any]]]) -> None:
    """Truncate inspection_name/component_name to 50 chars before auditing.

    This is the single source of truth for the 50-char name limit.
    The LLM extracts full-length names; truncation happens here.
    """
    for record_type, name_field in _NAME_FIELDS.items():
        for record in all_records.get(record_type, []):
            name = record.get(name_field)
            if isinstance(name, str) and len(name) > _NAME_MAX_LENGTH:
                logger.debug(
                    "Truncating %s from %d to %d chars",
                    name_field,
                    len(name),
                    _NAME_MAX_LENGTH,
                )
                record[name_field] = name[:_NAME_MAX_LENGTH]


# ---------------------------------------------------------------------------
# Top-level entry point
# ---------------------------------------------------------------------------

# Dispatcher: record type key -> audit function
_AUDITORS: dict[str, Any] = {
    "ads": audit_ad,
    "sbs": audit_sb,
    "inspections": audit_inspection,
    "components": audit_component,
    "others": audit_other,
}


def audit_records(
    all_records: dict[str, list[dict[str, Any]]],
    confidence_threshold: float,
) -> AuditSummary:
    """Run all audit rules on merged records.

    1. Calls ``prepare_records()`` to apply deterministic preparation.
    2. Runs per-type audit functions on each record.
    3. Populates ``extraction_metadata.discrepancies`` on each record dict.
    4. Returns an ``AuditSummary`` with aggregate counts.
    """
    # Step 1: Prepare
    prepare_records(all_records)

    # Step 2+3: Audit and populate discrepancies
    total_flagged = 0
    total_discrepancies = 0
    rule_counts: dict[str, int] = {}

    for record_type, auditor_fn in _AUDITORS.items():
        for record in all_records.get(record_type, []):
            issues: list[AuditIssue] = auditor_fn(record, confidence_threshold)

            if issues:
                # Ensure extraction_metadata exists as a dict
                if "extraction_metadata" not in record:
                    record["extraction_metadata"] = {}
                metadata = record["extraction_metadata"]
                if not isinstance(metadata, dict):
                    metadata = {}
                    record["extraction_metadata"] = metadata

                # Populate discrepancies with human-readable messages
                existing = metadata.get("discrepancies", [])
                existing.extend(message for _, message in issues)
                metadata["discrepancies"] = existing

                total_flagged += 1
                total_discrepancies += len(issues)

                # Count by rule key
                for rule_key, _ in issues:
                    rule_counts[rule_key] = rule_counts.get(rule_key, 0) + 1

    logger.info(
        "Audit complete: %s records flagged, %s total discrepancies",
        total_flagged,
        total_discrepancies,
    )

    return AuditSummary(
        total_records_flagged=total_flagged,
        total_discrepancies=total_discrepancies,
        discrepancies_by_rule=rule_counts,
    )
