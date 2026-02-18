"""Tests for the extraction record auditor.

Tests operate on plain dicts (the same representation used in
aggregate_results) rather than Pydantic model instances.
"""

from __future__ import annotations

from typing import Any

from src.extractor.record_auditor import _AUDITORS
from src.extractor.record_auditor import _parse_date
from src.extractor.record_auditor import audit_ad
from src.extractor.record_auditor import audit_component
from src.extractor.record_auditor import audit_inspection
from src.extractor.record_auditor import audit_other
from src.extractor.record_auditor import audit_records
from src.extractor.record_auditor import audit_sb
from src.extractor.record_auditor import prepare_records
from src.schemas.extraction import RECORD_TYPE_KEYS

# =========================================================================
# Helpers
# =========================================================================

DEFAULT_THRESHOLD = 0.6


def _meta(confidence: float = 0.9) -> dict[str, Any]:
    """Build a minimal extraction_metadata dict."""
    return {
        "llm_confidence": confidence,
        "textract_match_confidence": 0.0,
        "verified": False,
        "discrepancies": [],
    }


def _messages(issues: list[tuple[str, str]]) -> list[str]:
    """Extract just the message strings from audit issues."""
    return [msg for _, msg in issues]


def _has_rule(issues: list[tuple[str, str]], rule_key: str) -> bool:
    """Check if any issue has the given rule key."""
    return any(k == rule_key for k, _ in issues)


def _has_message(issues: list[tuple[str, str]], substring: str) -> bool:
    """Check if any issue message contains the substring."""
    return any(substring in msg for _, msg in issues)


def _clean_ad(**overrides: Any) -> dict[str, Any]:
    """Build a clean AD record that passes all rules."""
    record: dict[str, Any] = {
        "ad_number": "2022-02-15 PARA (G)",
        "description": "Wing spar inspection required",
        "regulatory_authority": "FAA",
        "search_keyword": "2022-02-15",
        "amendment": "39-12345",
        "effective_date": "15-Jan-2022",
        "compliance_date": "20-Mar-2023",
        "compliance_hours": 1250.5,
        "compliance_cycles": 450,
        "recurring": "No",
        "next_due_date": None,
        "next_due_hours": None,
        "next_due_cycles": None,
        "method_of_compliance": None,
        "compliance_status": "Complied With",
        "extraction_metadata": _meta(),
    }
    record.update(overrides)
    return record


def _clean_sb(**overrides: Any) -> dict[str, Any]:
    """Build a clean SB record that passes all rules."""
    record: dict[str, Any] = {
        "sb_number": "SB-2023-001",
        "description": "Engine maintenance procedure update",
        "search_keyword": "SB-2023-001",
        "sb_type": "Mandatory",
        "compliance_date": "12-Mar-2021",
        "compliance_hours": 5234.5,
        "compliance_cycles": 1234,
        "next_due_date": None,
        "next_due_hours": None,
        "next_due_cycles": None,
        "compliance_status": "Complied With",
        "extraction_metadata": _meta(),
    }
    record.update(overrides)
    return record


def _clean_inspection(**overrides: Any) -> dict[str, Any]:
    """Build a clean Inspection record that passes all rules."""
    record: dict[str, Any] = {
        "inspection_name": "Engine Borescope",
        "search_keyword": "72-1001",
        "description": "Engine Borescope Inspection per AMM",
        "compliance_date": "01-Jan-2024",
        "next_due_date": "01-Jul-2024",
        "ata_chapter": "72",
        "notes": None,
        "extraction_metadata": _meta(),
    }
    record.update(overrides)
    return record


def _clean_component(**overrides: Any) -> dict[str, Any]:
    """Build a clean Component record that passes all rules."""
    record: dict[str, Any] = {
        "component_name": "Fuel Control Unit",
        "search_keyword": "73-2001",
        "description": "Fuel Control Unit - Honeywell",
        "part_number": "PN-12345",
        "serial_number": "SN-67890",
        "life_limited": "Yes",
        "compliance_date": "01-Jan-2024",
        "next_due_date": "01-Jul-2024",
        "ata_chapter": "73",
        "notes": None,
        "extraction_metadata": _meta(),
    }
    record.update(overrides)
    return record


