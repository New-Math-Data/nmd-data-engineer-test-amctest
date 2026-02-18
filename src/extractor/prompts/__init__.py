"""Prompt registry for all report families and model families.

This package owns all prompt selection logic. The registry dispatches
on (report_family, model_family, mode) to return the correct system
prompt and extraction prompt.

Usage:
    from src.extractor.prompts import get_system_prompt, build_extraction_prompt

    system = get_system_prompt(ReportFamily.ADSI, model_id, mode="standard")
    prompt = build_extraction_prompt(ReportFamily.ADSI, model_id, page_num=1, mode="standard")
"""

from __future__ import annotations

from typing import Any

from src.bedrock.utils import get_model_family
from src.extractor.prompts.adsi.claude_prompts import (
    CLAUDE_HYBRID_SYSTEM_PROMPT as _ADSI_CLAUDE_HYBRID,
)
from src.extractor.prompts.adsi.claude_prompts import (
    CLAUDE_MULTI_PAGE_HYBRID_SYSTEM_PROMPT as _ADSI_CLAUDE_MP_HYBRID,
)
from src.extractor.prompts.adsi.claude_prompts import (
    CLAUDE_MULTI_PAGE_SYSTEM_PROMPT as _ADSI_CLAUDE_MP,
)
from src.extractor.prompts.adsi.claude_prompts import CLAUDE_SYSTEM_PROMPT as _ADSI_CLAUDE_STD
from src.extractor.prompts.adsi.claude_prompts import (
    build_claude_extraction_prompt as _adsi_claude_std,
)
from src.extractor.prompts.adsi.claude_prompts import build_claude_hybrid_prompt as _adsi_claude_hyb
from src.extractor.prompts.adsi.claude_prompts import (
    build_claude_multi_page_extraction_prompt as _adsi_claude_mp,
)
from src.extractor.prompts.adsi.claude_prompts import (
    build_claude_multi_page_hybrid_prompt as _adsi_claude_mp_hyb,
)
from src.extractor.prompts.adsi.nova_prompts import NOVA_HYBRID_SYSTEM_PROMPT as _ADSI_NOVA_HYBRID
from src.extractor.prompts.adsi.nova_prompts import NOVA_SYSTEM_PROMPT as _ADSI_NOVA_STD
from src.extractor.prompts.adsi.nova_prompts import build_nova_extraction_prompt as _adsi_nova_std
from src.extractor.prompts.adsi.nova_prompts import build_nova_hybrid_prompt as _adsi_nova_hyb
from src.extractor.prompts.status.claude_prompts import (
    CLAUDE_HYBRID_SYSTEM_PROMPT as _STATUS_CLAUDE_HYBRID,
)
from src.extractor.prompts.status.claude_prompts import (
    CLAUDE_MULTI_PAGE_HYBRID_SYSTEM_PROMPT as _STATUS_CLAUDE_MP_HYBRID,
)
from src.extractor.prompts.status.claude_prompts import (
    CLAUDE_MULTI_PAGE_SYSTEM_PROMPT as _STATUS_CLAUDE_MP,
)
from src.extractor.prompts.status.claude_prompts import CLAUDE_SYSTEM_PROMPT as _STATUS_CLAUDE_STD
from src.extractor.prompts.status.claude_prompts import (
    build_claude_extraction_prompt as _status_claude_std,
)
from src.extractor.prompts.status.claude_prompts import (
    build_claude_hybrid_prompt as _status_claude_hyb,
)
from src.extractor.prompts.status.claude_prompts import (
    build_claude_multi_page_extraction_prompt as _status_claude_mp,
)
from src.extractor.prompts.status.claude_prompts import (
    build_claude_multi_page_hybrid_prompt as _status_claude_mp_hyb,
)
from src.extractor.prompts.status.nova_prompts import (
    NOVA_HYBRID_SYSTEM_PROMPT as _STATUS_NOVA_HYBRID,
)
from src.extractor.prompts.status.nova_prompts import NOVA_SYSTEM_PROMPT as _STATUS_NOVA_STD
from src.extractor.prompts.status.nova_prompts import (
    build_nova_extraction_prompt as _status_nova_std,
)
from src.extractor.prompts.status.nova_prompts import build_nova_hybrid_prompt as _status_nova_hyb
from src.extractor.prompts.versioning import PromptMetadata
from src.extractor.prompts.versioning import compute_prompt_hash
from src.extractor.prompts.versioning import get_prompt_version
from src.schemas.enums import ReportFamily

