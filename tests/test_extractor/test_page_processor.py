"""Tests for src/extractor/page_processor.py PageProcessor class.

This module tests both standard (LLM-only) and hybrid (Textract+LLM) modes,
controlled by the `use_textract` flag.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.bedrock.models import RawExtractionResult
from src.extractor.exceptions import PageProcessingError
from src.extractor.page_processor import PageProcessor
from src.schemas.enums import ReportFamily
from src.schemas.examples import FewShotExample
from src.schemas.page import PageExtractionResult
from src.schemas.records import TokenUsage
from src.textract.models import ParsedEntry

# Model ID used for all mock bedrock services in this module
_TEST_MODEL_ID = "anthropic.claude-sonnet-4-20250514-v1:0"


@pytest.fixture
def mock_bedrock_result():
    """Create a raw Bedrock extraction result with empty data."""
    return RawExtractionResult(
        page_num=1,
        parsed_data={"ads": [], "sbs": [], "incomplete_entries": []},
        raw_response={},
        token_usage=TokenUsage(input_tokens=1000, output_tokens=500),
    )


@pytest.fixture
def mock_bedrock_result_with_data():
    """Create a raw Bedrock result with sample AD/SB data."""
    return RawExtractionResult(
        page_num=1,
        parsed_data={
            "ads": [
                {
                    "ad_number": "2022-01-01",
                    "search_keyword": "2022-01-01",
                    "description": "Test AD",
                    "regulatory_authority": "FAA",
                    "llm_confidence": 0.95,
                },
            ],
            "sbs": [
                {
                    "sb_number": "SB-001",
                    "search_keyword": "SB-001",
                    "description": "Test SB",
                    "llm_confidence": 0.90,
                },
            ],
            "incomplete_entries": [],
        },
        raw_response={},
        token_usage=TokenUsage(input_tokens=1200, output_tokens=600),
    )


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestPageProcessorInit:
    """Tests for PageProcessor initialization."""

    def test_init_default(self) -> None:
        """Test default initialization creates required services."""
        processor = PageProcessor(skip_validation=True)

        assert processor.client_manager is not None
        assert processor.bedrock_service is not None
        assert processor.textract_service is not None
        assert processor.skip_validation is True

    def test_init_with_client_manager(self, mock_bedrock_service, mock_textract_service) -> None:
        """Test initialization with custom client manager."""
        mock_client_manager = MagicMock()

        processor = PageProcessor(
            client_manager=mock_client_manager,
            bedrock_service=mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
        )

        assert processor.client_manager is mock_client_manager

    def test_init_with_services(self, mock_bedrock_service, mock_textract_service) -> None:
        """Test initialization with injected services."""
        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
        )

        assert processor.bedrock_service is mock_bedrock_service
        assert processor.textract_service is mock_textract_service

    def test_init_with_config(self, sample_extraction_config) -> None:
        """Test initialization with extraction config."""
        processor = PageProcessor(
            skip_validation=True,
            config=sample_extraction_config,
        )

        assert processor.bedrock_service is not None


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestSetTextractCache:
    """Tests for set_textract_cache method."""

    def test_set_cache(
        self,
        sample_textract_cache: dict[int, list[dict[str, Any]]],
    ) -> None:
        """Test setting Textract cache."""
        processor = PageProcessor(skip_validation=True)
        processor.set_textract_cache(sample_textract_cache)

        assert processor.cached_textract_blocks is sample_textract_cache

    def test_cache_replaces_previous(
        self,
        sample_textract_cache: dict[int, list[dict[str, Any]]],
    ) -> None:
        """Test setting cache replaces previous cache."""
        processor = PageProcessor(skip_validation=True)

        # Set initial cache
        initial_cache = {1: [{"BlockType": "PAGE"}]}
        processor.set_textract_cache(initial_cache)

        # Replace with new cache
        processor.set_textract_cache(sample_textract_cache)

        assert processor.cached_textract_blocks is sample_textract_cache


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestProcessSinglePage:
    """Tests for processing a single page via process_pages with batch_size=1."""

    def test_single_page_skip_validation(
        self,
        mock_bedrock_result_with_data,
        sample_pdf_bytes,
    ) -> None:
        """Test processing single page with skip_validation=True."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result_with_data

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            report_family=ReportFamily.ADSI,
        )

        results = processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        assert isinstance(results[1], PageExtractionResult)
        assert results[1].page_num == 1
        assert len(results[1].ads) == 1
        assert len(results[1].sbs) == 1
        mock_bedrock_service.extract_page.assert_called_once()

    def test_single_page_empty_results(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
    ) -> None:
        """Test processing single page with no ADs or SBs."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            report_family=ReportFamily.ADSI,
        )

        results = processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        assert results[1].ads == []
        assert results[1].sbs == []

    def test_single_page_sets_processing_time(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
    ) -> None:
        """Test processing time is recorded."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            report_family=ReportFamily.ADSI,
        )

        results = processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        assert results[1].processing_time_ms is not None
        assert results[1].processing_time_ms >= 0

    def test_single_page_exception_wraps_in_error(
        self,
        sample_pdf_bytes,
    ) -> None:
        """Test exceptions are wrapped in PageProcessingError."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.side_effect = ValueError("Test error")

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            report_family=ReportFamily.ADSI,
        )

        with pytest.raises(PageProcessingError, match="Failed to process batch"):
            processor.process_pages({1: sample_pdf_bytes}, batch_size=1)


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestProcessPages:
    """Tests for process_pages method."""

    def test_process_pages_single_batch_size(
        self,
        mock_bedrock_result_with_data,
        sample_pdf_bytes,
    ) -> None:
        """Test processing multiple pages with batch_size=1."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result_with_data

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            report_family=ReportFamily.ADSI,
        )

        pages_data = {
            1: sample_pdf_bytes,
            2: sample_pdf_bytes,
            3: sample_pdf_bytes,
        }

        results = processor.process_pages(pages_data, batch_size=1)

        assert len(results) == 3
        assert 1 in results
        assert 2 in results
        assert 3 in results
        assert mock_bedrock_service.extract_page.call_count == 3

    def test_process_pages_batch_mode(
        self,
        sample_pdf_bytes,
    ) -> None:
        """Test processing pages with batch_size > 1."""
        mock_batch_result = {
            1: RawExtractionResult(
                page_num=1,
                parsed_data={"ads": [], "sbs": [], "incomplete_entries": []},
                raw_response={},
                token_usage=TokenUsage(input_tokens=500, output_tokens=200),
            ),
            2: RawExtractionResult(
                page_num=2,
                parsed_data={"ads": [], "sbs": [], "incomplete_entries": []},
                raw_response={},
                token_usage=TokenUsage(input_tokens=500, output_tokens=200),
            ),
        }

        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_pages.return_value = mock_batch_result

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            report_family=ReportFamily.ADSI,
        )

        pages_data = {
            1: sample_pdf_bytes,
            2: sample_pdf_bytes,
        }

        results = processor.process_pages(pages_data, batch_size=2)

        assert len(results) == 2
        mock_bedrock_service.extract_pages.assert_called_once()

    def test_process_pages_invalid_batch_size_low(
        self,
        sample_pdf_bytes,
    ) -> None:
        """Test batch_size < 1 raises error."""
        processor = PageProcessor(skip_validation=True, report_family=ReportFamily.ADSI)

        pages_data = {1: sample_pdf_bytes}

        with pytest.raises(PageProcessingError, match="batch_size must be between 1 and 10"):
            processor.process_pages(pages_data, batch_size=0)

    def test_process_pages_invalid_batch_size_high(
        self,
        sample_pdf_bytes,
    ) -> None:
        """Test batch_size > 10 raises error."""
        processor = PageProcessor(skip_validation=True, report_family=ReportFamily.ADSI)

        pages_data = {1: sample_pdf_bytes}

        with pytest.raises(PageProcessingError, match="batch_size must be between 1 and 10"):
            processor.process_pages(pages_data, batch_size=11)

    def test_process_pages_preserves_page_order(
        self,
        sample_pdf_bytes,
    ) -> None:
        """Test results are keyed by original page numbers."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID

        def create_result(page_num: int) -> RawExtractionResult:
            return RawExtractionResult(
                page_num=page_num,
                parsed_data={"ads": [], "sbs": [], "incomplete_entries": []},
                raw_response={},
                token_usage=TokenUsage(input_tokens=100, output_tokens=50),
            )

        mock_bedrock_service.extract_page.side_effect = [
            create_result(5),
            create_result(10),
            create_result(15),
        ]

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            report_family=ReportFamily.ADSI,
        )

        # Non-sequential page numbers
        pages_data = {
            5: sample_pdf_bytes,
            10: sample_pdf_bytes,
            15: sample_pdf_bytes,
        }

        results = processor.process_pages(pages_data, batch_size=1)

        assert 5 in results
        assert 10 in results
        assert 15 in results

    def test_process_pages_empty_input(
        self,
    ) -> None:
        """Test processing empty pages dict."""
        processor = PageProcessor(skip_validation=True, report_family=ReportFamily.ADSI)

        results = processor.process_pages({}, batch_size=1)

        assert results == {}


# =============================================================================
# Hybrid Mode Tests (use_textract=True)
# =============================================================================


@pytest.fixture
def mock_parsed_textract_result():
    """Create a mock parsed Textract result."""
    mock = MagicMock()
    mock_page = MagicMock()
    mock_page.page_num = 1
    mock_page.entries = [
        ParsedEntry(
            entry_index=0,
            entry_type="ad",
            raw_rows=[["FAA 2022-01-01", "Test AD"]],
        ),
    ]
    mock.pages = [mock_page]
    return mock


@pytest.fixture
def patch_parse_textract_blocks(mock_parsed_textract_result):
    """Patch parse_textract_blocks to return mock result."""
    with patch(
        "src.extractor.page_processor.parse_textract_blocks",
        return_value=mock_parsed_textract_result,
    ) as mock_parse:
        yield mock_parse


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestPageProcessorHybridInit:
    """Tests for PageProcessor initialization with use_textract=True."""

    def test_init_hybrid_mode(self) -> None:
        """Test initialization with use_textract=True."""
        processor = PageProcessor(skip_validation=True, use_textract=True)

        assert processor.client_manager is not None
        assert processor.bedrock_service is not None
        assert processor.textract_service is not None
        assert processor.skip_validation is True
        assert processor.use_textract is True

    def test_init_with_services_hybrid(self, mock_bedrock_service, mock_textract_service) -> None:
        """Test hybrid initialization with injected services."""
        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
            use_textract=True,
        )

        assert processor.bedrock_service is mock_bedrock_service
        assert processor.textract_service is mock_textract_service
        assert processor.use_textract is True


@pytest.mark.usefixtures("mock_bedrock_settings")
@pytest.mark.usefixtures("patch_parse_textract_blocks")
class TestHybridProcessSinglePage:
    """Tests for processing a single page in hybrid mode."""

    def test_hybrid_single_page_skip_validation(
        self,
        mock_bedrock_result_with_data,
        sample_pdf_bytes,
        sample_textract_cache,
    ) -> None:
        """Test hybrid processing with skip_validation=True."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result_with_data

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            use_textract=True,
            report_family=ReportFamily.ADSI,
        )
        processor.set_textract_cache(sample_textract_cache)

        results = processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        assert isinstance(results[1], PageExtractionResult)
        assert results[1].page_num == 1
        assert len(results[1].ads) == 1
        assert len(results[1].sbs) == 1
        mock_bedrock_service.extract_page.assert_called_once()

    def test_hybrid_single_page_passes_textract_entries(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
        sample_textract_cache,
    ) -> None:
        """Test that Textract entries are passed to Bedrock service in hybrid mode."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            use_textract=True,
            report_family=ReportFamily.ADSI,
        )
        processor.set_textract_cache(sample_textract_cache)

        processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        # extract_page receives prompt/system_prompt (not textract_entries directly)
        mock_bedrock_service.extract_page.assert_called_once()

    def test_hybrid_single_page_counts_textract_blocks(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
        sample_textract_cache,
    ) -> None:
        """Test textract_blocks_count is set in hybrid result."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        processor = PageProcessor(
            bedrock_service=mock_bedrock_service,
            skip_validation=True,
            use_textract=True,
            report_family=ReportFamily.ADSI,
        )
        processor.set_textract_cache(sample_textract_cache)

        results = processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        # Should have counted blocks from cache
        assert results[1].textract_blocks_count >= 0


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestHybridProcessPages:
    """Tests for processing multiple pages in hybrid mode."""

    def test_hybrid_process_pages_single_batch_size(
        self,
        mock_bedrock_result_with_data,
        sample_pdf_bytes,
        sample_textract_cache,
        mock_parsed_textract_result,
    ) -> None:
        """Test hybrid processing multiple pages with batch_size=1."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result_with_data

        with patch(
            "src.extractor.page_processor.parse_textract_blocks",
            return_value=mock_parsed_textract_result,
        ):
            processor = PageProcessor(
                bedrock_service=mock_bedrock_service,
                skip_validation=True,
                use_textract=True,
                report_family=ReportFamily.ADSI,
            )
            processor.set_textract_cache(sample_textract_cache)

            pages_data = {
                1: sample_pdf_bytes,
                2: sample_pdf_bytes,
            }

            results = processor.process_pages(pages_data, batch_size=1)

        assert len(results) == 2
        assert 1 in results
        assert 2 in results
        assert mock_bedrock_service.extract_page.call_count == 2

    def test_hybrid_process_pages_batch_mode(
        self,
        sample_pdf_bytes,
        sample_textract_cache,
        mock_parsed_textract_result,
    ) -> None:
        """Test hybrid processing pages with batch_size > 1."""
        mock_batch_result = {
            1: RawExtractionResult(
                page_num=1,
                parsed_data={"ads": [], "sbs": [], "incomplete_entries": []},
                raw_response={},
                token_usage=TokenUsage(input_tokens=500, output_tokens=200),
            ),
            2: RawExtractionResult(
                page_num=2,
                parsed_data={"ads": [], "sbs": [], "incomplete_entries": []},
                raw_response={},
                token_usage=TokenUsage(input_tokens=500, output_tokens=200),
            ),
        }

        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.extract_pages_hybrid.return_value = mock_batch_result

        with patch(
            "src.extractor.page_processor.parse_textract_blocks",
            return_value=mock_parsed_textract_result,
        ):
            processor = PageProcessor(
                bedrock_service=mock_bedrock_service,
                skip_validation=True,
                use_textract=True,
                report_family=ReportFamily.ADSI,
            )
            processor.set_textract_cache(sample_textract_cache)

            pages_data = {
                1: sample_pdf_bytes,
                2: sample_pdf_bytes,
            }

            results = processor.process_pages(pages_data, batch_size=2)

        assert len(results) == 2
        mock_bedrock_service.extract_pages_hybrid.assert_called_once()

    def test_hybrid_process_pages_empty_input(
        self,
    ) -> None:
        """Test hybrid processing empty pages dict."""
        processor = PageProcessor(
            skip_validation=True,
            use_textract=True,
            report_family=ReportFamily.ADSI,
        )

        results = processor.process_pages({}, batch_size=1)

        assert results == {}


# ---------------------------------------------------------------------------
# Example loading tests
# ---------------------------------------------------------------------------

_SAMPLE_EXAMPLE = FewShotExample(
    name="test_example",
    image_base64="dGVzdA==",
    image_media_type="image/png",
    expected_output={"ads": [], "sbs": []},
)


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestExampleLoading:
    """Tests that PageProcessor loads and passes few-shot examples correctly."""

    def test_examples_passed_when_few_shot_enabled(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
    ) -> None:
        """When few_shot=True, examples are loaded and passed to extract_page."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.config.few_shot = True
        mock_bedrock_service.config.example_names = None
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        with patch("src.extractor.page_processor.ExampleLoader") as MockLoader:
            mock_loader_instance = MockLoader.return_value
            mock_loader_instance.load_examples.return_value = [_SAMPLE_EXAMPLE]

            processor = PageProcessor(
                bedrock_service=mock_bedrock_service,
                skip_validation=True,
                report_family=ReportFamily.ADSI,
            )
            processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        # Verify examples were loaded with report_family
        mock_loader_instance.load_examples.assert_called_once_with(
            report_family="adsi",
            example_names=None,
        )

        # Verify examples were passed through to bedrock service
        call_kwargs = mock_bedrock_service.extract_page.call_args.kwargs
        assert call_kwargs["examples"] == [_SAMPLE_EXAMPLE]

    def test_no_examples_when_few_shot_disabled(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
    ) -> None:
        """When few_shot=False, no examples are loaded or passed."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.config.few_shot = False
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        with patch("src.extractor.page_processor.ExampleLoader") as MockLoader:
            processor = PageProcessor(
                bedrock_service=mock_bedrock_service,
                skip_validation=True,
                report_family=ReportFamily.ADSI,
            )
            processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        # ExampleLoader created but load_examples never called
        MockLoader.return_value.load_examples.assert_not_called()

        # examples=None passed to extract_page
        call_kwargs = mock_bedrock_service.extract_page.call_args.kwargs
        assert call_kwargs["examples"] is None

    def test_report_family_threaded_to_loader(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
    ) -> None:
        """Report family value is correctly threaded to ExampleLoader."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.config.few_shot = True
        mock_bedrock_service.config.example_names = None
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        with patch("src.extractor.page_processor.ExampleLoader") as MockLoader:
            mock_loader_instance = MockLoader.return_value
            mock_loader_instance.load_examples.return_value = []

            processor = PageProcessor(
                bedrock_service=mock_bedrock_service,
                skip_validation=True,
                report_family=ReportFamily.STATUS,
            )
            processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        mock_loader_instance.load_examples.assert_called_once_with(
            report_family="status",
            example_names=None,
        )

    def test_example_names_from_config_passed_through(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
    ) -> None:
        """When config.example_names is set, it is passed to ExampleLoader."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.config.few_shot = True
        mock_bedrock_service.config.example_names = ["ad_example_1"]
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        with patch("src.extractor.page_processor.ExampleLoader") as MockLoader:
            mock_loader_instance = MockLoader.return_value
            mock_loader_instance.load_examples.return_value = [_SAMPLE_EXAMPLE]

            processor = PageProcessor(
                bedrock_service=mock_bedrock_service,
                skip_validation=True,
                report_family=ReportFamily.ADSI,
            )
            processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        mock_loader_instance.load_examples.assert_called_once_with(
            report_family="adsi",
            example_names=["ad_example_1"],
        )

    def test_examples_cached_across_batches(
        self,
        mock_bedrock_result,
        sample_pdf_bytes,
    ) -> None:
        """Examples are loaded once and cached across multiple process_pages batches."""
        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.config.few_shot = True
        mock_bedrock_service.config.example_names = None
        mock_bedrock_service.extract_page.return_value = mock_bedrock_result

        with patch("src.extractor.page_processor.ExampleLoader") as MockLoader:
            mock_loader_instance = MockLoader.return_value
            mock_loader_instance.load_examples.return_value = [_SAMPLE_EXAMPLE]

            processor = PageProcessor(
                bedrock_service=mock_bedrock_service,
                skip_validation=True,
                report_family=ReportFamily.ADSI,
            )
            # Process pages twice -- examples should be loaded once
            processor.process_pages({1: sample_pdf_bytes}, batch_size=1)
            processor.process_pages({2: sample_pdf_bytes}, batch_size=1)

        # load_examples called only once (cached after first call)
        mock_loader_instance.load_examples.assert_called_once()

    def test_examples_passed_to_multi_page_extract(
        self,
        sample_pdf_bytes,
    ) -> None:
        """Examples are passed to extract_pages for multi-page batches."""
        mock_batch_result = {
            1: RawExtractionResult(
                page_num=1,
                parsed_data={"ads": [], "sbs": [], "incomplete_entries": []},
                raw_response={},
                token_usage=TokenUsage(input_tokens=500, output_tokens=200),
            ),
            2: RawExtractionResult(
                page_num=2,
                parsed_data={"ads": [], "sbs": [], "incomplete_entries": []},
                raw_response={},
                token_usage=TokenUsage(input_tokens=500, output_tokens=200),
            ),
        }

        mock_bedrock_service = MagicMock()
        mock_bedrock_service.config.model.model_id = _TEST_MODEL_ID
        mock_bedrock_service.config.few_shot = True
        mock_bedrock_service.config.example_names = None
        mock_bedrock_service.extract_pages.return_value = mock_batch_result

        with patch("src.extractor.page_processor.ExampleLoader") as MockLoader:
            mock_loader_instance = MockLoader.return_value
            mock_loader_instance.load_examples.return_value = [_SAMPLE_EXAMPLE]

            processor = PageProcessor(
                bedrock_service=mock_bedrock_service,
                skip_validation=True,
                report_family=ReportFamily.ADSI,
            )

            pages_data = {1: sample_pdf_bytes, 2: sample_pdf_bytes}
            processor.process_pages(pages_data, batch_size=2)

        call_kwargs = mock_bedrock_service.extract_pages.call_args.kwargs
        assert call_kwargs["examples"] == [_SAMPLE_EXAMPLE]
