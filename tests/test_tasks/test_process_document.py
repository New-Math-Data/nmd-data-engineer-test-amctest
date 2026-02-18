"""Tests for src/tasks/process_document.py ProcessDocumentTask."""

from __future__ import annotations

import json
from io import BytesIO
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.common.extraction_config import ExtractionProfile
from src.extractor import PageProcessor
from src.schemas.enums import ReportFamily
from src.schemas.page import PageExtractionResult
from src.schemas.records import ADRecord
from src.schemas.records import ExtractionMetadata
from src.schemas.records import SBRecord
from src.tasks.process_document import ProcessDocumentTask


@pytest.fixture
def sample_extraction_metadata() -> ExtractionMetadata:
    """Create sample extraction metadata."""
    return ExtractionMetadata(
        llm_confidence=0.95,
        textract_match_confidence=0.0,
        verified=False,
        discrepancies=[],
    )


@pytest.fixture
def sample_ad_result(sample_extraction_metadata: ExtractionMetadata) -> ADRecord:
    """Create sample AD for result testing."""
    return ADRecord(
        ad_number="2022-01-01",
        search_keyword="2022-01-01",
        description="Test AD",
        regulatory_authority="FAA",
        pdf_locations={},
        extraction_metadata=sample_extraction_metadata,
    )


@pytest.fixture
def sample_sb_result(sample_extraction_metadata: ExtractionMetadata) -> SBRecord:
    """Create sample SB for result testing."""
    return SBRecord(
        sb_number="SB-001",
        search_keyword="SB-001",
        description="Test SB",
        pdf_locations={},
        extraction_metadata=sample_extraction_metadata,
    )


@pytest.fixture
def sample_page_results(
    sample_ad_result: ADRecord,
    sample_sb_result: SBRecord,
) -> dict[int, PageExtractionResult]:
    """Create sample page results for flatten tests."""
    return {
        1: PageExtractionResult(
            page_num=1,
            ads=[sample_ad_result],
            sbs=[],
        ),
        2: PageExtractionResult(
            page_num=2,
            ads=[],
            sbs=[sample_sb_result],
        ),
    }


@pytest.mark.usefixtures("mock_bedrock_settings", "mock_load_extraction_profile")
class TestProcessDocumentTaskInit:
    """Tests for ProcessDocumentTask initialization."""

    def test_init_loads_profile(
        self,
        mock_extraction_profile: ExtractionProfile,
    ) -> None:
        """Test init loads extraction profile."""
        task = ProcessDocumentTask()

        assert task.profile is not None
        assert task.profile.name == mock_extraction_profile.name


@pytest.mark.usefixtures("mock_bedrock_settings", "mock_load_extraction_profile")
class TestCreateProcessor:
    """Tests for _create_processor method."""

    def test_create_llm_processor(
        self,
    ) -> None:
        """Test creating PageProcessor for llm approach."""
        task = ProcessDocumentTask()
        processor = task._create_processor(approach="llm")

        assert isinstance(processor, PageProcessor)
        assert processor.use_textract is False
        assert processor.report_family == ReportFamily.ADSI

    def test_create_hybrid_processor(
        self,
    ) -> None:
        """Test creating PageProcessor with use_textract=True for hybrid approach."""
        task = ProcessDocumentTask()
        processor = task._create_processor(approach="hybrid")

        assert isinstance(processor, PageProcessor)
        assert processor.use_textract is True

    def test_create_processor_with_report_family(
        self,
    ) -> None:
        """Test creating PageProcessor with explicit report_family."""
        task = ProcessDocumentTask()
        processor = task._create_processor(
            approach="llm",
            report_family=ReportFamily.STATUS,
        )

        assert processor.report_family == ReportFamily.STATUS


