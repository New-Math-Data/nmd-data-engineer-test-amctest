"""Tests for src/schemas/enums.py."""

from __future__ import annotations

from src.schemas.enums import REPORT_FAMILY_RECORD_TYPES
from src.schemas.enums import RecordType
from src.schemas.enums import ReportFamily


class TestReportFamily:
    """Tests for ReportFamily enum."""

    def test_values(self) -> None:
        assert ReportFamily.ADSI == "adsi"
        assert ReportFamily.STATUS == "status"

    def test_string_coercion(self) -> None:
        assert str(ReportFamily.ADSI) == "adsi"
        assert f"family={ReportFamily.STATUS}" == "family=status"

    def test_from_string(self) -> None:
        assert ReportFamily("adsi") is ReportFamily.ADSI
        assert ReportFamily("status") is ReportFamily.STATUS


class TestRecordType:
    """Tests for RecordType enum."""

    def test_values(self) -> None:
        assert RecordType.AD == "ad"
        assert RecordType.SB == "sb"
        assert RecordType.INSPECTION == "inspection"
        assert RecordType.COMPONENT == "component"
        assert RecordType.OTHER == "other"

    def test_all_members(self) -> None:
        assert len(RecordType) == 5


class TestReportFamilyRecordTypes:
    """Tests for the mapping of report families to record types."""

    def test_adsi_record_types(self) -> None:
        assert REPORT_FAMILY_RECORD_TYPES[ReportFamily.ADSI] == (
            RecordType.AD,
            RecordType.SB,
        )

    def test_status_record_types(self) -> None:
        assert REPORT_FAMILY_RECORD_TYPES[ReportFamily.STATUS] == (
            RecordType.INSPECTION,
            RecordType.COMPONENT,
            RecordType.OTHER,
            RecordType.AD,
            RecordType.SB,
        )

    def test_all_record_types_covered(self) -> None:
        """Every RecordType should appear in at least one family."""
        all_mapped = set()
        for types in REPORT_FAMILY_RECORD_TYPES.values():
            all_mapped.update(types)
        assert all_mapped == set(RecordType)

    def test_ad_sb_shared_across_families(self) -> None:
        """AD and SB appear in both ADSI and STATUS families."""
        adsi_types = set(REPORT_FAMILY_RECORD_TYPES[ReportFamily.ADSI])
        status_types = set(REPORT_FAMILY_RECORD_TYPES[ReportFamily.STATUS])
        assert {RecordType.AD, RecordType.SB} <= adsi_types
        assert {RecordType.AD, RecordType.SB} <= status_types
