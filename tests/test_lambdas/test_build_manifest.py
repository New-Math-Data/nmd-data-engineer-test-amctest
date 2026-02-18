"""Tests for build_manifest Lambda function.

Note: Full handler tests require pypdf to be installed.
These tests cover the helper functions and logic that doesn't require pypdf.
"""

from __future__ import annotations

import json
import sys
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.lambdas.build_manifest.handler import index_blocks_by_page
from tests.utils.s3_helpers import make_s3_body


class TestIndexBlocksByPage:
    """Tests for index_blocks_by_page helper."""

    def test_index_single_page(self) -> None:
        """Test indexing blocks from single page."""
        blocks = [
            {"BlockType": "LINE", "Page": 1, "Text": "Line 1"},
            {"BlockType": "LINE", "Page": 1, "Text": "Line 2"},
        ]

        result = index_blocks_by_page(blocks)

        assert 1 in result
        assert len(result[1]) == 2

    def test_index_multiple_pages(self) -> None:
        """Test indexing blocks from multiple pages."""
        blocks = [
            {"BlockType": "LINE", "Page": 1, "Text": "Page 1"},
            {"BlockType": "LINE", "Page": 2, "Text": "Page 2"},
            {"BlockType": "LINE", "Page": 3, "Text": "Page 3"},
        ]

        result = index_blocks_by_page(blocks)

        assert len(result) == 3
        assert 1 in result
        assert 2 in result
        assert 3 in result

    def test_index_blocks_without_page(self) -> None:
        """Test blocks without Page field are ignored."""
        blocks = [
            {"BlockType": "LINE", "Page": 1, "Text": "Has page"},
            {"BlockType": "LINE", "Text": "No page field"},
        ]

        result = index_blocks_by_page(blocks)

        assert len(result) == 1
        assert len(result[1]) == 1

    def test_index_empty_blocks(self) -> None:
        """Test empty blocks list returns empty dict."""
        result = index_blocks_by_page([])

        assert result == {}

    def test_blocks_grouped_correctly(self) -> None:
        """Test blocks are correctly grouped by page."""
        blocks = [
            {"BlockType": "LINE", "Page": 1, "Id": "a"},
            {"BlockType": "LINE", "Page": 2, "Id": "b"},
            {"BlockType": "LINE", "Page": 1, "Id": "c"},
            {"BlockType": "LINE", "Page": 2, "Id": "d"},
        ]

        result = index_blocks_by_page(blocks)

        assert len(result[1]) == 2
        assert len(result[2]) == 2
        # Check specific blocks are in correct pages
        page1_ids = [b["Id"] for b in result[1]]
        assert "a" in page1_ids
        assert "c" in page1_ids


