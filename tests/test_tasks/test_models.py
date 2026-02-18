"""Tests for src/tasks/models.py Pydantic models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from src.tasks.models import ProcessDocumentInput
from src.tasks.models import ProcessDocumentOutput


class TestProcessDocumentInput:
    """Tests for ProcessDocumentInput model."""

    def test_valid_minimal_input(self) -> None:
        """Test creation with only required fields.

        Note: approach and batch_size default to None, meaning "use profile".
        The profile is the authoritative source for these settings.
        """
        input_data = ProcessDocumentInput(
            pdf_s3_uri="s3://bucket/file.pdf",
            output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0001.json",
            page_numbers=[1],
            batch_id="batch_0001_0001",
        )
        assert input_data.pdf_s3_uri == "s3://bucket/file.pdf"
        assert input_data.output_s3_uri == "s3://bucket/cached-results/batches/batch_0001_0001.json"
        assert input_data.page_numbers == [1]
        assert input_data.batch_id == "batch_0001_0001"
        # approach and batch_size are None by default (use profile)
        assert input_data.approach is None
        assert input_data.batch_size is None

    def test_valid_full_input(self) -> None:
        """Test creation with all fields."""
        input_data = ProcessDocumentInput(
            pdf_s3_uri="s3://bucket/file.pdf",
            output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0010.json",
            page_numbers=list(range(1, 11)),
            batch_id="batch_0001_0010",
            approach="hybrid",
            model_id="anthropic.claude-opus-4",
            batch_size=3,
            textract_cache_s3_uri="s3://bucket/textract/cache.json",
        )
        assert input_data.page_numbers == list(range(1, 11))
        assert input_data.approach == "hybrid"
        assert input_data.model_id == "anthropic.claude-opus-4"
        assert input_data.batch_size == 3
        assert input_data.textract_cache_s3_uri == "s3://bucket/textract/cache.json"

    def test_batch_size_min_bound(self) -> None:
        """Test batch_size minimum value of 1."""
        input_data = ProcessDocumentInput(
            pdf_s3_uri="s3://bucket/file.pdf",
            output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0001.json",
            page_numbers=[1],
            batch_id="batch_0001_0001",
            batch_size=1,
        )
        assert input_data.batch_size == 1

    def test_batch_size_max_bound(self) -> None:
        """Test batch_size maximum value of 10."""
        input_data = ProcessDocumentInput(
            pdf_s3_uri="s3://bucket/file.pdf",
            output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0001.json",
            page_numbers=[1],
            batch_id="batch_0001_0001",
            batch_size=10,
        )
        assert input_data.batch_size == 10

    def test_batch_size_below_min_raises(self) -> None:
        """Test batch_size below 1 raises validation error."""
        with pytest.raises(ValidationError, match="batch_size"):
            ProcessDocumentInput(
                pdf_s3_uri="s3://bucket/file.pdf",
                output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0001.json",
                page_numbers=[1],
                batch_id="batch_0001_0001",
                batch_size=0,
            )

    def test_batch_size_above_max_raises(self) -> None:
        """Test batch_size above 10 raises validation error."""
        with pytest.raises(ValidationError, match="batch_size"):
            ProcessDocumentInput(
                pdf_s3_uri="s3://bucket/file.pdf",
                output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0001.json",
                page_numbers=[1],
                batch_id="batch_0001_0001",
                batch_size=11,
            )

    def test_invalid_approach_raises(self) -> None:
        """Test invalid approach value raises validation error."""
        with pytest.raises(ValidationError, match="approach"):
            ProcessDocumentInput(
                pdf_s3_uri="s3://bucket/file.pdf",
                output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0001.json",
                page_numbers=[1],
                batch_id="batch_0001_0001",
                approach="invalid",  # type: ignore[arg-type]
            )

    def test_valid_approach_values(self) -> None:
        """Test valid approach values are accepted."""
        for approach in ["llm", "hybrid"]:
            input_data = ProcessDocumentInput(
                pdf_s3_uri="s3://bucket/file.pdf",
                output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0001.json",
                page_numbers=[1],
                batch_id="batch_0001_0001",
                approach=approach,  # type: ignore[arg-type]
            )
            assert input_data.approach == approach

    def test_missing_required_field_raises(self) -> None:
        """Test missing pdf_s3_uri raises validation error."""
        with pytest.raises(ValidationError):
            ProcessDocumentInput(
                output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0001.json",
                page_numbers=[1],
                batch_id="batch_0001_0001",
            )  # type: ignore[arg-type] -- should raise error

    # === Parallel mode tests ===

    def test_parallel_mode_with_output_s3_uri_and_page_numbers(self) -> None:
        """Test parallel mode requires output_s3_uri, page_numbers, and batch_id."""
        input_data = ProcessDocumentInput(
            pdf_s3_uri="s3://bucket/file.pdf",
            output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0025.json",
            page_numbers=[1, 2, 3, 4, 5],
            batch_id="batch_0001_0005",  # Required for parallel mode
        )
        assert input_data.output_s3_uri == "s3://bucket/cached-results/batches/batch_0001_0025.json"
        assert input_data.page_numbers == [1, 2, 3, 4, 5]
        assert input_data.batch_id == "batch_0001_0005"

    def test_parallel_mode_output_s3_uri_without_page_numbers_raises(self) -> None:
        """Test that output_s3_uri without page_numbers raises validation error.

        This prevents the Map state from accidentally producing legacy outputs
        that lack page_coverage metadata, which would break aggregation.
        """
        with pytest.raises(ValidationError, match="page_numbers is missing"):
            ProcessDocumentInput(
                pdf_s3_uri="s3://bucket/file.pdf",
                output_s3_uri="s3://bucket/cached-results/batch.json",
                # page_numbers is missing - should fail!
            )

    def test_parallel_mode_page_numbers_without_output_s3_uri_raises(self) -> None:
        """Test that page_numbers without output_s3_uri raises validation error.

        This prevents misconfiguration where parallel mode writes to legacy path.
        """
        with pytest.raises(ValidationError, match="output_s3_uri is required"):
            ProcessDocumentInput(
                pdf_s3_uri="s3://bucket/file.pdf",
                page_numbers=[1, 2, 3, 4, 5],
                batch_id="batch_0001_0005",
            )

    def test_parallel_mode_page_numbers_without_batch_id_raises(self) -> None:
        """Test that page_numbers without batch_id raises validation error.

        batch_id is required for tracing and debugging batch failures.
        """
        with pytest.raises(ValidationError, match="batch_id is missing"):
            ProcessDocumentInput(
                pdf_s3_uri="s3://bucket/file.pdf",
                output_s3_uri="s3://bucket/cached-results/batch.json",
                page_numbers=[1, 2, 3, 4, 5],
                # batch_id is missing - should fail!
            )

    def test_parallel_mode_complete_valid_input(self) -> None:
        """Test parallel mode with all required fields (output_s3_uri, page_numbers, batch_id)."""
        input_data = ProcessDocumentInput(
            pdf_s3_uri="s3://bucket/file.pdf",
            output_s3_uri="s3://bucket/cached-results/batch.json",
            page_numbers=[1, 2, 3, 4, 5],
            batch_id="batch_0001_0005",
        )
        assert input_data.page_numbers == [1, 2, 3, 4, 5]
        assert input_data.output_s3_uri == "s3://bucket/cached-results/batch.json"
        assert input_data.batch_id == "batch_0001_0005"

    def test_parallel_mode_full_input(self) -> None:
        """Test parallel mode with all parallel-specific fields."""
        input_data = ProcessDocumentInput(
            pdf_s3_uri="s3://bucket/file.pdf",
            output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0025.json",
            page_numbers=[
                1,
                2,
                3,
                4,
                5,
                6,
                7,
                8,
                9,
                10,
                11,
                12,
                13,
                14,
                15,
                16,
                17,
                18,
                19,
                20,
                21,
                22,
                23,
                24,
                25,
            ],
            batch_id="batch_0001_0025",
            textract_cache_s3_uri="s3://bucket/textract/raw.json",
            approach="hybrid",
            batch_size=5,
        )
        assert input_data.output_s3_uri == "s3://bucket/cached-results/batches/batch_0001_0025.json"
        assert input_data.page_numbers == list(range(1, 26))
        assert input_data.batch_id == "batch_0001_0025"
        assert input_data.approach == "hybrid"
        assert input_data.batch_size == 5

    def test_no_output_location_raises(self) -> None:
        """Test that missing output_s3_uri raises error."""
        with pytest.raises(ValidationError, match="output_s3_uri is required"):
            ProcessDocumentInput(
                pdf_s3_uri="s3://bucket/file.pdf",
            )


class TestProcessDocumentOutput:
    """Tests for ProcessDocumentOutput model."""

    def test_success_output(self) -> None:
        """Test successful output creation."""
        output = ProcessDocumentOutput(
            status="success",
            pages_processed=10,
            total_ads=5,
            total_sbs=3,
            output_s3_uri="s3://bucket/results.json",
        )
        assert output.status == "success"
        assert output.pages_processed == 10
        assert output.total_ads == 5
        assert output.total_sbs == 3
        assert output.error is None

    def test_failed_output(self) -> None:
        """Test failed output with error message."""
        output = ProcessDocumentOutput(
            status="failed",
            error="Processing failed due to invalid PDF",
        )
        assert output.status == "failed"
        assert output.error == "Processing failed due to invalid PDF"
        assert output.pages_processed == 0
        assert output.output_s3_uri is None

    def test_model_dump(self) -> None:
        """Test model serialization."""
        output = ProcessDocumentOutput(
            status="success",
            pages_processed=5,
            total_ads=2,
            total_sbs=1,
            output_s3_uri="s3://bucket/output.json",
        )
        dumped = output.model_dump()
        assert dumped["status"] == "success"
        assert dumped["pages_processed"] == 5
