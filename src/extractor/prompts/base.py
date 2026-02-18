"""Shared prompt utilities used across all report families.

Model identification lives in src.bedrock.prompts.base (bedrock concern).
This module provides formatting helpers used by the prompt registry.
"""

from __future__ import annotations

from src.extractor.prompts.adsi.field_spec import JSON_OUTPUT_EXAMPLE


def format_json_output_example(page_num: int) -> str:
    """Format the JSON output example with the specific page number."""
    return JSON_OUTPUT_EXAMPLE.replace("{page_num}", str(page_num))


def format_multi_page_json_example(page_nums: list[int]) -> str:
    """Format the multi-page JSON output example with specific page numbers."""
    pages_str = ",\n    ".join(
        f'{{"page_num": {pn}, "ads": [...], "sbs": [...], "incomplete_entries": []}}'
        for pn in page_nums[:3]
    )
    if len(page_nums) > 3:
        pages_str += ",\n    ..."

    return f"""{{"pages": [
    {pages_str}
  ]
}}"""