def _clean_other(**overrides: Any) -> dict[str, Any]:
    """Build a clean Other record that passes all rules."""
    record: dict[str, Any] = {
        "name": "Miscellaneous item",
        "search_keyword": "MISC-001",
        "description": "Some note",
        "notes": None,
        "extraction_metadata": _meta(),
    }
    record.update(overrides)
    return record


# =========================================================================
# Date parsing
# =========================================================================


class TestParseDate:
    def test_dd_mmm_yyyy(self) -> None:
        d = _parse_date("15-Jan-2024")
        assert d is not None
        assert d.year == 2024 and d.month == 1 and d.day == 15

    def test_mmm_dd_yyyy(self) -> None:
        d = _parse_date("Mar/20/2023")
        assert d is not None
        assert d.year == 2023 and d.month == 3 and d.day == 20

    def test_single_digit_day(self) -> None:
        d = _parse_date("5-Jan-2024")
        assert d is not None
        assert d.day == 5

    def test_unparseable(self) -> None:
        assert _parse_date("not-a-date") is None

    def test_empty_string(self) -> None:
        assert _parse_date("") is None

    def test_whitespace(self) -> None:
        assert _parse_date("  ") is None


# =========================================================================
# AD audit
# =========================================================================


class TestAuditAD:
    def test_clean_ad_no_issues(self) -> None:
        assert audit_ad(_clean_ad(), DEFAULT_THRESHOLD) == []

    def test_low_confidence(self) -> None:
        record = _clean_ad(extraction_metadata=_meta(0.3))
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "low_confidence")
        assert _has_message(issues, "below threshold")

    def test_empty_description(self) -> None:
        issues = audit_ad(_clean_ad(description=""), DEFAULT_THRESHOLD)
        assert _has_rule(issues, "description_empty")

    def test_none_description(self) -> None:
        issues = audit_ad(_clean_ad(description=None), DEFAULT_THRESHOLD)
        assert _has_rule(issues, "description_empty")

    def test_compliance_before_effective(self) -> None:
        record = _clean_ad(
            effective_date="20-Mar-2023",
            compliance_date="15-Jan-2022",
        )
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "date_order")
        assert _has_message(issues, "compliance_date is before effective_date")

    def test_next_due_before_compliance(self) -> None:
        record = _clean_ad(
            compliance_date="20-Mar-2023",
            next_due_date="15-Jan-2022",
        )
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert _has_message(issues, "next_due_date is before compliance_date")

    def test_next_due_before_effective(self) -> None:
        record = _clean_ad(
            effective_date="20-Mar-2023",
            next_due_date="15-Jan-2022",
        )
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert _has_message(issues, "next_due_date is before effective_date")

    def test_recurring_yes_no_next_due(self) -> None:
        record = _clean_ad(
            recurring="Yes",
            next_due_date=None,
            next_due_hours=None,
            next_due_cycles=None,
        )
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "recurring_no_next_due")

    def test_recurring_yes_with_next_due_date(self) -> None:
        record = _clean_ad(
            recurring="Yes",
            next_due_date="01-Jul-2024",
        )
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert not _has_rule(issues, "recurring_no_next_due")

    def test_recurring_yes_with_next_due_hours(self) -> None:
        record = _clean_ad(
            recurring="Yes",
            next_due_hours=5000.0,
        )
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert not _has_rule(issues, "recurring_no_next_due")

    def test_moc_without_status(self) -> None:
        record = _clean_ad(
            method_of_compliance="Complied per AD",
            compliance_status=None,
        )
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "moc_without_status")

    def test_invalid_regulatory_authority(self) -> None:
        record = _clean_ad(regulatory_authority="NASA")
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "invalid_enum")
        assert _has_message(issues, "regulatory_authority")

    def test_valid_regulatory_authority(self) -> None:
        for auth in ("FAA", "TCCA", "EASA", "CAA-UK", "ANAC", "CASA"):
            record = _clean_ad(regulatory_authority=auth)
            issues = audit_ad(record, DEFAULT_THRESHOLD)
            assert not _has_message(issues, "regulatory_authority")

    def test_invalid_compliance_status(self) -> None:
        record = _clean_ad(compliance_status="Done")
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "invalid_enum")
        assert _has_message(issues, "compliance_status")

    def test_valid_compliance_status(self) -> None:
        for status in (
            "Open",
            "Complied With",
            "Recurring",
            "N/A",
            "Superseded",
            "Terminated",
            "Deferred",
        ):
            record = _clean_ad(compliance_status=status)
            issues = audit_ad(record, DEFAULT_THRESHOLD)
            assert not any(
                "compliance_status" in msg and "not in accepted values" in msg for _, msg in issues
            )

    def test_date_parsing_failure_skips_temporal(self) -> None:
        """If a date can't be parsed, temporal checks are skipped (no false flag)."""
        record = _clean_ad(
            effective_date="INVALID",
            compliance_date="20-Mar-2023",
        )
        issues = audit_ad(record, DEFAULT_THRESHOLD)
        assert not _has_rule(issues, "date_order")