@pytest.mark.usefixtures("mock_bedrock_settings", "mock_load_extraction_profile")
class TestFlattenResults:
    """Tests for _flatten_results method."""

    def test_flatten_in_order(
        self,
        sample_page_results: dict[int, PageExtractionResult],
    ) -> None:
        """Test results are flattened in page order."""
        task = ProcessDocumentTask()
        page_nums = [1, 2]

        all_ads, all_sbs, all_inspections, all_components, all_others = task._flatten_results(
            sample_page_results, page_nums
        )

        assert len(all_ads) == 1
        assert len(all_sbs) == 1
        assert all_ads[0]["ad_number"] == "2022-01-01"
        assert all_sbs[0]["sb_number"] == "SB-001"
        assert all_inspections == []
        assert all_components == []
        assert all_others == []

    def test_flatten_strips_pdf_locations_but_keeps_metadata(
        self,
        sample_page_results: dict[int, PageExtractionResult],
    ) -> None:
        """pdf_locations stripped, extraction_metadata preserved for auditor."""
        task = ProcessDocumentTask()
        page_nums = [1, 2]

        all_ads, all_sbs, _insp, _comp, _oth = task._flatten_results(sample_page_results, page_nums)

        # pdf_locations should be removed (not needed downstream)
        for ad in all_ads:
            assert "pdf_locations" not in ad
        for sb in all_sbs:
            assert "pdf_locations" not in sb

        # extraction_metadata must be preserved for the auditor in AggregateResults
        for ad in all_ads:
            assert "extraction_metadata" in ad
            assert "llm_confidence" in ad["extraction_metadata"]
        for sb in all_sbs:
            assert "extraction_metadata" in sb
            assert "llm_confidence" in sb["extraction_metadata"]

    def test_flatten_missing_page_warning(
        self,
        sample_page_results: dict[int, PageExtractionResult],
    ) -> None:
        """Test missing page logs warning but continues."""
        task = ProcessDocumentTask()
        # Include page 3 which doesn't exist in results
        page_nums = [1, 2, 3]

        all_ads, all_sbs, _insp, _comp, _oth = task._flatten_results(sample_page_results, page_nums)

        # Should still have results from pages 1 and 2
        assert len(all_ads) == 1
        assert len(all_sbs) == 1

    def test_flatten_empty_results(
        self,
    ) -> None:
        """Test flattening empty results."""
        task = ProcessDocumentTask()
        empty_results = {
            1: PageExtractionResult(page_num=1),
        }

        all_ads, all_sbs, all_insp, all_comp, all_oth = task._flatten_results(empty_results, [1])

        assert all_ads == []
        assert all_sbs == []
        assert all_insp == []
        assert all_comp == []
        assert all_oth == []

    def test_flatten_adds_source_page_number(
        self,
        sample_page_results: dict[int, PageExtractionResult],
    ) -> None:
        """Test source_page_number is added for sorting."""
        task = ProcessDocumentTask()
        page_nums = [1, 2]

        all_ads, all_sbs, _insp, _comp, _oth = task._flatten_results(sample_page_results, page_nums)

        # source_page_number should be added
        assert all_ads[0]["source_page_number"] == 1
        assert all_sbs[0]["source_page_number"] == 2


