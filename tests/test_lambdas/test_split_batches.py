"""Tests for split_batches Lambda function."""

from __future__ import annotations

import json
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.lambdas.split_batches.handler import handler
from tests.utils.s3_helpers import make_s3_body


class TestSplitBatchesHandler:
    """Tests for split_batches Lambda handler."""

    def _make_manifest(
        self,
        total_pages: int,
        page_count_verified: bool = True,
        pages_without_textract: list[int] | None = None,
    ) -> bytes:
        """Create a manifest JSON for testing."""
        pages = []
        pages_without_textract = pages_without_textract or []
        for i in range(1, total_pages + 1):
            pages.append(
                {
                    "page_number": i,
                    "has_textract_blocks": i not in pages_without_textract,
                    "block_count": 0 if i in pages_without_textract else 50,
                }
            )
        return json.dumps(
            {
                "total_pages": total_pages,
                "page_count_verified": page_count_verified,
                "pages": pages,
            }
        ).encode()

    def test_split_100_pages_into_4_batches(self) -> None:
        """Test 100 pages split into 4 batches of 25."""
        manifest = self._make_manifest(100)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["total_batches"] == 4
        assert result["total_pages"] == 100
        assert result["max_concurrency"] == 4  # min(4, 50)
        assert len(result["batches"]) == 4
        assert len(result["all_batch_output_uris"]) == 4

    def test_batch_ids_are_deterministic(self) -> None:
        """Test batch IDs follow expected format."""
        manifest = self._make_manifest(50)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["batches"][0]["batch_id"] == "batch_0001_0025"
        assert result["batches"][1]["batch_id"] == "batch_0026_0050"

    def test_batch_output_uris_are_deterministic(self) -> None:
        """Test batch output URIs follow expected format."""
        manifest = self._make_manifest(50)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert (
            result["batches"][0]["batch_output_uri"]
            == "s3://bucket/cached-results/batches/batch_0001_0025.json"
        )
        assert (
            result["batches"][1]["batch_output_uri"]
            == "s3://bucket/cached-results/batches/batch_0026_0050.json"
        )

    def test_page_numbers_are_explicit_lists(self) -> None:
        """Test page_numbers are explicit lists, not ranges."""
        manifest = self._make_manifest(30)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        # First batch: pages 1-25
        assert result["batches"][0]["page_numbers"] == list(range(1, 26))
        # Second batch: pages 26-30
        assert result["batches"][1]["page_numbers"] == [26, 27, 28, 29, 30]

    def test_batch_input_contains_all_required_fields(self) -> None:
        """Test batch_input has all fields needed by ProcessDocumentTask."""
        manifest = self._make_manifest(25)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        batch_input = result["batches"][0]["batch_input"]
        assert "pdf_s3_uri" in batch_input
        assert "textract_cache_s3_uri" in batch_input
        assert "output_s3_uri" in batch_input
        assert "page_numbers" in batch_input
        assert "batch_id" in batch_input
        assert "report_family" in batch_input

    def test_batch_input_includes_report_family_from_event(self) -> None:
        """Test report_family from event is threaded into batch_input."""
        manifest = self._make_manifest(25)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
            "report_family": "status",
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        batch_input = result["batches"][0]["batch_input"]
        assert batch_input["report_family"] == "status"

    def test_batch_input_defaults_report_family_to_adsi(self) -> None:
        """Test report_family defaults to adsi when not in event."""
        manifest = self._make_manifest(25)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
            # No report_family key
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        batch_input = result["batches"][0]["batch_input"]
        assert batch_input["report_family"] == "adsi"

    def test_max_concurrency_caps_at_50(self) -> None:
        """Test max_concurrency is capped at 50."""
        manifest = self._make_manifest(2000)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["total_batches"] == 80
        assert result["max_concurrency"] == 50  # Capped

    def test_max_concurrency_matches_batch_count_when_small(self) -> None:
        """Test max_concurrency matches batch count for small documents."""
        manifest = self._make_manifest(50)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["total_batches"] == 2
        assert result["max_concurrency"] == 2  # Matches batch count

    def test_max_concurrency_override_from_event(self) -> None:
        """Test event override for max_concurrency_cap."""
        manifest = self._make_manifest(200)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
            "max_concurrency_cap": 3,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["total_batches"] == 8
        assert result["max_concurrency"] == 3

    def test_single_page_document(self) -> None:
        """Test handling of single page document."""
        manifest = self._make_manifest(1)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["total_batches"] == 1
        assert result["max_concurrency"] == 1
        assert result["batches"][0]["page_numbers"] == [1]
        assert result["batches"][0]["batch_id"] == "batch_0001_0001"

    def test_default_super_batch_size(self) -> None:
        """Test default super_batch_size of 25 is used."""
        manifest = self._make_manifest(100)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            # super_batch_size not specified
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["total_batches"] == 4  # 100 / 25 = 4

    def test_custom_super_batch_size(self) -> None:
        """Test custom super_batch_size."""
        manifest = self._make_manifest(100)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 10,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["total_batches"] == 10  # 100 / 10 = 10

    def test_super_batch_size_larger_than_total_pages(self) -> None:
        """Test super_batch_size larger than total pages makes one batch."""
        manifest = self._make_manifest(10)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["total_batches"] == 1
        assert result["batches"][0]["page_numbers"] == list(range(1, 11))

    def test_cached_results_prefix_with_trailing_slash(self) -> None:
        """Test trailing slash is handled in cached_results_prefix."""
        manifest = self._make_manifest(25)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results/",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert (
            result["batches"][0]["batch_output_uri"]
            == "s3://bucket/cached-results/batches/batch_0001_0025.json"
        )

    def test_manifest_total_pages_is_authoritative(self) -> None:
        """Test that total_pages from manifest is used (not from event)."""
        # Manifest says 50 pages, even if event said differently
        manifest = self._make_manifest(50)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        # Should use manifest's 50 pages, not some other value
        assert result["total_pages"] == 50
        assert result["total_batches"] == 2

    def test_pages_without_textract_detected(self) -> None:
        """Test pages without Textract blocks are identified."""
        # Pages 5 and 10 have no Textract blocks
        manifest = self._make_manifest(25, pages_without_textract=[5, 10])
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "super_batch_size": 25,
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["pages_without_textract"] == [5, 10]

    @pytest.mark.parametrize(
        "cap_value",
        [
            0,
            -1,
            "not-an-int",
            3.14,
        ],
    )
    def test_max_concurrency_cap_invalid_raises(self, cap_value: object) -> None:
        """Test invalid max_concurrency_cap values raise ValueError."""
        manifest = self._make_manifest(25)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
            "max_concurrency_cap": cap_value,
        }

        with (
            patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3),
            pytest.raises(ValueError, match="max_concurrency_cap"),
        ):
            handler(event, None)

    def test_page_count_verified_flag_returned(self) -> None:
        """Test page_count_verified flag is returned from manifest."""
        manifest = self._make_manifest(25, page_count_verified=False)
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(manifest)

        event = {
            "manifest_s3_uri": "s3://bucket/cached-results/page_manifest.json",
            "cached_results_prefix": "s3://bucket/cached-results",
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "textract_s3_uri": "s3://bucket/cached-results/textract_results/raw.json",
        }

        with patch("src.lambdas.split_batches.handler.boto3.client", return_value=mock_s3):
            result = handler(event, None)

        assert result["page_count_verified"] is False