# =========================================================================
# SB audit
# =========================================================================


class TestAuditSB:
    def test_clean_sb_no_issues(self) -> None:
        assert audit_sb(_clean_sb(), DEFAULT_THRESHOLD) == []

    def test_low_confidence(self) -> None:
        record = _clean_sb(extraction_metadata=_meta(0.1))
        issues = audit_sb(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "low_confidence")

    def test_empty_description(self) -> None:
        issues = audit_sb(_clean_sb(description=""), DEFAULT_THRESHOLD)
        assert _has_rule(issues, "description_empty")

    def test_empty_sb_type(self) -> None:
        issues = audit_sb(_clean_sb(sb_type=""), DEFAULT_THRESHOLD)
        assert _has_rule(issues, "sb_type_empty")

    def test_none_sb_type(self) -> None:
        issues = audit_sb(_clean_sb(sb_type=None), DEFAULT_THRESHOLD)
        assert _has_rule(issues, "sb_type_empty")

    def test_empty_sb_type_no_double_flag(self) -> None:
        """Empty sb_type should only produce one discrepancy, not two."""
        issues = audit_sb(_clean_sb(sb_type=""), DEFAULT_THRESHOLD)
        sb_issues = [(k, m) for k, m in issues if "sb_type" in m]
        assert len(sb_issues) == 1

    def test_invalid_sb_type(self) -> None:
        record = _clean_sb(sb_type="Critical")
        issues = audit_sb(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "invalid_enum")
        assert _has_message(issues, "sb_type")

    def test_valid_sb_types(self) -> None:
        for t in ("Mandatory", "Recommended", "Informational", "Optional", "Alert", "Temporary"):
            record = _clean_sb(sb_type=t)
            issues = audit_sb(record, DEFAULT_THRESHOLD)
            assert not _has_message(issues, "sb_type")

    def test_next_due_before_compliance(self) -> None:
        record = _clean_sb(
            compliance_date="20-Mar-2023",
            next_due_date="15-Jan-2022",
        )
        issues = audit_sb(record, DEFAULT_THRESHOLD)
        assert _has_message(issues, "next_due_date is before compliance_date")

    def test_invalid_compliance_status(self) -> None:
        record = _clean_sb(compliance_status="Finished")
        issues = audit_sb(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "invalid_enum")
        assert _has_message(issues, "compliance_status")


# =========================================================================
# Inspection audit
# =========================================================================


