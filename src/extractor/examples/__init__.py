"""Few-shot example loader for extraction prompts.

This module provides functionality to load annotated example images and their
expected JSON outputs for few-shot learning. Examples are organized by report
family so only relevant examples are loaded for each extraction.

Directory structure:
    src/extractor/examples/
      adsi/
        ad_example_1/
          annotated_image.png     # Annotated source page with field markers
          expected_output.json    # Expected ExtractionResult JSON
        sb_example_1/
          annotated_image.png
          expected_output.json
      status/
        camp_2025_status_1/       # Camp Systems (inspection + component)
          annotated_image.png
          expected_output.json
        veryon_status_1/          # Veryon/Flightdocs (component + inspection)
          annotated_image.png
          expected_output.json
        traxxall_status_1/        # Traxxall/Skyshare (inspection)
          annotated_image.png
          expected_output.json
"""

from __future__ import annotations

import base64
import json
import logging
from pathlib import Path

from src.schemas.examples import FewShotExample

logger = logging.getLogger(__name__)


class ExampleLoader:
    """Loads few-shot examples from report-family subdirectories.

    Examples are organized under ``{examples_dir}/{report_family}/``.
    A ``report_family`` must be provided to ``load_examples`` so only
    the correct family's examples are loaded (preventing ADSI examples
    from leaking into status report extractions, for instance).

    Example:
        >>> loader = ExampleLoader()
        >>> examples = loader.load_examples("adsi")
        >>> for ex in examples:
        ...     print(f"Loaded example: {ex.name}")

        >>> # Load specific examples by name
        >>> examples = loader.load_examples("adsi", ["ad_example_1"])
    """

    # Default path: src/extractor/examples/ (same directory as this module)
    DEFAULT_EXAMPLES_DIR = Path(__file__).parent

    def __init__(self, examples_dir: Path | None = None) -> None:
        """Initialize the example loader.

        Args:
            examples_dir: Optional custom path to examples root directory.
                         Defaults to src/extractor/examples/
        """
        self.examples_dir = examples_dir or self.DEFAULT_EXAMPLES_DIR

    def load_examples(
        self,
        report_family: str | None = None,
        example_names: list[str] | None = None,
    ) -> list[FewShotExample]:
        """Load few-shot examples for a specific report family.

        Args:
            report_family: Report family to load examples for (e.g. "adsi",
                "status"). When provided, loads from the corresponding
                subdirectory. When None, logs a warning and returns an empty
                list as a guardrail against cross-family example leakage.
            example_names: Optional list of specific example directory names
                to load. If None, loads all available examples for the family.

        Returns:
            List of FewShotExample objects, sorted alphabetically by name.
        """
        if report_family is None:
            logger.warning(
                "report_family not provided to load_examples; "
                "returning empty list to prevent cross-family leakage"
            )
            return []

        family_dir = self.examples_dir / report_family
        if not family_dir.exists():
            logger.warning(
                f"No examples directory for report family '{report_family}': {family_dir}"
            )
            return []

        examples: list[FewShotExample] = []

        # Determine which directories to load
        if example_names:
            dirs_to_load = [family_dir / name for name in example_names]
        else:
            dirs_to_load = sorted(
                d
                for d in family_dir.iterdir()
                if d.is_dir() and not d.name.startswith("_") and not d.name.startswith(".")
            )

        for example_dir in dirs_to_load:
            if not example_dir.is_dir():
                logger.warning(f"Example directory not found: {example_dir}")
                continue

            example = self._load_example(example_dir)
            if example:
                examples.append(example)
                logger.debug(f"Loaded example: {example.name}")

        logger.info(f"Loaded {len(examples)} few-shot example(s) for '{report_family}'")
        return examples

    def _load_example(self, example_dir: Path) -> FewShotExample | None:
        """Load a single example from a directory."""
        # Find image file (support png, jpg, jpeg)
        image_path: Path | None = None
        media_type: str | None = None

        image_extensions = [
            (".png", "image/png"),
            (".jpg", "image/jpeg"),
            (".jpeg", "image/jpeg"),
        ]

        for ext, mime in image_extensions:
            candidate = example_dir / f"annotated_image{ext}"
            if candidate.exists():
                image_path = candidate
                media_type = mime
                break

        if not image_path:
            logger.warning(
                f"No annotated_image found in {example_dir} "
                "(expected annotated_image.png, .jpg, or .jpeg)"
            )
            return None

        # Load expected output JSON
        output_path = example_dir / "expected_output.json"
        if not output_path.exists():
            logger.warning(f"No expected_output.json found in {example_dir}")
            return None

        try:
            # Read and encode image
            image_bytes = image_path.read_bytes()
            image_base64 = base64.standard_b64encode(image_bytes).decode("utf-8")

            # Read expected output
            expected_output = json.loads(output_path.read_text())

            return FewShotExample(
                name=example_dir.name,
                image_base64=image_base64,
                image_media_type=media_type,  # type: ignore[arg-type]
                expected_output=expected_output,
            )

        except (OSError, json.JSONDecodeError) as e:
            logger.error(f"Failed to load example from {example_dir}: {e}")
            return None

    def get_example_count(self, report_family: str | None = None) -> int:
        """Get the number of available examples for a report family.

        Args:
            report_family: Report family to count examples for. Returns 0
                with a warning if None (same guardrail as load_examples).

        Returns:
            Number of valid example directories found.
        """
        if report_family is None:
            logger.warning("report_family not provided to get_example_count; returning 0")
            return 0

        family_dir = self.examples_dir / report_family
        if not family_dir.exists():
            return 0

        count = 0
        for d in family_dir.iterdir():
            if d.is_dir() and not d.name.startswith("_") and not d.name.startswith("."):
                # Check for required files
                has_image = any(
                    (d / f"annotated_image{ext}").exists() for ext in [".png", ".jpg", ".jpeg"]
                )
                has_output = (d / "expected_output.json").exists()
                if has_image and has_output:
                    count += 1

        return count


# Re-export for convenient imports
__all__ = ["FewShotExample", "ExampleLoader"]
