"""Shared JSON cleaning utilities for LLM output.

These handle common LLM response quirks: markdown code block wrappers
and trailing commentary after JSON objects.
"""

from __future__ import annotations

import json
import logging
from typing import Any

logger = logging.getLogger(__name__)


def strip_markdown_json(text: str) -> str:
    """Remove markdown code block wrappers from JSON text.

    Handles common LLM output patterns:
    - ```json ... ```
    - ``` ... ```
    """
    json_text = text.strip()
    if json_text.startswith("```json"):
        json_text = json_text[7:]
    if json_text.startswith("```"):
        json_text = json_text[3:]
    if json_text.endswith("```"):
        json_text = json_text[:-3]
    return json_text.strip()


def parse_json_safely(json_text: str) -> dict[str, Any]:
    """Parse JSON, handling extra content after the object.

    Uses raw_decode to extract the first valid JSON object,
    ignoring any trailing text that LLMs sometimes add.

    Raises:
        json.JSONDecodeError: If JSON is invalid.
    """
    decoder = json.JSONDecoder()
    try:
        parsed_data, end_idx = decoder.raw_decode(json_text)
        remaining = json_text[end_idx:].strip()
        if remaining:
            logger.warning(
                "Extra content after JSON object (ignoring %d chars)",
                len(remaining),
            )
        return parsed_data
    except json.JSONDecodeError:
        # Fall back to json.loads for better error message
        return json.loads(json_text)