class TestAuditInspection:
    def test_clean_inspection_no_issues(self) -> None:
        assert audit_inspection(_clean_inspection(), DEFAULT_THRESHOLD) == []

    def test_low_confidence(self) -> None:
        record = _clean_inspection(extraction_metadata=_meta(0.2))
        issues = audit_inspection(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "low_confidence")

    def test_name_not_in_description(self) -> None:
        record = _clean_inspection(
            inspection_name="Landing Gear",
            description="Engine Borescope Inspection",
        )
        issues = audit_inspection(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "name_mismatch")

    def test_name_exact_match_ok(self) -> None:
        record = _clean_inspection(
            inspection_name="Engine Borescope",
            description="Engine Borescope",
        )
        issues = audit_inspection(record, DEFAULT_THRESHOLD)
        assert not _has_rule(issues, "name_mismatch")

    def test_next_due_before_compliance(self) -> None:
        record = _clean_inspection(
            compliance_date="20-Mar-2024",
            next_due_date="15-Jan-2024",
        )
        issues = audit_inspection(record, DEFAULT_THRESHOLD)
        assert _has_message(issues, "next_due_date is before compliance_date")

    def test_ata_chapter_mismatch(self) -> None:
        record = _clean_inspection(
            ata_chapter="32",
            search_keyword="72-1001",
        )
        issues = audit_inspection(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "ata_mismatch")

    def test_ata_chapter_matches(self) -> None:
        record = _clean_inspection(ata_chapter="72", search_keyword="72-1001")
        issues = audit_inspection(record, DEFAULT_THRESHOLD)
        assert not _has_rule(issues, "ata_mismatch")

    def test_ata_chapter_not_2_digits(self) -> None:
        record = _clean_inspection(ata_chapter="7", search_keyword="7-1001")
        issues = audit_inspection(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "invalid_ata_format")

    def test_ata_chapter_letters(self) -> None:
        record = _clean_inspection(ata_chapter="AB", search_keyword="AB-1001")
        issues = audit_inspection(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "invalid_ata_format")


# =========================================================================
# Component audit
# =========================================================================


class TestAuditComponent:
    def test_clean_component_no_issues(self) -> None:
        assert audit_component(_clean_component(), DEFAULT_THRESHOLD) == []

    def test_low_confidence(self) -> None:
        record = _clean_component(extraction_metadata=_meta(0.4))
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "low_confidence")

    def test_name_not_in_description(self) -> None:
        record = _clean_component(
            component_name="Engine Mount",
            description="Fuel Control Unit - Honeywell",
        )
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "name_mismatch")

    def test_next_due_before_compliance(self) -> None:
        record = _clean_component(
            compliance_date="20-Mar-2024",
            next_due_date="15-Jan-2024",
        )
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert _has_message(issues, "next_due_date is before compliance_date")

    def test_ata_chapter_mismatch(self) -> None:
        record = _clean_component(
            ata_chapter="32",
            search_keyword="73-2001",
        )
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "ata_mismatch")

    def test_ata_not_2_digits(self) -> None:
        record = _clean_component(ata_chapter="7", search_keyword="7-2001")
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "invalid_ata_format")

    def test_no_part_or_serial(self) -> None:
        record = _clean_component(part_number=None, serial_number=None)
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "missing_pn_sn")

    def test_part_only_ok(self) -> None:
        record = _clean_component(part_number="PN-123", serial_number=None)
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert not _has_rule(issues, "missing_pn_sn")

    def test_serial_only_ok(self) -> None:
        record = _clean_component(part_number=None, serial_number="SN-123")
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert not _has_rule(issues, "missing_pn_sn")

    def test_invalid_life_limited(self) -> None:
        record = _clean_component(life_limited="Maybe")
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "invalid_enum")
        assert _has_message(issues, "life_limited")

    def test_valid_life_limited(self) -> None:
        for val in ("Yes", "No"):
            record = _clean_component(life_limited=val)
            issues = audit_component(record, DEFAULT_THRESHOLD)
            assert not _has_message(issues, "life_limited")

    def test_null_life_limited_ok(self) -> None:
        record = _clean_component(life_limited=None)
        issues = audit_component(record, DEFAULT_THRESHOLD)
        assert not _has_message(issues, "life_limited")