@pytest.mark.usefixtures("mock_bedrock_settings", "mock_load_extraction_profile")
class TestLoadTextractCache:
    """Tests for _load_textract_cache guardrails."""

    def test_load_textract_cache_missing_blocks_raises(self) -> None:
        """Missing Blocks in cache should raise ValueError."""
        task = ProcessDocumentTask()
        processor = MagicMock()
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {"Body": BytesIO(b"{}")}

        with patch.object(task, "get_s3_client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match="Textract cache missing Blocks"):
                task._load_textract_cache(processor, "s3://bucket/cache.json")

    def test_load_textract_cache_no_page_blocks_raises(self) -> None:
        """Blocks without pages should raise ValueError."""
        task = ProcessDocumentTask()
        processor = MagicMock()
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {"Body": BytesIO(b'{"Blocks": [{"BlockType": "LINE"}]}')}

        with patch.object(task, "get_s3_client", return_value=mock_s3):  # noqa: SIM117
            with patch("src.tasks.process_document.index_blocks_by_page", return_value={}):
                with pytest.raises(ValueError, match="Textract cache contained no page blocks"):
                    task._load_textract_cache(processor, "s3://bucket/cache.json")


@pytest.mark.usefixtures("mock_bedrock_settings", "mock_load_extraction_profile")
class TestExecute:
    """Tests for execute method."""

    def test_execute_success(
        self,
        sample_pdf_bytes: bytes,
        sample_page_results: dict[int, PageExtractionResult],
    ) -> None:
        """Test successful execution flow."""
        task = ProcessDocumentTask()

        # Mock S3 download
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: sample_pdf_bytes)}
        mock_s3.put_object.return_value = {}

        with patch.object(task, "get_s3_client", return_value=mock_s3):
            # Mock processor - return only page 1 results since sample_pdf_bytes is 1-page PDF
            mock_processor = MagicMock()
            page1_result = sample_page_results[1]
            mock_processor.process_pages.return_value = {1: page1_result}

            with patch.object(task, "_create_processor", return_value=mock_processor):
                result = task.execute(
                    {
                        "pdf_s3_uri": "s3://bucket/test.pdf",
                        "output_s3_uri": "s3://bucket/cached-results/batches/batch_0001_0001.json",
                        "page_numbers": [1],
                        "batch_id": "batch_0001_0001",
                    }
                )

        assert result["status"] == "success"
        assert result["pages_processed"] == 1
        assert result["total_ads"] == 1
        assert result["total_sbs"] == 0  # Page 1 has no SBs in fixture
        assert result["total_inspections"] == 0
        assert result["total_components"] == 0
        assert result["total_others"] == 0

    def test_execute_failure_returns_error(
        self,
    ) -> None:
        """Test execute returns error on failure."""
        task = ProcessDocumentTask()

        # Mock S3 to raise exception
        mock_s3 = MagicMock()
        mock_s3.get_object.side_effect = Exception("S3 error")

        with patch.object(task, "get_s3_client", return_value=mock_s3):
            result = task.execute(
                {
                    "pdf_s3_uri": "s3://bucket/test.pdf",
                    "output_s3_uri": "s3://bucket/cached-results/batches/batch_0001_0001.json",
                    "page_numbers": [1],
                    "batch_id": "batch_0001_0001",
                }
            )

        assert result["status"] == "failed"
        assert "S3 error" in result["error"]

    def test_execute_parallel_mode_with_page_numbers(
        self,
        sample_pdf_bytes: bytes,
        sample_page_results: dict[int, PageExtractionResult],
    ) -> None:
        """Test execution in parallel mode with explicit page_numbers."""
        task = ProcessDocumentTask()

        # Mock S3
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: sample_pdf_bytes)}
        mock_s3.put_object.return_value = {}

        with patch.object(task, "get_s3_client", return_value=mock_s3):
            mock_processor = MagicMock()
            page1_result = sample_page_results[1]
            mock_processor.process_pages.return_value = {1: page1_result}

            with patch.object(task, "_create_processor", return_value=mock_processor):
                result = task.execute(
                    {
                        "pdf_s3_uri": "s3://bucket/test.pdf",
                        "output_s3_uri": "s3://bucket/cached-results/batches/batch_0001_0001.json",
                        "page_numbers": [1],
                        "batch_id": "batch_0001_0001",
                    }
                )

        assert result["status"] == "success"
        assert result["pages_processed"] == 1

        # Verify S3 put was called with exact URI (not constructed from prefix)
        put_call = mock_s3.put_object.call_args
        assert put_call.kwargs["Bucket"] == "bucket"
        assert put_call.kwargs["Key"] == "cached-results/batches/batch_0001_0001.json"

        # Verify page_coverage is in the output
        output_body = json.loads(put_call.kwargs["Body"])
        assert "page_coverage" in output_body
        assert output_body["page_coverage"]["pages_processed"] == [1]
        assert output_body["batch_id"] == "batch_0001_0001"

    def test_execute_parallel_mode_validates_page_bounds(
        self,
        sample_pdf_bytes: bytes,
    ) -> None:
        """Test that invalid page numbers raise a clear error."""
        task = ProcessDocumentTask()

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: sample_pdf_bytes)}

        with patch.object(task, "get_s3_client", return_value=mock_s3):
            result = task.execute(
                {
                    "pdf_s3_uri": "s3://bucket/test.pdf",
                    "output_s3_uri": "s3://bucket/cached-results/batch.json",
                    "page_numbers": [1, 50, 100],  # sample_pdf_bytes is 1 page
                    "batch_id": "batch_test",
                }
            )

        assert result["status"] == "failed"
        assert "Invalid page numbers" in result["error"]
        assert "50" in result["error"]
        assert "100" in result["error"]

    def test_execute_parallel_mode_validates_page_bounds_zero(
        self,
        sample_pdf_bytes: bytes,
    ) -> None:
        """Test that page number 0 is rejected (pages are 1-indexed)."""
        task = ProcessDocumentTask()

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: sample_pdf_bytes)}

        with patch.object(task, "get_s3_client", return_value=mock_s3):
            result = task.execute(
                {
                    "pdf_s3_uri": "s3://bucket/test.pdf",
                    "output_s3_uri": "s3://bucket/cached-results/batch.json",
                    "page_numbers": [0, 1],
                    "batch_id": "batch_test",
                }
            )

        assert result["status"] == "failed"
        assert "Invalid page numbers" in result["error"]
        assert "0" in result["error"]


