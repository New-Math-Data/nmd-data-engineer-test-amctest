"""Enums for report family and record type classification."""

from enum import StrEnum


class ReportFamily(StrEnum):
    """Top-level report classification.

    Determines which prompts, field specs, and record types are used
    during extraction.
    """

    ADSI = "adsi"
    STATUS = "status"


class RecordType(StrEnum):
    """Individual record category within a report family.

    ADSI reports produce: ad, sb
    Status reports produce: ad, sb, inspection, component, other
    """

    AD = "ad"
    SB = "sb"
    INSPECTION = "inspection"
    COMPONENT = "component"
    OTHER = "other"


# Which record types belong to which report family.
# Status reports can contain ADs and SBs inline (especially Traxxall/Skyshare).
# These should be extracted as proper AD/SB records, not shoved into "other".
REPORT_FAMILY_RECORD_TYPES: dict[ReportFamily, tuple[RecordType, ...]] = {
    ReportFamily.ADSI: (RecordType.AD, RecordType.SB),
    ReportFamily.STATUS: (
        RecordType.INSPECTION,
        RecordType.COMPONENT,
        RecordType.OTHER,
        RecordType.AD,
        RecordType.SB,
    ),
}