# =========================================================================
# Other audit
# =========================================================================


class TestAuditOther:
    def test_clean_other_no_issues(self) -> None:
        assert audit_other(_clean_other(), DEFAULT_THRESHOLD) == []

    def test_low_confidence(self) -> None:
        record = _clean_other(extraction_metadata=_meta(0.05))
        issues = audit_other(record, DEFAULT_THRESHOLD)
        assert _has_rule(issues, "low_confidence")

    def test_high_confidence_ok(self) -> None:
        record = _clean_other(extraction_metadata=_meta(0.9))
        assert audit_other(record, DEFAULT_THRESHOLD) == []


# =========================================================================
# prepare_records
# =========================================================================


class TestPrepareRecords:
    def test_truncates_inspection_name(self) -> None:
        long_name = "A" * 60
        records: dict[str, list[dict[str, Any]]] = {
            "inspections": [{"inspection_name": long_name}],
        }
        prepare_records(records)
        assert len(records["inspections"][0]["inspection_name"]) == 50

    def test_truncates_component_name(self) -> None:
        long_name = "B" * 80
        records: dict[str, list[dict[str, Any]]] = {
            "components": [{"component_name": long_name}],
        }
        prepare_records(records)
        assert len(records["components"][0]["component_name"]) == 50

    def test_short_names_unchanged(self) -> None:
        records: dict[str, list[dict[str, Any]]] = {
            "inspections": [{"inspection_name": "Short"}],
            "components": [{"component_name": "Also Short"}],
        }
        prepare_records(records)
        assert records["inspections"][0]["inspection_name"] == "Short"
        assert records["components"][0]["component_name"] == "Also Short"

    def test_exactly_50_unchanged(self) -> None:
        name_50 = "X" * 50
        records: dict[str, list[dict[str, Any]]] = {
            "inspections": [{"inspection_name": name_50}],
        }
        prepare_records(records)
        assert records["inspections"][0]["inspection_name"] == name_50

    def test_ad_records_not_affected(self) -> None:
        records: dict[str, list[dict[str, Any]]] = {
            "ads": [{"ad_number": "AD-001", "description": "A" * 100}],
        }
        prepare_records(records)
        # No truncation should occur on AD records
        assert len(records["ads"][0]["description"]) == 100


# =========================================================================
# _AUDITORS coverage
# =========================================================================


class TestAuditorsCoverage:
    def test_auditors_cover_all_record_types(self) -> None:
        """_AUDITORS keys must match RECORD_TYPE_KEYS to prevent silent skips."""
        assert set(_AUDITORS.keys()) == set(RECORD_TYPE_KEYS)


# =========================================================================
# audit_records (top-level integration)
# =========================================================================


