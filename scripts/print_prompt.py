#!/usr/bin/env python3
"""Print fully resolved prompts for any (report_family, model, mode) combo.

Usage:
    uv run python scripts/print_prompt.py adsi claude standard
    uv run python scripts/print_prompt.py status nova hybrid --page-num 3
    uv run python scripts/print_prompt.py adsi claude multi_page --page-nums 1,2,3
    uv run python scripts/print_prompt.py adsi claude hybrid --textract-placeholder
    uv run python scripts/print_prompt.py --all
"""

from __future__ import annotations

import argparse
import sys

from src.extractor.prompts import (
    build_extraction_prompt,
    build_multi_page_extraction_prompt,
    build_multi_page_hybrid_prompt,
    get_prompt_metadata,
    get_system_prompt,
)
from src.schemas.enums import ReportFamily

MODEL_IDS: dict[str, str] = {
    "claude": "anthropic.claude-sonnet-4-20250514-v1:0",
    "nova": "amazon.nova-premier-v1:0",
}

MODES = ("standard", "hybrid", "multi_page", "multi_page_hybrid")
TEXTRACT_PLACEHOLDER = "[TEXTRACT DATA WOULD APPEAR HERE]"


def print_divider(title: str) -> None:
    print(f"\n{'═' * 60}")
    print(f"  {title}")
    print(f"{'═' * 60}\n")


def print_prompt_combo(
    family: ReportFamily,
    model_family: str,
    mode: str,
    page_num: int = 1,
    page_nums: list[int] | None = None,
    textract_placeholder: bool = True,
) -> None:
    """Print the system prompt and extraction prompt for one combo."""
    model_id = MODEL_IDS[model_family]

    try:
        meta = get_prompt_metadata(family, model_id, mode)
    except NotImplementedError as e:
        print_divider(f"{family.value} / {model_family} / {mode}")
        print(f"  NOT IMPLEMENTED: {e}\n")
        return

    header = (
        f"{family.value} / {model_family} / {mode} "
        f"| v{meta['prompt_version']} | {meta['system_prompt_hash']}"
    )
    print_divider(header)

    # System prompt
    system = get_system_prompt(family, model_id, mode)
    print("─── SYSTEM PROMPT ───\n")
    print(system)

    # Extraction prompt
    print(f"\n{'─' * 40}")
    is_multi = mode.startswith("multi_page")
    is_hybrid = "hybrid" in mode

    try:
        if is_multi:
            nums = page_nums or [1, 2, 3]
            print(f"─── EXTRACTION PROMPT (pages {nums}) ───\n")
            if is_hybrid:
                ctx = {p: TEXTRACT_PLACEHOLDER for p in nums}
                extraction = build_multi_page_hybrid_prompt(family, model_id, nums, ctx)
            else:
                extraction = build_multi_page_extraction_prompt(family, model_id, nums)
        else:
            print(f"─── EXTRACTION PROMPT (page {page_num}) ───\n")
            if is_hybrid and textract_placeholder:
                extraction = build_extraction_prompt(
                    family, model_id, page_num, mode=mode,
                    textract_context=TEXTRACT_PLACEHOLDER,
                )
            elif is_hybrid:
                extraction = build_extraction_prompt(
                    family, model_id, page_num, mode=mode,
                    textract_context="(no textract context provided)",
                )
            else:
                extraction = build_extraction_prompt(
                    family, model_id, page_num, mode=mode,
                )
        print(extraction)
    except NotImplementedError as e:
        print(f"  EXTRACTION PROMPT NOT IMPLEMENTED: {e}")

    print()


def main() -> None:
    examples = """\
examples:
  uv run python scripts/print_prompt.py adsi claude standard
  uv run python scripts/print_prompt.py status nova hybrid --page-num 5
  uv run python scripts/print_prompt.py adsi claude multi_page --page-nums 1,2,3
  uv run python scripts/print_prompt.py adsi claude hybrid --no-textract
  uv run python scripts/print_prompt.py --all

families: adsi, status
models:   claude, nova
modes:    standard, hybrid, multi_page, multi_page_hybrid"""

    parser = argparse.ArgumentParser(
        description="Print fully resolved prompts for inspection.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=examples,
    )
    parser.add_argument("family", nargs="?", choices=["adsi", "status"],
                        help="Report family (adsi or status)")
    parser.add_argument("model", nargs="?", choices=list(MODEL_IDS),
                        help="Model family (claude or nova)")
    parser.add_argument("mode", nargs="?", choices=list(MODES),
                        help="Extraction mode")
    parser.add_argument("--page-num", type=int, default=1,
                        help="Page number for single-page prompts (default: 1)")
    parser.add_argument("--page-nums", type=str, default=None,
                        help="Comma-separated page nums for multi-page (default: 1,2,3)")
    parser.add_argument("--no-textract", action="store_true",
                        help="Skip textract placeholder in hybrid prompts")
    parser.add_argument("--all", action="store_true",
                        help="Print every implemented combo")

    args = parser.parse_args()
    page_nums = [int(x) for x in args.page_nums.split(",")] if args.page_nums else None

    if args.all:
        for family in ReportFamily:
            for model_family in MODEL_IDS:
                for mode in MODES:
                    print_prompt_combo(
                        family, model_family, mode,
                        page_num=args.page_num,
                        page_nums=page_nums,
                        textract_placeholder=not args.no_textract,
                    )
        return

    if not all([args.family, args.model, args.mode]):
        parser.error("Provide family, model, and mode -- or use --all")
        sys.exit(1)

    family = ReportFamily(args.family)
    print_prompt_combo(
        family, args.model, args.mode,
        page_num=args.page_num,
        page_nums=page_nums,
        textract_placeholder=not args.no_textract,
    )


if __name__ == "__main__":
    main()