# ---------------------------------------------------------------------------
# System prompts: {report_family: {model_family: {mode: prompt_str}}}
# ---------------------------------------------------------------------------

_SYSTEM_PROMPTS: dict[ReportFamily, dict[str, dict[str, str]]] = {
    ReportFamily.ADSI: {
        "claude": {
            "standard": _ADSI_CLAUDE_STD,
            "hybrid": _ADSI_CLAUDE_HYBRID,
            "multi_page": _ADSI_CLAUDE_MP,
            "multi_page_hybrid": _ADSI_CLAUDE_MP_HYBRID,
        },
        "nova": {
            "standard": _ADSI_NOVA_STD,
            "hybrid": _ADSI_NOVA_HYBRID,
            # Nova multi-page prompts do not exist yet. Fail fast.
        },
    },
    ReportFamily.STATUS: {
        "claude": {
            "standard": _STATUS_CLAUDE_STD,
            "hybrid": _STATUS_CLAUDE_HYBRID,
            "multi_page": _STATUS_CLAUDE_MP,
            "multi_page_hybrid": _STATUS_CLAUDE_MP_HYBRID,
        },
        "nova": {
            "standard": _STATUS_NOVA_STD,
            "hybrid": _STATUS_NOVA_HYBRID,
            # Nova multi-page prompts do not exist yet. Fail fast.
        },
    },
}

# ---------------------------------------------------------------------------
# Single-page extraction prompt builders
# ---------------------------------------------------------------------------

_STANDARD_BUILDERS: dict[ReportFamily, dict[str, Any]] = {
    ReportFamily.ADSI: {"claude": _adsi_claude_std, "nova": _adsi_nova_std},
    ReportFamily.STATUS: {"claude": _status_claude_std, "nova": _status_nova_std},
}

_HYBRID_BUILDERS: dict[ReportFamily, dict[str, Any]] = {
    ReportFamily.ADSI: {"claude": _adsi_claude_hyb, "nova": _adsi_nova_hyb},
    ReportFamily.STATUS: {"claude": _status_claude_hyb, "nova": _status_nova_hyb},
}

# ---------------------------------------------------------------------------
# Multi-page extraction prompt builders
# ---------------------------------------------------------------------------

_MULTI_PAGE_STANDARD_BUILDERS: dict[ReportFamily, dict[str, Any]] = {
    ReportFamily.ADSI: {"claude": _adsi_claude_mp},
    ReportFamily.STATUS: {"claude": _status_claude_mp},
    # Nova: intentionally absent -- fail fast below
}

_MULTI_PAGE_HYBRID_BUILDERS: dict[ReportFamily, dict[str, Any]] = {
    ReportFamily.ADSI: {"claude": _adsi_claude_mp_hyb},
    ReportFamily.STATUS: {"claude": _status_claude_mp_hyb},
    # Nova: intentionally absent -- fail fast below
}

_VALID_MODES = ("standard", "hybrid", "multi_page", "multi_page_hybrid")


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def get_system_prompt(
    report_family: ReportFamily,
    model_id: str,
    mode: str = "standard",
) -> str:
    """Get the system prompt for a report family, model, and extraction mode.

    Args:
        report_family: Which report family (ADSI, STATUS).
        model_id: Bedrock model ID.
        mode: One of "standard", "hybrid", "multi_page", "multi_page_hybrid".

    Raises:
        NotImplementedError: If the specific family/model/mode combo is not available.
        ValueError: If mode is invalid or model family unknown.
    """
    if mode not in _VALID_MODES:
        raise ValueError(f"Invalid mode: {mode!r}. Must be one of {_VALID_MODES}")

    family_prompts = _SYSTEM_PROMPTS.get(report_family)
    if family_prompts is None:
        raise ValueError(f"Unknown report family: {report_family!r}")

    model_family = get_model_family(model_id)
    model_prompts = family_prompts.get(model_family)
    if model_prompts is None:
        raise ValueError(f"Unknown model family: {model_family}")

    if mode not in model_prompts:
        raise NotImplementedError(
            f"{model_family.capitalize()} {mode} prompts not implemented for {report_family}. "
            f"Available modes for {model_family}: {list(model_prompts.keys())}"
        )

    return model_prompts[mode]