class TestAuditRecords:
    def test_clean_records_zero_flags(self) -> None:
        all_records: dict[str, list[dict[str, Any]]] = {
            "ads": [_clean_ad()],
            "sbs": [_clean_sb()],
            "inspections": [_clean_inspection()],
            "components": [_clean_component()],
            "others": [_clean_other()],
        }
        summary = audit_records(all_records, DEFAULT_THRESHOLD)
        assert summary["total_records_flagged"] == 0
        assert summary["total_discrepancies"] == 0
        assert summary["discrepancies_by_rule"] == {}

    def test_flagged_records_have_discrepancies(self) -> None:
        ad = _clean_ad(description="", extraction_metadata=_meta(0.3))
        all_records: dict[str, list[dict[str, Any]]] = {
            "ads": [ad],
            "sbs": [],
            "inspections": [],
            "components": [],
            "others": [],
        }
        summary = audit_records(all_records, DEFAULT_THRESHOLD)
        assert summary["total_records_flagged"] == 1
        assert summary["total_discrepancies"] >= 2  # low confidence + empty description

        # Discrepancies should be written to the record as plain strings
        meta = all_records["ads"][0]["extraction_metadata"]
        assert len(meta["discrepancies"]) >= 2
        assert all(isinstance(d, str) for d in meta["discrepancies"])

    def test_prepare_runs_before_audit(self) -> None:
        """Name truncation should happen before the substring check."""
        long_desc = "Engine Borescope Inspection per Aircraft Maintenance Manual procedures and requirements"
        long_name = long_desc  # LLM copies full description as name
        record = _clean_inspection(
            inspection_name=long_name,
            description=long_desc,
        )
        all_records: dict[str, list[dict[str, Any]]] = {
            "ads": [],
            "sbs": [],
            "inspections": [record],
            "components": [],
            "others": [],
        }
        _summary = audit_records(all_records, DEFAULT_THRESHOLD)
        # Name was truncated to 50 chars
        assert len(all_records["inspections"][0]["inspection_name"]) == 50
        # Truncated name IS a substring of description, so no "not a substring" flag
        assert not any(
            "not a substring" in d
            for d in all_records["inspections"][0]["extraction_metadata"]["discrepancies"]
        )

    def test_summary_rule_counts(self) -> None:
        """Rule counts are aggregated across records."""
        ad1 = _clean_ad(description="")
        ad2 = _clean_ad(description="")
        all_records: dict[str, list[dict[str, Any]]] = {
            "ads": [ad1, ad2],
            "sbs": [],
            "inspections": [],
            "components": [],
            "others": [],
        }
        summary = audit_records(all_records, DEFAULT_THRESHOLD)
        assert summary["discrepancies_by_rule"].get("description_empty") == 2

    def test_missing_extraction_metadata_created(self) -> None:
        """If extraction_metadata is missing, it should be created."""
        ad = _clean_ad(description="")
        del ad["extraction_metadata"]
        all_records: dict[str, list[dict[str, Any]]] = {
            "ads": [ad],
            "sbs": [],
            "inspections": [],
            "components": [],
            "others": [],
        }
        audit_records(all_records, DEFAULT_THRESHOLD)
        assert "extraction_metadata" in all_records["ads"][0]
        assert len(all_records["ads"][0]["extraction_metadata"]["discrepancies"]) > 0

    def test_empty_record_lists(self) -> None:
        """No crash with all empty lists."""
        all_records: dict[str, list[dict[str, Any]]] = {
            "ads": [],
            "sbs": [],
            "inspections": [],
            "components": [],
            "others": [],
        }
        summary = audit_records(all_records, DEFAULT_THRESHOLD)
        assert summary["total_records_flagged"] == 0

    def test_multiple_record_types_flagged(self) -> None:
        ad = _clean_ad(description="")
        sb = _clean_sb(sb_type=None)
        comp = _clean_component(part_number=None, serial_number=None)
        all_records: dict[str, list[dict[str, Any]]] = {
            "ads": [ad],
            "sbs": [sb],
            "inspections": [],
            "components": [comp],
            "others": [],
        }
        summary = audit_records(all_records, DEFAULT_THRESHOLD)
        assert summary["total_records_flagged"] == 3
        assert summary["total_discrepancies"] >= 3

    def test_non_numeric_confidence_does_not_crash(self) -> None:
        """Corrupted llm_confidence should not crash the auditor."""
        ad = _clean_ad(extraction_metadata={"llm_confidence": "bad", "discrepancies": []})
        all_records: dict[str, list[dict[str, Any]]] = {
            "ads": [ad],
            "sbs": [],
            "inspections": [],
            "components": [],
            "others": [],
        }
        # Should not raise -- _get_confidence returns 0.0 on bad data
        summary = audit_records(all_records, DEFAULT_THRESHOLD)
        assert summary["total_records_flagged"] >= 1