@pytest.mark.usefixtures("mock_bedrock_settings", "mock_load_extraction_profile")
class TestUploadResults:
    """Tests for _upload_results method."""

    def test_upload_results_parallel_mode(self) -> None:
        """Test uploading results in parallel mode with output_s3_uri."""
        task = ProcessDocumentTask()
        mock_s3 = MagicMock()

        with patch.object(task, "get_s3_client", return_value=mock_s3):
            result_uri = task._upload_results(
                all_ads=[{"ad_number": "2022-01-01"}],
                all_sbs=[{"sb_number": "SB-001"}],
                all_inspections=[],
                all_components=[],
                all_others=[],
                page_nums=[1, 2, 3, 4, 5],
                pages_with_results={1, 2, 3, 4, 5},
                output_s3_uri="s3://bucket/cached-results/batches/batch_0001_0005.json",
                batch_id="batch_0001_0005",
            )

        assert result_uri == "s3://bucket/cached-results/batches/batch_0001_0005.json"

        # Verify page_coverage is included in parallel mode
        put_call = mock_s3.put_object.call_args
        output_body = json.loads(put_call.kwargs["Body"])
        assert "page_coverage" in output_body
        assert output_body["page_coverage"]["pages_requested"] == [1, 2, 3, 4, 5]
        assert output_body["page_coverage"]["pages_processed"] == [1, 2, 3, 4, 5]
        assert output_body["page_coverage"]["total_pages_in_batch"] == 5
        assert output_body["batch_id"] == "batch_0001_0005"

        # Verify new record type arrays are present
        assert output_body["inspections"] == []
        assert output_body["components"] == []
        assert output_body["others"] == []

    def test_upload_results_parallel_mode_pages_processed_from_results(self) -> None:
        """Test that pages_processed is derived from pages_with_results."""
        task = ProcessDocumentTask()
        mock_s3 = MagicMock()

        with patch.object(task, "get_s3_client", return_value=mock_s3):
            task._upload_results(
                all_ads=[],
                all_sbs=[],
                all_inspections=[],
                all_components=[],
                all_others=[],
                page_nums=[1, 2, 3, 4, 5],
                pages_with_results={1, 2, 3, 4, 5},
                output_s3_uri="s3://bucket/cached-results/batches/batch.json",
                batch_id="batch_0001_0005",
            )

        put_call = mock_s3.put_object.call_args
        output_body = json.loads(put_call.kwargs["Body"])

        assert output_body["page_coverage"]["pages_requested"] == [1, 2, 3, 4, 5]
        assert output_body["page_coverage"]["pages_processed"] == [1, 2, 3, 4, 5]

    def test_upload_results_no_output_location_raises(self) -> None:
        """Test that missing output_s3_uri raises error."""
        task = ProcessDocumentTask()
        mock_s3 = MagicMock()

        with patch.object(task, "get_s3_client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match="output_s3_uri must be provided"):
                task._upload_results(
                    all_ads=[],
                    all_sbs=[],
                    all_inspections=[],
                    all_components=[],
                    all_others=[],
                    page_nums=[1],
                )

    def test_execute_parallel_mode_fails_on_missing_pages(
        self,
        sample_pdf_bytes: bytes,
        sample_page_results: dict[int, PageExtractionResult],
    ) -> None:
        """Test that missing pages FAIL the batch to trigger Map retries."""
        task = ProcessDocumentTask()

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = {"Body": MagicMock(read=lambda: sample_pdf_bytes)}
        mock_s3.put_object.return_value = {}

        with patch.object(task, "get_s3_client", return_value=mock_s3):
            mock_page_bytes = {
                1: b"page1",
                2: b"page2",
                3: b"page3",
                4: b"page4",
                5: b"page5",
            }
            with patch.object(task, "_extract_page_bytes", return_value=mock_page_bytes):
                mock_reader = MagicMock()
                mock_reader.pages = [MagicMock() for _ in range(5)]
                mock_processor = MagicMock()
                # Page 3 is missing from results
                mock_processor.process_pages.return_value = {
                    1: sample_page_results[1],
                    2: sample_page_results[1],
                    4: sample_page_results[1],
                    5: sample_page_results[1],
                }

                with (
                    patch("src.tasks.process_document.PdfReader", return_value=mock_reader),
                    patch.object(task, "_create_processor", return_value=mock_processor),
                ):
                    result = task.execute(
                        {
                            "pdf_s3_uri": "s3://bucket/test.pdf",
                            "output_s3_uri": "s3://bucket/cached-results/batches/batch_0001_0005.json",
                            "page_numbers": [1, 2, 3, 4, 5],
                            "batch_id": "batch_0001_0005",
                        }
                    )

        assert result["status"] == "failed"
        assert "3" in result["error"]
        assert "did not produce results" in result["error"]
        mock_s3.put_object.assert_not_called()
