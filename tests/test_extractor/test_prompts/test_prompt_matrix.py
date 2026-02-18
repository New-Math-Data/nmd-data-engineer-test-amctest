"""Prompt matrix test.

Iterates every (report_family, model_family, mode) combination and
asserts it either returns a valid non-empty string or raises
NotImplementedError (intentional gap).

This catches "did I forget to update hybrid?" mechanically.
"""

from __future__ import annotations

import pytest
from src.extractor.prompts import get_system_prompt
from src.schemas.enums import ReportFamily

FAMILIES = list(ReportFamily)
MODEL_IDS = {
    "claude": "anthropic.claude-sonnet-4-20250514-v1:0",
    "nova": "amazon.nova-premier-v1:0",
}
MODES = ("standard", "hybrid", "multi_page", "multi_page_hybrid")

# Intentional gaps: (family, model_family, mode) tuples that should raise NotImplementedError
EXPECTED_NOT_IMPLEMENTED = {
    (ReportFamily.ADSI, "nova", "multi_page"),
    (ReportFamily.ADSI, "nova", "multi_page_hybrid"),
    (ReportFamily.STATUS, "nova", "multi_page"),
    (ReportFamily.STATUS, "nova", "multi_page_hybrid"),
}


@pytest.mark.parametrize(
    "report_family,model_family,mode",
    [(family, mf, mode) for family in FAMILIES for mf in MODEL_IDS for mode in MODES],
)
def test_prompt_matrix(report_family: ReportFamily, model_family: str, mode: str) -> None:
    """Every combo either returns a valid prompt or raises NotImplementedError."""
    model_id = MODEL_IDS[model_family]

    if (report_family, model_family, mode) in EXPECTED_NOT_IMPLEMENTED:
        with pytest.raises(NotImplementedError):
            get_system_prompt(report_family, model_id, mode)
    else:
        result = get_system_prompt(report_family, model_id, mode)
        assert isinstance(result, str), f"Expected str, got {type(result)}"
        assert len(result) > 100, f"Prompt too short ({len(result)} chars)"
