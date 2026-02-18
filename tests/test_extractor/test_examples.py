"""Tests for src/extractor/examples ExampleLoader and FewShotExample."""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pytest
from src.extractor.examples import ExampleLoader
from src.schemas.examples import FewShotExample

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def tmp_examples_dir(tmp_path: Path) -> Path:
    """Create a temporary examples directory with report family subdirectories."""
    return tmp_path


@pytest.fixture
def adsi_examples_dir(tmp_examples_dir: Path) -> Path:
    """Create an 'adsi' subdirectory with one valid example."""
    adsi_dir = tmp_examples_dir / "adsi"
    adsi_dir.mkdir()

    ex_dir = adsi_dir / "ad_example_1"
    ex_dir.mkdir()

    # Create a minimal 1x1 PNG (valid header)
    (ex_dir / "annotated_image.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 50)
    (ex_dir / "expected_output.json").write_text(
        json.dumps({"ads": [{"ad_number": "2023-01"}], "sbs": []})
    )
    return adsi_dir


@pytest.fixture
def status_examples_dir(tmp_examples_dir: Path) -> Path:
    """Create an empty 'status' subdirectory (no examples yet)."""
    status_dir = tmp_examples_dir / "status"
    status_dir.mkdir()
    return status_dir


@pytest.fixture
def loader(tmp_examples_dir: Path) -> ExampleLoader:
    """Create an ExampleLoader pointing at the temp directory."""
    return ExampleLoader(examples_dir=tmp_examples_dir)


# ---------------------------------------------------------------------------
# FewShotExample model tests
# ---------------------------------------------------------------------------


class TestFewShotExample:
    """Tests for the FewShotExample Pydantic model."""

    def test_model_creation(self) -> None:
        """Model can be created with required fields."""
        ex = FewShotExample(
            name="test",
            image_base64="abc123",
            image_media_type="image/png",
            expected_output={"ads": []},
        )
        assert ex.name == "test"
        assert ex.image_base64 == "abc123"


# ---------------------------------------------------------------------------
# ExampleLoader -- report_family routing
# ---------------------------------------------------------------------------


class TestExampleLoaderFamilyRouting:
    """Tests for report_family-aware loading."""

    def test_load_adsi_examples(self, loader: ExampleLoader, adsi_examples_dir: Path) -> None:  # noqa: ARG002
        """Loading with report_family='adsi' finds examples in the adsi/ subdir."""
        examples = loader.load_examples(report_family="adsi")
        assert len(examples) == 1
        assert examples[0].name == "ad_example_1"

    def test_load_status_returns_empty_when_no_examples(
        self,
        loader: ExampleLoader,
        status_examples_dir: Path,  # noqa: ARG002
    ) -> None:
        """Loading status family returns empty list when no examples exist."""
        examples = loader.load_examples(report_family="status")
        assert examples == []

    def test_load_nonexistent_family_returns_empty(self, loader: ExampleLoader) -> None:
        """Loading a nonexistent family returns empty list with warning."""
        examples = loader.load_examples(report_family="nonexistent")
        assert examples == []

    def test_none_report_family_returns_empty_with_warning(
        self, loader: ExampleLoader, caplog: pytest.LogCaptureFixture
    ) -> None:
        """Passing report_family=None returns empty list (guardrail)."""
        with caplog.at_level(logging.WARNING):
            examples = loader.load_examples(report_family=None)
        assert examples == []
        assert "report_family not provided" in caplog.text

    def test_families_are_isolated(self, tmp_examples_dir: Path, adsi_examples_dir: Path) -> None:  # noqa: ARG002
        """ADSI examples are not returned when loading status family."""
        # Create status dir (empty)
        (tmp_examples_dir / "status").mkdir(exist_ok=True)
        loader = ExampleLoader(examples_dir=tmp_examples_dir)

        adsi = loader.load_examples(report_family="adsi")
        status = loader.load_examples(report_family="status")

        assert len(adsi) == 1
        assert len(status) == 0


# ---------------------------------------------------------------------------
# ExampleLoader -- specific example_names
# ---------------------------------------------------------------------------


class TestExampleLoaderSpecificNames:
    """Tests for loading specific examples by name."""

    def test_load_specific_example(self, loader: ExampleLoader, adsi_examples_dir: Path) -> None:  # noqa: ARG002
        """Can load a specific example by name."""
        examples = loader.load_examples(report_family="adsi", example_names=["ad_example_1"])
        assert len(examples) == 1
        assert examples[0].name == "ad_example_1"

    def test_load_nonexistent_specific_name(
        self,
        loader: ExampleLoader,
        adsi_examples_dir: Path,  # noqa: ARG002
    ) -> None:
        """Requesting a nonexistent example name returns empty list."""
        examples = loader.load_examples(report_family="adsi", example_names=["does_not_exist"])
        assert examples == []


# ---------------------------------------------------------------------------
# ExampleLoader -- file format handling
# ---------------------------------------------------------------------------


class TestExampleLoaderFileFormats:
    """Tests for image format support and error handling."""

    def test_loads_jpeg_image(self, tmp_examples_dir: Path) -> None:
        """Loader supports .jpg images."""
        family_dir = tmp_examples_dir / "adsi"
        family_dir.mkdir(exist_ok=True)
        ex_dir = family_dir / "jpeg_example"
        ex_dir.mkdir()

        (ex_dir / "annotated_image.jpg").write_bytes(b"\xff\xd8\xff" + b"\x00" * 50)
        (ex_dir / "expected_output.json").write_text(json.dumps({"ads": []}))

        loader = ExampleLoader(examples_dir=tmp_examples_dir)
        examples = loader.load_examples(report_family="adsi")
        assert len(examples) == 1
        assert examples[0].image_media_type == "image/jpeg"

    def test_skips_dir_without_image(self, tmp_examples_dir: Path) -> None:
        """Directories missing annotated_image are skipped with warning."""
        family_dir = tmp_examples_dir / "adsi"
        family_dir.mkdir(exist_ok=True)
        ex_dir = family_dir / "no_image"
        ex_dir.mkdir()
        (ex_dir / "expected_output.json").write_text(json.dumps({"ads": []}))

        loader = ExampleLoader(examples_dir=tmp_examples_dir)
        examples = loader.load_examples(report_family="adsi")
        assert examples == []

    def test_skips_dir_without_expected_output(self, tmp_examples_dir: Path) -> None:
        """Directories missing expected_output.json are skipped with warning."""
        family_dir = tmp_examples_dir / "adsi"
        family_dir.mkdir(exist_ok=True)
        ex_dir = family_dir / "no_json"
        ex_dir.mkdir()
        (ex_dir / "annotated_image.png").write_bytes(b"\x89PNG" + b"\x00" * 50)

        loader = ExampleLoader(examples_dir=tmp_examples_dir)
        examples = loader.load_examples(report_family="adsi")
        assert examples == []

    def test_skips_invalid_json(self, tmp_examples_dir: Path) -> None:
        """Directories with invalid JSON are skipped."""
        family_dir = tmp_examples_dir / "adsi"
        family_dir.mkdir(exist_ok=True)
        ex_dir = family_dir / "bad_json"
        ex_dir.mkdir()
        (ex_dir / "annotated_image.png").write_bytes(b"\x89PNG" + b"\x00" * 50)
        (ex_dir / "expected_output.json").write_text("not valid json{")

        loader = ExampleLoader(examples_dir=tmp_examples_dir)
        examples = loader.load_examples(report_family="adsi")
        assert examples == []

    def test_skips_hidden_and_underscore_dirs(self, tmp_examples_dir: Path) -> None:
        """Directories starting with . or _ are ignored."""
        family_dir = tmp_examples_dir / "adsi"
        family_dir.mkdir(exist_ok=True)

        for name in ["_private", ".hidden", "__pycache__"]:
            d = family_dir / name
            d.mkdir()
            (d / "annotated_image.png").write_bytes(b"\x89PNG" + b"\x00" * 50)
            (d / "expected_output.json").write_text(json.dumps({"ads": []}))

        loader = ExampleLoader(examples_dir=tmp_examples_dir)
        examples = loader.load_examples(report_family="adsi")
        assert examples == []


# ---------------------------------------------------------------------------
# ExampleLoader -- get_example_count
# ---------------------------------------------------------------------------


class TestExampleCount:
    """Tests for get_example_count method."""

    def test_count_adsi(self, loader: ExampleLoader, adsi_examples_dir: Path) -> None:  # noqa: ARG002
        """Counts valid examples in adsi/ subdirectory."""
        assert loader.get_example_count("adsi") == 1

    def test_count_empty_family(self, loader: ExampleLoader, status_examples_dir: Path) -> None:  # noqa: ARG002
        """Empty family returns 0."""
        assert loader.get_example_count("status") == 0

    def test_count_nonexistent_family(self, loader: ExampleLoader) -> None:
        """Nonexistent family returns 0."""
        assert loader.get_example_count("nonexistent") == 0

    def test_count_none_family_returns_zero(self, loader: ExampleLoader) -> None:
        """None family returns 0 with warning (consistent with load_examples)."""
        assert loader.get_example_count(None) == 0


# ---------------------------------------------------------------------------
# ExampleLoader -- default directory
# ---------------------------------------------------------------------------


class TestExampleLoaderDefaults:
    """Tests for default directory behavior."""

    def test_default_dir_points_to_extractor_examples(self) -> None:
        """DEFAULT_EXAMPLES_DIR points to src/extractor/examples/."""
        loader = ExampleLoader()
        assert loader.examples_dir.name == "examples"
        assert loader.examples_dir.parent.name == "extractor"

    def test_real_adsi_examples_loadable(self) -> None:
        """Real ADSI examples in the repo can be loaded."""
        loader = ExampleLoader()
        examples = loader.load_examples(report_family="adsi")
        # We have 3 ADSI examples: ad_example_1, ad_example_2, sb_example_1
        assert len(examples) == 3
        names = {e.name for e in examples}
        assert "ad_example_1" in names
        assert "ad_example_2" in names
        assert "sb_example_1" in names

    def test_real_status_examples_loadable(self) -> None:
        """Real status examples in the repo can be loaded."""
        loader = ExampleLoader()
        examples = loader.load_examples(report_family="status")
        # We have vendor-specific status examples
        assert len(examples) >= 1
        names = {e.name for e in examples}
        assert "veryon_status_1" in names
