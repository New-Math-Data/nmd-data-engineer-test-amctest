"""Prompt versioning constants and hash utility.

Human-readable version per report family prompt set, plus a
content-hash function for tamper detection. The validation harness
already stores system_prompt_hash; the version constant adds a
human-friendly label on top.

Bump rules:
    Major = field spec or schema meaning change
    Minor = instruction/wording behaviour change
    Patch = cosmetic wording only, no expected behaviour change
"""

from __future__ import annotations

import hashlib
from typing import TypedDict

from src.schemas.enums import ReportFamily

# ---------------------------------------------------------------------------
# Human-readable version per report-family prompt set
# ---------------------------------------------------------------------------

ADSI_PROMPT_VERSION = "2.0"  # Post-consolidation baseline
STATUS_PROMPT_VERSION = "1.0"  # Initial release

_FAMILY_VERSIONS: dict[ReportFamily, str] = {
    ReportFamily.ADSI: ADSI_PROMPT_VERSION,
    ReportFamily.STATUS: STATUS_PROMPT_VERSION,
}


class PromptMetadata(TypedDict):
    """Typed metadata returned by get_prompt_metadata()."""

    prompt_version: str
    system_prompt_hash: str
    model_family: str
    mode: str
    report_family: str


def get_prompt_version(report_family: ReportFamily) -> str:
    """Get the human-readable prompt version for a report family.

    Raises:
        ValueError: If no version is registered for the given family.
    """
    if report_family not in _FAMILY_VERSIONS:
        raise ValueError(f"No prompt version registered for {report_family!r}")
    return _FAMILY_VERSIONS[report_family]


def compute_prompt_hash(prompt_text: str) -> str:
    """Compute a short SHA-256 hash of prompt text for tamper detection.

    Returns the first 12 hex characters -- enough for uniqueness within
    a project without being unwieldy in logs and metadata.
    """
    return hashlib.sha256(prompt_text.encode()).hexdigest()[:12]