def build_extraction_prompt(
    report_family: ReportFamily,
    model_id: str,
    page_num: int,
    mode: str = "standard",
    textract_context: str | None = None,
) -> str:
    """Build a single-page extraction prompt.

    Args:
        report_family: Which report family.
        model_id: Bedrock model ID.
        page_num: Page number (1-indexed).
        mode: "standard" or "hybrid".
        textract_context: Required for hybrid mode.

    Raises:
        NotImplementedError: If the family/model combo is not available.
        ValueError: If mode invalid or hybrid without textract_context.
    """
    if mode not in ("standard", "hybrid"):
        raise ValueError(f"Invalid mode for single-page: {mode!r}. Must be 'standard' or 'hybrid'")

    model_family = get_model_family(model_id)

    if mode == "hybrid":
        if textract_context is None:
            raise ValueError("textract_context is required for hybrid mode")
        builders = _HYBRID_BUILDERS.get(report_family, {})
        builder = builders.get(model_family)
        if builder is None:
            raise NotImplementedError(
                f"No hybrid prompt builder for {model_family}/{report_family}"
            )
        return builder(page_num, textract_context)

    builders = _STANDARD_BUILDERS.get(report_family, {})
    builder = builders.get(model_family)
    if builder is None:
        raise NotImplementedError(f"No standard prompt builder for {model_family}/{report_family}")
    return builder(page_num)


def build_multi_page_extraction_prompt(
    report_family: ReportFamily,
    model_id: str,
    page_nums: list[int],
) -> str:
    """Build a multi-page standard extraction prompt.

    Raises:
        NotImplementedError: If the family/model combo doesn't support multi-page.
    """
    model_family = get_model_family(model_id)
    builders = _MULTI_PAGE_STANDARD_BUILDERS.get(report_family, {})
    builder = builders.get(model_family)
    if builder is None:
        raise NotImplementedError(
            f"{model_family.capitalize()} multi-page prompts not implemented for {report_family}"
        )
    return builder(page_nums)


def build_multi_page_hybrid_prompt(
    report_family: ReportFamily,
    model_id: str,
    page_nums: list[int],
    pages_textract_context: dict[int, str],
) -> str:
    """Build a multi-page hybrid extraction prompt.

    Raises:
        NotImplementedError: If the family/model combo doesn't support multi-page hybrid.
    """
    model_family = get_model_family(model_id)
    builders = _MULTI_PAGE_HYBRID_BUILDERS.get(report_family, {})
    builder = builders.get(model_family)
    if builder is None:
        raise NotImplementedError(
            f"{model_family.capitalize()} multi-page hybrid prompts not implemented "
            f"for {report_family}"
        )
    return builder(page_nums, pages_textract_context)


def get_prompt_metadata(
    report_family: ReportFamily,
    model_id: str,
    mode: str = "standard",
) -> PromptMetadata:
    """Get version and hash metadata for a prompt combination.

    Useful for logging alongside extraction results.

    Raises:
        Same exceptions as get_system_prompt if the combo is invalid.
    """
    system_prompt = get_system_prompt(report_family, model_id, mode)
    model_family = get_model_family(model_id)
    return PromptMetadata(
        prompt_version=get_prompt_version(report_family),
        system_prompt_hash=compute_prompt_hash(system_prompt),
        model_family=model_family,
        mode=mode,
        report_family=report_family.value,
    )


__all__ = [
    "get_system_prompt",
    "build_extraction_prompt",
    "build_multi_page_extraction_prompt",
    "build_multi_page_hybrid_prompt",
    "get_prompt_metadata",
]
