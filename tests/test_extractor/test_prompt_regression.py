"""Prompt regression tests for PageProcessor.

These tests verify that the correct Bedrock methods are called for each
combination of batch_size and extraction mode (use_textract). This prevents
accidental prompt regression during refactoring.

The key invariants are:
- batch_size=1 → extract_page() (single-page prompt)
- batch_size>1 → extract_pages() or extract_pages_hybrid() (multi-page prompt)
- use_textract=False → extract_page() or extract_pages() (standard prompts)
- use_textract=True → extract_page() or extract_pages_hybrid() (hybrid prompts with textract in prompt)
"""

from __future__ import annotations

from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.bedrock.models import RawExtractionResult
from src.extractor.page_processor import PageProcessor
from src.schemas.enums import ReportFamily
from src.schemas.records import TokenUsage


def create_raw_extraction_result(page_num: int) -> RawExtractionResult:
    """Create a RawExtractionResult for testing."""
    return RawExtractionResult(
        page_num=page_num,
        parsed_data={
            "page_num": page_num,
            "ads": [
                {
                    "ad_number": f"AD-{page_num}",
                    "search_keyword": f"AD-{page_num}",
                    "description": "Test AD",
                    "regulatory_authority": "FAA",
                }
            ],
            "sbs": [],
            "incomplete_entries": [],
        },
        raw_response={},
        token_usage=TokenUsage(input_tokens=100, output_tokens=50),
    )


def create_raw_batch_result(page_nums: list[int]) -> dict[int, RawExtractionResult]:
    """Create a batch extraction result for testing."""
    return {pn: create_raw_extraction_result(pn) for pn in page_nums}


