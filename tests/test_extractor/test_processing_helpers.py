"""Tests for src/extractor/processing_helpers.py utility functions.

After Phase 2, convert_ads/sbs_without_validation are removed.
Record conversion is now done by result_converter.py.
"""

from __future__ import annotations

import logging
from typing import Any
from unittest.mock import MagicMock

import pytest
from src.extractor.exceptions import PageProcessingError
from src.extractor.processing_helpers import fetch_textract_per_page
from src.extractor.processing_helpers import get_textract_blocks
from src.extractor.processing_helpers import map_operation_type
from src.textract.models import TextractOperationType


class TestMapOperationType:
    """Tests for map_operation_type function."""

    def test_map_detect_text(self) -> None:
        result = map_operation_type("detect_text")
        assert result == TextractOperationType.DETECT_TEXT

    def test_map_analyze_document(self) -> None:
        result = map_operation_type("analyze_document")
        assert result == TextractOperationType.ANALYZE_DOCUMENT

    def test_map_analyze_async(self) -> None:
        result = map_operation_type("analyze_async")
        assert result == TextractOperationType.ANALYZE_ASYNC

    def test_invalid_operation_type_raises(self) -> None:
        with pytest.raises(PageProcessingError, match="Invalid operation type"):
            map_operation_type("invalid_type")

    def test_case_sensitive(self) -> None:
        with pytest.raises(PageProcessingError):
            map_operation_type("DETECT_TEXT")


class TestGetTextractBlocks:
    """Tests for get_textract_blocks function."""

    def test_returns_from_cache_when_available(
        self,
        sample_textract_cache: dict[int, list[dict[str, Any]]],
    ) -> None:
        result = get_textract_blocks(
            cached_blocks=sample_textract_cache,
            pdf_bytes=b"dummy",
            page_num=1,
            client_manager=MagicMock(),
            textract_service=MagicMock(),
            settings=MagicMock(),
        )
        assert result == sample_textract_cache[1]

    def test_returns_from_cache_page_2(
        self,
        sample_textract_cache: dict[int, list[dict[str, Any]]],
    ) -> None:
        result = get_textract_blocks(
            cached_blocks=sample_textract_cache,
            pdf_bytes=b"dummy",
            page_num=2,
            client_manager=MagicMock(),
            textract_service=MagicMock(),
            settings=MagicMock(),
        )
        assert result == sample_textract_cache[2]

    def test_cache_miss_falls_through(
        self,
        sample_textract_cache: dict[int, list[dict[str, Any]]],
    ) -> None:
        mock_settings = MagicMock()
        mock_settings.textract_operation_type = "analyze_document"
        mock_settings.textract_features = "TABLES,FORMS"
        mock_settings.textract_input_bucket = "test-bucket"
        mock_settings.textract_output_bucket = "test-bucket"

        mock_client_manager = MagicMock()
        mock_s3 = MagicMock()
        mock_client_manager.get_client.return_value = mock_s3

        mock_textract_service = MagicMock()
        mock_result = MagicMock()
        mock_result.raw_response = {"Blocks": [{"BlockType": "PAGE"}]}
        mock_result.status = "SUCCEEDED"
        mock_textract_service.process_s3_pdf.return_value = mock_result

        result = get_textract_blocks(
            cached_blocks=sample_textract_cache,
            pdf_bytes=b"pdf content",
            page_num=99,
            client_manager=mock_client_manager,
            textract_service=mock_textract_service,
            settings=mock_settings,
        )
        mock_textract_service.process_s3_pdf.assert_called_once()
        assert result == [{"BlockType": "PAGE"}]

    def test_no_cache_fetches_per_page(self) -> None:
        mock_settings = MagicMock()
        mock_settings.textract_operation_type = "detect_text"
        mock_settings.textract_features = "TABLES"
        mock_settings.textract_input_bucket = "input-bucket"
        mock_settings.textract_output_bucket = "output-bucket"

        mock_client_manager = MagicMock()
        mock_s3 = MagicMock()
        mock_client_manager.get_client.return_value = mock_s3

        mock_textract_service = MagicMock()
        expected_blocks = [{"BlockType": "LINE", "Text": "test"}]
        mock_result = MagicMock()
        mock_result.raw_response = {"Blocks": expected_blocks}
        mock_result.status = "SUCCEEDED"
        mock_textract_service.process_s3_pdf.return_value = mock_result

        result = get_textract_blocks(
            cached_blocks=None,
            pdf_bytes=b"pdf content",
            page_num=1,
            client_manager=mock_client_manager,
            textract_service=mock_textract_service,
            settings=mock_settings,
        )

        assert result == expected_blocks
        mock_s3.put_object.assert_called_once()

    def test_operation_type_override(self) -> None:
        mock_settings = MagicMock()
        mock_settings.textract_operation_type = "detect_text"
        mock_settings.textract_features = "TABLES"
        mock_settings.textract_input_bucket = "bucket"
        mock_settings.textract_output_bucket = "bucket"

        mock_client_manager = MagicMock()
        mock_client_manager.get_client.return_value = MagicMock()

        mock_textract_service = MagicMock()
        mock_result = MagicMock()
        mock_result.raw_response = {"Blocks": []}
        mock_result.status = "SUCCEEDED"
        mock_textract_service.process_s3_pdf.return_value = mock_result

        get_textract_blocks(
            cached_blocks=None,
            pdf_bytes=b"pdf",
            page_num=1,
            client_manager=mock_client_manager,
            textract_service=mock_textract_service,
            settings=mock_settings,
            operation_type="analyze_document",
        )

        call_kwargs = mock_textract_service.process_s3_pdf.call_args.kwargs
        assert call_kwargs["operation_type"] == TextractOperationType.ANALYZE_DOCUMENT

    def test_features_override(self) -> None:
        mock_settings = MagicMock()
        mock_settings.textract_operation_type = "detect_text"
        mock_settings.textract_features = "TABLES"
        mock_settings.textract_input_bucket = "bucket"
        mock_settings.textract_output_bucket = "bucket"

        mock_client_manager = MagicMock()
        mock_client_manager.get_client.return_value = MagicMock()

        mock_textract_service = MagicMock()
        mock_result = MagicMock()
        mock_result.raw_response = {"Blocks": []}
        mock_result.status = "SUCCEEDED"
        mock_textract_service.process_s3_pdf.return_value = mock_result

        get_textract_blocks(
            cached_blocks=None,
            pdf_bytes=b"pdf",
            page_num=1,
            client_manager=mock_client_manager,
            textract_service=mock_textract_service,
            settings=mock_settings,
            features=["TABLES", "FORMS", "LAYOUT"],
        )

        call_kwargs = mock_textract_service.process_s3_pdf.call_args.kwargs
        assert call_kwargs["features"] == ["TABLES", "FORMS", "LAYOUT"]