class TestBuildManifestHandler:
    """Tests for build_manifest handler.

    Note: These tests mock pypdf to avoid the dependency.
    """

    @pytest.fixture
    def mock_pdf_reader(self) -> MagicMock:
        """Create mock PdfReader with configurable page count."""
        mock_reader = MagicMock()
        mock_reader.pages = [MagicMock() for _ in range(10)]  # 10 pages
        return mock_reader

    def test_handler_creates_manifest_with_correct_structure(
        self,
        mock_pdf_reader: MagicMock,
    ) -> None:
        """Test handler creates manifest with all required fields."""
        # Import with mocked pypdf
        with patch.dict(sys.modules, {"pypdf": MagicMock()}):
            from src.lambdas.build_manifest.handler import handler

        textract_data = {
            "Blocks": [
                {"BlockType": "LINE", "Page": i, "Text": f"Page {i}"}
                for i in range(1, 11)  # 10 pages of blocks
            ]
        }

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(textract_data)
        mock_s3.put_object.return_value = {}
        mock_s3.download_file = MagicMock()

        with patch("src.lambdas.build_manifest.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with patch(
                "src.lambdas.build_manifest.handler.PdfReader", return_value=mock_pdf_reader
            ):
                with patch("src.lambdas.build_manifest.handler.Path.unlink"):
                    result = handler(
                        {
                            "pdf_s3_uri": "s3://bucket/input/report.pdf",
                            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
                            "cached_results_prefix": "s3://bucket/cached-results",
                        },
                        None,
                    )

        assert "manifest_s3_uri" in result
        assert "total_pages" in result
        assert "page_count_verified" in result
        assert result["total_pages"] == 10
        assert result["page_count_verified"] is True

    def test_handler_detects_page_count_mismatch(
        self,
    ) -> None:
        """Test handler logs warning when PDF and Textract page counts differ."""
        # PDF has 10 pages, Textract only has 9
        mock_reader = MagicMock()
        mock_reader.pages = [MagicMock() for _ in range(10)]

        textract_data = {
            "Blocks": [
                {"BlockType": "LINE", "Page": i, "Text": f"Page {i}"}
                for i in range(1, 10)  # Only 9 pages
            ]
        }

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(textract_data)
        mock_s3.put_object.return_value = {}
        mock_s3.download_file = MagicMock()

        with patch.dict(sys.modules, {"pypdf": MagicMock()}):
            from src.lambdas.build_manifest.handler import handler

        with patch("src.lambdas.build_manifest.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with patch("src.lambdas.build_manifest.handler.PdfReader", return_value=mock_reader):
                with patch("src.lambdas.build_manifest.handler.Path.unlink"):
                    result = handler(
                        {
                            "pdf_s3_uri": "s3://bucket/input/report.pdf",
                            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
                            "cached_results_prefix": "s3://bucket/cached-results",
                        },
                        None,
                    )

        # PDF is authoritative, so total_pages should be 10
        assert result["total_pages"] == 10
        # But page_count_verified should be False
        assert result["page_count_verified"] is False

    def test_manifest_tracks_pages_with_textract_blocks(
        self,
        mock_pdf_reader: MagicMock,
    ) -> None:
        """Test manifest tracks which pages have Textract blocks."""
        # Only pages 1, 3, 5 have Textract blocks
        textract_data = {
            "Blocks": [
                {"BlockType": "LINE", "Page": 1, "Text": "Page 1"},
                {"BlockType": "LINE", "Page": 3, "Text": "Page 3"},
                {"BlockType": "LINE", "Page": 5, "Text": "Page 5"},
            ]
        }

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(textract_data)
        mock_s3.put_object.return_value = {}
        mock_s3.download_file = MagicMock()

        with patch.dict(sys.modules, {"pypdf": MagicMock()}):
            from src.lambdas.build_manifest.handler import handler

        with patch("src.lambdas.build_manifest.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with patch(
                "src.lambdas.build_manifest.handler.PdfReader", return_value=mock_pdf_reader
            ):
                with patch("src.lambdas.build_manifest.handler.Path.unlink"):
                    handler(
                        {
                            "pdf_s3_uri": "s3://bucket/input/report.pdf",
                            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
                            "cached_results_prefix": "s3://bucket/cached-results",
                        },
                        None,
                    )

        # Check the manifest written to S3
        put_call = mock_s3.put_object.call_args
        manifest = json.loads(put_call.kwargs["Body"])

        # Verify has_textract_blocks flag
        pages_with_blocks = [p for p in manifest["pages"] if p["has_textract_blocks"]]
        pages_without_blocks = [p for p in manifest["pages"] if not p["has_textract_blocks"]]

        assert len(pages_with_blocks) == 3  # Pages 1, 3, 5
        assert len(pages_without_blocks) == 7  # Pages 2, 4, 6, 7, 8, 9, 10

        # Verify the new gap-aware counting
        assert manifest["textract_pages_with_blocks"] == 3  # Only 3 pages have blocks
        assert manifest["textract_max_page"] == 5  # Max page seen is 5
        # page_count_verified should be False because unique_count (3) != pdf_count (10)
        assert manifest["page_count_verified"] is False

    def test_handler_detects_textract_gaps(
        self,
    ) -> None:
        """Test handler detects gaps where Textract skips middle pages.

        This tests the fix for using max(pages) which would miss gaps.
        Example: Textract returns pages 1, 2, 5 for a 5-page PDF.
        Old code would say textract_page_count=5 (max), hiding the gap.
        New code correctly identifies only 3 pages have blocks.
        """
        mock_reader = MagicMock()
        mock_reader.pages = [MagicMock() for _ in range(5)]  # 5 page PDF

        # Textract has blocks for pages 1, 2, 5 - missing pages 3 and 4
        textract_data = {
            "Blocks": [
                {"BlockType": "LINE", "Page": 1, "Text": "Page 1"},
                {"BlockType": "LINE", "Page": 2, "Text": "Page 2"},
                {"BlockType": "LINE", "Page": 5, "Text": "Page 5"},
            ]
        }

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(textract_data)
        mock_s3.put_object.return_value = {}
        mock_s3.download_file = MagicMock()

        with patch.dict(sys.modules, {"pypdf": MagicMock()}):
            from src.lambdas.build_manifest.handler import handler

        with patch("src.lambdas.build_manifest.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with patch("src.lambdas.build_manifest.handler.PdfReader", return_value=mock_reader):
                with patch("src.lambdas.build_manifest.handler.Path.unlink"):
                    result = handler(
                        {
                            "pdf_s3_uri": "s3://bucket/input/report.pdf",
                            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
                            "cached_results_prefix": "s3://bucket/cached-results",
                        },
                        None,
                    )

        assert result["total_pages"] == 5
        assert result["page_count_verified"] is False
        assert result["manifest_s3_uri"] == "s3://bucket/cached-results/page_manifest.json"

        # Check manifest written to S3
        put_call = mock_s3.put_object.call_args
        manifest = json.loads(put_call.kwargs["Body"])

        # Total pages from PDF (authoritative)
        assert manifest["total_pages"] == 5
        # Textract only found 3 pages with blocks (not 5!)
        assert manifest["textract_pages_with_blocks"] == 3
        # Max page seen is 5
        assert manifest["textract_max_page"] == 5
        # Verified should be False because 3 != 5
        assert manifest["page_count_verified"] is False
        # Pages 3 and 4 should be marked as not having blocks
        assert manifest["pages"][2]["has_textract_blocks"] is False  # Page 3
        assert manifest["pages"][3]["has_textract_blocks"] is False  # Page 4