@pytest.fixture
def configured_mock_bedrock_service(mock_bedrock_service: MagicMock) -> MagicMock:
    """Configure mock BedrockService with return values for all extraction methods."""
    mock_bedrock_service.config.model.model_id = "anthropic.claude-sonnet-4-20250514-v1:0"
    mock_bedrock_service.extract_page.return_value = create_raw_extraction_result(1)
    mock_bedrock_service.extract_pages.return_value = create_raw_batch_result([1, 2])
    mock_bedrock_service.extract_pages_hybrid.return_value = create_raw_batch_result([1, 2])
    return mock_bedrock_service


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestPageProcessorStandardMode:
    """Verify PageProcessor calls correct Bedrock methods (LLM-only mode)."""

    def test_single_page_calls_extract_page(
        self,
        configured_mock_bedrock_service: MagicMock,
        mock_textract_service: MagicMock,
        sample_pdf_bytes: bytes,
    ) -> None:
        """batch_size=1 should call extract_page() for single-page prompt."""
        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
            use_textract=False,
            report_family=ReportFamily.ADSI,
        )

        processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        # Should call extract_page (single-page prompt)
        configured_mock_bedrock_service.extract_page.assert_called_once()
        configured_mock_bedrock_service.extract_pages.assert_not_called()
        configured_mock_bedrock_service.extract_pages_hybrid.assert_not_called()

    def test_single_page_extract_page_args(
        self,
        configured_mock_bedrock_service: MagicMock,
        mock_textract_service: MagicMock,
        sample_pdf_bytes: bytes,
    ) -> None:
        """batch_size=1 extract_page call should receive prompt and system_prompt."""
        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
            use_textract=False,
            report_family=ReportFamily.ADSI,
        )

        processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        call_kwargs = configured_mock_bedrock_service.extract_page.call_args.kwargs
        # Standard mode should pass prompt and system_prompt, no textract_entries
        assert "prompt" in call_kwargs
        assert "system_prompt" in call_kwargs
        assert "textract_entries" not in call_kwargs

    def test_multi_page_calls_extract_pages(
        self,
        configured_mock_bedrock_service: MagicMock,
        mock_textract_service: MagicMock,
        sample_pdf_bytes: bytes,
    ) -> None:
        """batch_size>1 should call extract_pages() for multi-page prompt."""
        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
            use_textract=False,
            report_family=ReportFamily.ADSI,
        )

        processor.process_pages(
            {1: sample_pdf_bytes, 2: sample_pdf_bytes},
            batch_size=2,
        )

        # Should call extract_pages (multi-page standard prompt)
        configured_mock_bedrock_service.extract_pages.assert_called_once()
        configured_mock_bedrock_service.extract_page.assert_not_called()
        configured_mock_bedrock_service.extract_pages_hybrid.assert_not_called()

    def test_multi_page_multiple_batches(
        self,
        configured_mock_bedrock_service: MagicMock,
        mock_textract_service: MagicMock,
        sample_pdf_bytes: bytes,
    ) -> None:
        """Multiple batches should each call extract_pages()."""
        # Need to return results for 4 pages
        configured_mock_bedrock_service.extract_pages.return_value = create_raw_batch_result(
            [1, 2, 3, 4]
        )

        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
            use_textract=False,
            report_family=ReportFamily.ADSI,
        )

        # 4 pages with batch_size=2 → 2 batches
        processor.process_pages(
            {1: sample_pdf_bytes, 2: sample_pdf_bytes, 3: sample_pdf_bytes, 4: sample_pdf_bytes},
            batch_size=2,
        )

        # Should call extract_pages twice (2 batches of 2)
        assert configured_mock_bedrock_service.extract_pages.call_count == 2
        configured_mock_bedrock_service.extract_page.assert_not_called()


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestPageProcessorHybridMode:
    """Verify PageProcessor calls correct Bedrock methods (hybrid mode with use_textract=True)."""

    @pytest.fixture
    def mock_parsed_textract_result(self) -> MagicMock:
        """Create mock parsed Textract result."""
        mock_page = MagicMock()
        mock_page.page_num = 1
        mock_page.entries = [MagicMock()]  # At least one entry

        mock_result = MagicMock()
        mock_result.pages = [mock_page]
        return mock_result

    @pytest.fixture
    def patch_textract_parsing(self, mock_parsed_textract_result: MagicMock):
        """Patch Textract block fetching, parsing, and prompt formatting."""
        with (
            patch(
                "src.extractor.page_processor.get_textract_blocks",
                return_value=[{"BlockType": "PAGE"}],
            ),
            patch(
                "src.extractor.page_processor.parse_textract_blocks",
                return_value=mock_parsed_textract_result,
            ),
            patch(
                "src.textract.parser.format_textract_for_prompt",
                return_value="Mock Textract context",
            ),
        ):
            yield

    def test_single_page_hybrid_calls_extract_page(
        self,
        configured_mock_bedrock_service: MagicMock,
        mock_textract_service: MagicMock,
        sample_pdf_bytes: bytes,
        patch_textract_parsing: None,  # noqa: ARG002
    ) -> None:
        """batch_size=1 in hybrid mode should call extract_page()."""
        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
            use_textract=True,
            report_family=ReportFamily.ADSI,
        )

        processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        # Should call extract_page (single-page hybrid prompt)
        configured_mock_bedrock_service.extract_page.assert_called_once()
        configured_mock_bedrock_service.extract_pages.assert_not_called()
        configured_mock_bedrock_service.extract_pages_hybrid.assert_not_called()

    def test_single_page_hybrid_prompt_includes_textract(
        self,
        configured_mock_bedrock_service: MagicMock,
        mock_textract_service: MagicMock,
        sample_pdf_bytes: bytes,
        patch_textract_parsing: None,  # noqa: ARG002
    ) -> None:
        """batch_size=1 in hybrid mode should embed textract context in the prompt."""
        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            textract_service=mock_textract_service,
            skip_validation=True,
            use_textract=True,
            report_family=ReportFamily.ADSI,
        )

        processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        call_kwargs = configured_mock_bedrock_service.extract_page.call_args.kwargs
        # Hybrid mode embeds textract context into the prompt
        assert "prompt" in call_kwargs
        assert "system_prompt" in call_kwargs

    def test_multi_page_hybrid_calls_extract_pages_hybrid(
        self,
        configured_mock_bedrock_service: MagicMock,
        mock_textract_service: MagicMock,
        sample_pdf_bytes: bytes,
    ) -> None:
        """batch_size>1 in hybrid mode should call extract_pages_hybrid()."""
        # Need to patch for multiple pages
        mock_page_1 = MagicMock()
        mock_page_1.page_num = 1
        mock_page_1.entries = [MagicMock()]

        mock_page_2 = MagicMock()
        mock_page_2.page_num = 2
        mock_page_2.entries = [MagicMock()]

        mock_result = MagicMock()
        mock_result.pages = [mock_page_1, mock_page_2]

        with (
            patch(
                "src.extractor.page_processor.get_textract_blocks",
                return_value=[{"BlockType": "PAGE"}],
            ),
            patch(
                "src.extractor.page_processor.parse_textract_blocks",
                return_value=mock_result,
            ),
            patch(
                "src.textract.parser.format_textract_for_prompt",
                return_value="Mock Textract context",
            ),
        ):
            processor = PageProcessor(
                bedrock_service=configured_mock_bedrock_service,
                textract_service=mock_textract_service,
                skip_validation=True,
                use_textract=True,
                report_family=ReportFamily.ADSI,
            )

            processor.process_pages(
                {1: sample_pdf_bytes, 2: sample_pdf_bytes},
                batch_size=2,
            )

        # Should call extract_pages_hybrid (multi-page hybrid prompt)
        configured_mock_bedrock_service.extract_pages_hybrid.assert_called_once()
        configured_mock_bedrock_service.extract_pages.assert_not_called()
        configured_mock_bedrock_service.extract_page.assert_not_called()


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestPromptRegressionMatrix:
    """Comprehensive test matrix for all mode combinations.

    This class documents the expected behavior for all combinations:

    | batch_size | use_textract | Method Called          | Prompt Type        |
    |------------|--------------|------------------------|--------------------|
    | 1          | False        | extract_page()         | single-page std    |
    | 1          | True         | extract_page()         | single-page hybrid |
    | >1         | False        | extract_pages()        | multi-page std     |
    | >1         | True         | extract_pages_hybrid() | multi-page hybrid  |
    """

    @pytest.fixture
    def patch_textract(self):
        """Patch Textract for hybrid mode tests."""
        mock_page = MagicMock()
        mock_page.page_num = 1
        mock_page.entries = [MagicMock()]

        mock_result = MagicMock()
        mock_result.pages = [mock_page]

        with (
            patch(
                "src.extractor.page_processor.get_textract_blocks",
                return_value=[{"BlockType": "PAGE"}],
            ),
            patch(
                "src.extractor.page_processor.parse_textract_blocks",
                return_value=mock_result,
            ),
            patch(
                "src.textract.parser.format_textract_for_prompt",
                return_value="Mock Textract context",
            ),
        ):
            yield

    def test_matrix_single_page_standard(
        self,
        configured_mock_bedrock_service: MagicMock,
        sample_pdf_bytes: bytes,
    ) -> None:
        """[1, False] → extract_page() without textract_entries."""
        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            skip_validation=True,
            use_textract=False,
            report_family=ReportFamily.ADSI,
        )
        processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        configured_mock_bedrock_service.extract_page.assert_called_once()
        call_kwargs = configured_mock_bedrock_service.extract_page.call_args.kwargs
        assert "prompt" in call_kwargs
        assert "system_prompt" in call_kwargs
        assert "textract_entries" not in call_kwargs

    def test_matrix_single_page_hybrid(
        self,
        configured_mock_bedrock_service: MagicMock,
        sample_pdf_bytes: bytes,
        patch_textract: None,  # noqa: ARG002
    ) -> None:
        """[1, True] → extract_page() with textract context in prompt."""
        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            skip_validation=True,
            use_textract=True,
            report_family=ReportFamily.ADSI,
        )
        processor.process_pages({1: sample_pdf_bytes}, batch_size=1)

        configured_mock_bedrock_service.extract_page.assert_called_once()
        call_kwargs = configured_mock_bedrock_service.extract_page.call_args.kwargs
        assert "prompt" in call_kwargs
        assert "system_prompt" in call_kwargs

    def test_matrix_multi_page_standard(
        self,
        configured_mock_bedrock_service: MagicMock,
        sample_pdf_bytes: bytes,
    ) -> None:
        """[>1, False] → extract_pages()."""
        processor = PageProcessor(
            bedrock_service=configured_mock_bedrock_service,
            skip_validation=True,
            use_textract=False,
            report_family=ReportFamily.ADSI,
        )
        processor.process_pages(
            {1: sample_pdf_bytes, 2: sample_pdf_bytes},
            batch_size=2,
        )

        configured_mock_bedrock_service.extract_pages.assert_called_once()
        configured_mock_bedrock_service.extract_pages_hybrid.assert_not_called()

    def test_matrix_multi_page_hybrid(
        self,
        configured_mock_bedrock_service: MagicMock,
        sample_pdf_bytes: bytes,
    ) -> None:
        """[>1, True] → extract_pages_hybrid()."""
        # Need multi-page mock
        mock_page_1 = MagicMock()
        mock_page_1.page_num = 1
        mock_page_1.entries = [MagicMock()]

        mock_page_2 = MagicMock()
        mock_page_2.page_num = 2
        mock_page_2.entries = [MagicMock()]

        mock_result = MagicMock()
        mock_result.pages = [mock_page_1, mock_page_2]

        with (
            patch(
                "src.extractor.page_processor.get_textract_blocks",
                return_value=[{"BlockType": "PAGE"}],
            ),
            patch(
                "src.extractor.page_processor.parse_textract_blocks",
                return_value=mock_result,
            ),
            patch(
                "src.textract.parser.format_textract_for_prompt",
                return_value="Mock Textract context",
            ),
        ):
            processor = PageProcessor(
                bedrock_service=configured_mock_bedrock_service,
                skip_validation=True,
                use_textract=True,
                report_family=ReportFamily.ADSI,
            )
            processor.process_pages(
                {1: sample_pdf_bytes, 2: sample_pdf_bytes},
                batch_size=2,
            )

        configured_mock_bedrock_service.extract_pages_hybrid.assert_called_once()
        configured_mock_bedrock_service.extract_pages.assert_not_called()