class TestFetchTextractPerPage:
    """Tests for fetch_textract_per_page function."""

    def test_delete_failure_logs_warning_and_returns_blocks(self, caplog) -> None:
        mock_settings = MagicMock()
        mock_settings.textract_operation_type = "detect_text"
        mock_settings.textract_features = "TABLES"
        mock_settings.textract_input_bucket = "input-bucket"
        mock_settings.textract_output_bucket = "output-bucket"

        mock_client_manager = MagicMock()
        mock_s3 = MagicMock()
        mock_s3.delete_object.side_effect = Exception("delete failed")
        mock_client_manager.get_client.return_value = mock_s3

        mock_textract_service = MagicMock()
        expected_blocks = [{"BlockType": "LINE", "Text": "test"}]
        mock_result = MagicMock()
        mock_result.raw_response = {"Blocks": expected_blocks}
        mock_result.status = "SUCCEEDED"
        mock_textract_service.process_s3_pdf.return_value = mock_result

        caplog.set_level(logging.WARNING)
        blocks = fetch_textract_per_page(
            pdf_bytes=b"pdf",
            page_num=1,
            client_manager=mock_client_manager,
            textract_service=mock_textract_service,
            settings=mock_settings,
        )

        assert blocks == expected_blocks
        assert any(
            "Failed to delete temporary S3 file" in record.message for record in caplog.records
        )

    def test_textract_failure_raises_page_processing_error(self) -> None:
        mock_settings = MagicMock()
        mock_settings.textract_operation_type = "detect_text"
        mock_settings.textract_features = "TABLES"
        mock_settings.textract_input_bucket = "input-bucket"
        mock_settings.textract_output_bucket = "output-bucket"

        mock_client_manager = MagicMock()
        mock_s3 = MagicMock()
        mock_client_manager.get_client.return_value = mock_s3

        mock_textract_service = MagicMock()
        mock_textract_service.process_s3_pdf.side_effect = Exception("textract failed")

        with pytest.raises(PageProcessingError, match="Failed to get Textract blocks"):
            fetch_textract_per_page(
                pdf_bytes=b"pdf",
                page_num=1,
                client_manager=mock_client_manager,
                textract_service=mock_textract_service,
                settings=mock_settings,
            )
