"""Few-shot examples for the report classifier.

Loads PDF examples and their expected classifications from the manifest.
Each example provides a real report PDF and the correct classification,
used as few-shot demonstrations in the Bedrock request.

The full PDF is sent (not just the first page) because these are small
reports (2-3 pages) and the token cost is insignificant relative to
the classification accuracy benefit.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

_EXAMPLES_DIR = Path(__file__).parent
_MANIFEST_PATH = _EXAMPLES_DIR / "manifest.json"


@dataclass
class ClassifierExample:
    """A single few-shot example for the classifier."""

    filename: str
    report_family: str
    reasoning: str
    pdf_bytes: bytes

    @property
    def expected_output(self) -> dict[str, Any]:
        """The expected JSON output for this example."""
        return {
            "report_family": self.report_family,
            "confidence": 1.0,
            "reasoning": self.reasoning,
        }


def load_examples(max_examples: int | None = None) -> list[ClassifierExample]:
    """Load classifier few-shot examples from the manifest.

    Loads the full PDF for each example -- these are small reports
    (2-3 pages) and the token savings from truncating are insignificant.

    Args:
        max_examples: Optional limit on number of examples to load.

    Returns:
        List of ClassifierExample objects.
    """
    if not _MANIFEST_PATH.exists():
        logger.warning("Classifier examples manifest not found: %s", _MANIFEST_PATH)
        return []

    manifest = json.loads(_MANIFEST_PATH.read_text())
    examples: list[ClassifierExample] = []

    for entry in manifest:
        if max_examples is not None and len(examples) >= max_examples:
            break

        pdf_path = _EXAMPLES_DIR / entry["filename"]
        if not pdf_path.exists():
            logger.warning("Example PDF not found: %s", pdf_path)
            continue

        try:
            examples.append(
                ClassifierExample(
                    filename=entry["filename"],
                    report_family=entry["report_family"],
                    reasoning=entry["reasoning"],
                    pdf_bytes=pdf_path.read_bytes(),
                )
            )
        except Exception:
            logger.exception("Failed to load example: %s", entry["filename"])

    logger.info("Loaded %d classifier example(s)", len(examples))
    return examples
