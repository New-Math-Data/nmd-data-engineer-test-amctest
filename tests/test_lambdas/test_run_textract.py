"""Tests for the run_textract Lambda handler."""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.common.textract_cache import TextractCacheEntry
from src.lambdas.run_textract.handler import _count_pages_and_blocks
from src.lambdas.run_textract.handler import _metadata_matches
from src.lambdas.run_textract.handler import _resolve_features
from src.lambdas.run_textract.handler import handler

MODULE = "src.lambdas.run_textract.handler"


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def base_event() -> dict[str, Any]:
    """Minimal valid Lambda event."""
    return {
        "pdf_s3_uri": "s3://bucket/input/report.pdf",
        "cached_results_prefix": "s3://bucket/cached-results",
        "job_id": "job-001",
        "client_id": "client-001",
    }


@pytest.fixture
def textract_blocks() -> list[dict[str, Any]]:
    """Sample Textract blocks spanning 2 pages."""
    return [
        {"BlockType": "PAGE", "Page": 1, "Id": "page-1"},
        {"BlockType": "LINE", "Page": 1, "Text": "Line 1", "Id": "line-1"},
        {"BlockType": "PAGE", "Page": 2, "Id": "page-2"},
        {"BlockType": "LINE", "Page": 2, "Text": "Line 2", "Id": "line-2"},
    ]


@pytest.fixture
def raw_response(textract_blocks: list[dict[str, Any]]) -> dict[str, Any]:
    """Sample Textract raw response."""
    return {"Blocks": textract_blocks}


def _s3_body(payload: Any) -> dict[str, BytesIO]:
    """Build a boto3-style get_object Body."""
    data = json.dumps(payload).encode() if not isinstance(payload, bytes) else payload
    return {"Body": BytesIO(data)}


def _pdf_body() -> dict[str, BytesIO]:
    """Fake PDF bytes for hash computation."""
    return {"Body": BytesIO(b"%PDF-1.4 fake content")}


# ---------------------------------------------------------------------------
# Cache miss -- full Textract invocation
# ---------------------------------------------------------------------------


class TestCacheMiss:
    """Tests for the cache-miss (Textract invocation) path."""

    def test_success(
        self,
        base_event: dict[str, Any],
        raw_response: dict[str, Any],
    ) -> None:
        """Full cache miss invokes TextractService and returns success."""
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = _pdf_body()
        mock_s3.head_object.side_effect = Exception("NoSuchKey")

        mock_textract_result = MagicMock()
        mock_textract_result.raw_response = raw_response

        mock_textract_svc = MagicMock()
        mock_textract_svc.process_s3_pdf.return_value = mock_textract_result

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}.AWSClientManager"),
            patch(f"{MODULE}.TextractService", return_value=mock_textract_svc),
            patch(f"{MODULE}.publisher"),
        ):
            mock_boto3.client.return_value = mock_s3
            result = handler(base_event, None)

        assert result["status"] == "success"
        assert result["total_pages"] == 2
        assert result["total_blocks"] == 4
        assert "textract_results/raw.json" in result["textract_s3_uri"]
        mock_textract_svc.process_s3_pdf.assert_called_once()

    def test_textract_failure_raises(
        self,
        base_event: dict[str, Any],
    ) -> None:
        """Textract API error propagates so Step Functions retries trigger."""
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = _pdf_body()
        mock_s3.head_object.side_effect = Exception("NoSuchKey")

        mock_textract_svc = MagicMock()
        mock_textract_svc.process_s3_pdf.side_effect = RuntimeError("Textract boom")

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}.AWSClientManager"),
            patch(f"{MODULE}.TextractService", return_value=mock_textract_svc),
            patch(f"{MODULE}.publisher"),
        ):
            mock_boto3.client.return_value = mock_s3

            with pytest.raises(RuntimeError, match="Textract boom"):
                handler(base_event, None)

    def test_empty_blocks_returns_one_page(
        self,
        base_event: dict[str, Any],
    ) -> None:
        """Empty Blocks list yields total_pages=1, total_blocks=0."""
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = _pdf_body()
        mock_s3.head_object.side_effect = Exception("NoSuchKey")

        mock_textract_result = MagicMock()
        mock_textract_result.raw_response = {"Blocks": []}

        mock_textract_svc = MagicMock()
        mock_textract_svc.process_s3_pdf.return_value = mock_textract_result

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}.AWSClientManager"),
            patch(f"{MODULE}.TextractService", return_value=mock_textract_svc),
            patch(f"{MODULE}.publisher"),
        ):
            mock_boto3.client.return_value = mock_s3
            result = handler(base_event, None)

        assert result["status"] == "success"
        assert result["total_pages"] == 1
        assert result["total_blocks"] == 0


# ---------------------------------------------------------------------------
# Same-job S3 cache hit
# ---------------------------------------------------------------------------


class TestSameJobCacheHit:
    """Tests for same-job S3 cache hit path."""

    def test_cache_hit_skips_textract(
        self,
        base_event: dict[str, Any],
        raw_response: dict[str, Any],
    ) -> None:
        """When S3 metadata matches and outputs exist, Textract is skipped."""
        metadata = {
            "pdf_hash": "abc123",
            "cache_version": 1,
            "textract_features": ["FORMS", "LAYOUT", "TABLES"],
        }

        mock_s3 = MagicMock()

        def get_object_side_effect(Bucket: str, Key: str) -> dict:  # noqa: ARG001
            if Key.endswith("report.pdf"):
                return _pdf_body()
            if Key.endswith("metadata.json"):
                return _s3_body(metadata)
            if Key.endswith("raw.json"):
                return _s3_body(raw_response)
            return _pdf_body()

        mock_s3.get_object.side_effect = get_object_side_effect
        mock_s3.head_object.return_value = {}  # All outputs exist

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}._compute_pdf_hash", return_value="abc123"),
            patch(f"{MODULE}.publisher"),
        ):
            mock_boto3.client.return_value = mock_s3
            result = handler(base_event, None)

        assert result["status"] == "success"
        assert result["total_pages"] == 2
        assert result["total_blocks"] == 4

    def test_cache_miss_when_metadata_absent(
        self,
        base_event: dict[str, Any],
        raw_response: dict[str, Any],
    ) -> None:
        """Missing metadata.json means cache miss; Textract is called."""
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = _pdf_body()
        mock_s3.head_object.side_effect = Exception("NoSuchKey")

        mock_textract_result = MagicMock()
        mock_textract_result.raw_response = raw_response

        mock_textract_svc = MagicMock()
        mock_textract_svc.process_s3_pdf.return_value = mock_textract_result

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}.AWSClientManager"),
            patch(f"{MODULE}.TextractService", return_value=mock_textract_svc),
            patch(f"{MODULE}.publisher"),
        ):
            mock_boto3.client.return_value = mock_s3
            result = handler(base_event, None)

        assert result["status"] == "success"
        mock_textract_svc.process_s3_pdf.assert_called_once()


# ---------------------------------------------------------------------------
# Cross-job DynamoDB cache hit
# ---------------------------------------------------------------------------


class TestCrossJobCacheHit:
    """Tests for cross-job DynamoDB cache hit path."""

    def test_cross_job_hit_copies_results(
        self,
        base_event: dict[str, Any],
        raw_response: dict[str, Any],
    ) -> None:
        """Cross-job cache hit copies files and skips Textract."""
        cached_entry = TextractCacheEntry(
            pdf_hash="abc123",
            cache_version=1,
            textract_features=["FORMS", "LAYOUT", "TABLES"],
            s3_prefix="s3://bucket/other-job/textract_results",
            created_at="2026-01-01T00:00:00+00:00",
        )

        mock_s3 = MagicMock()

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}._compute_pdf_hash", return_value="abc123"),
            patch(f"{MODULE}._load_metadata", return_value=None),
            patch(f"{MODULE}._lookup_cache_entry", return_value=cached_entry),
            patch(f"{MODULE}._copy_textract_results", return_value=True),
            patch(f"{MODULE}._load_raw_response", return_value=raw_response),
            patch(f"{MODULE}.publisher"),
            patch.dict("os.environ", {"TEXTRACT_CACHE_TABLE_NAME": "cache-table"}),
        ):
            mock_boto3.client.return_value = mock_s3
            result = handler(base_event, None)

        assert result["status"] == "success"
        assert result["total_pages"] == 2

    def test_cross_job_copy_failure_falls_back_to_textract(
        self,
        base_event: dict[str, Any],
        raw_response: dict[str, Any],
    ) -> None:
        """If cross-job copy fails, Textract is invoked as fallback."""
        cached_entry = TextractCacheEntry(
            pdf_hash="abc123",
            cache_version=1,
            textract_features=["FORMS", "LAYOUT", "TABLES"],
            s3_prefix="s3://bucket/stale-job/textract_results",
            created_at="2026-01-01T00:00:00+00:00",
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = _pdf_body()
        mock_s3.head_object.side_effect = Exception("NoSuchKey")

        mock_textract_result = MagicMock()
        mock_textract_result.raw_response = raw_response

        mock_textract_svc = MagicMock()
        mock_textract_svc.process_s3_pdf.return_value = mock_textract_result

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}._compute_pdf_hash", return_value="abc123"),
            patch(f"{MODULE}._load_metadata", return_value=None),
            patch(f"{MODULE}._lookup_cache_entry", return_value=cached_entry),
            patch(f"{MODULE}._copy_textract_results", return_value=False),
            patch(f"{MODULE}.AWSClientManager"),
            patch(f"{MODULE}.TextractService", return_value=mock_textract_svc),
            patch(f"{MODULE}.publisher"),
            patch.dict("os.environ", {"TEXTRACT_CACHE_TABLE_NAME": "cache-table"}),
        ):
            mock_boto3.client.return_value = mock_s3
            result = handler(base_event, None)

        assert result["status"] == "success"
        mock_textract_svc.process_s3_pdf.assert_called_once()


# ---------------------------------------------------------------------------
# Progress events
# ---------------------------------------------------------------------------


class TestProgressEvents:
    """Tests for progress event emission."""

    def test_emits_started_and_completed(
        self,
        base_event: dict[str, Any],
        raw_response: dict[str, Any],
    ) -> None:
        """Both STARTED and COMPLETED progress events are emitted on success."""
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = _pdf_body()
        mock_s3.head_object.side_effect = Exception("NoSuchKey")

        mock_textract_result = MagicMock()
        mock_textract_result.raw_response = raw_response

        mock_textract_svc = MagicMock()
        mock_textract_svc.process_s3_pdf.return_value = mock_textract_result

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}.AWSClientManager"),
            patch(f"{MODULE}.TextractService", return_value=mock_textract_svc),
            patch(f"{MODULE}.publisher") as mock_publisher,
        ):
            mock_boto3.client.return_value = mock_s3
            handler(base_event, None)

        assert mock_publisher.emit.call_count == 2
        calls = mock_publisher.emit.call_args_list
        assert calls[0].args[0].status.value == "STARTED"
        assert calls[1].args[0].status.value == "COMPLETED"

    def test_only_started_emitted_on_error(
        self,
        base_event: dict[str, Any],
    ) -> None:
        """Only STARTED is emitted from handler; FAILED is sent by Step Functions."""
        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = _pdf_body()
        mock_s3.head_object.side_effect = Exception("NoSuchKey")

        mock_textract_svc = MagicMock()
        mock_textract_svc.process_s3_pdf.side_effect = RuntimeError("boom")

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}.AWSClientManager"),
            patch(f"{MODULE}.TextractService", return_value=mock_textract_svc),
            patch(f"{MODULE}.publisher") as mock_publisher,
        ):
            mock_boto3.client.return_value = mock_s3

            with pytest.raises(RuntimeError):
                handler(base_event, None)

        assert mock_publisher.emit.call_count == 1
        assert mock_publisher.emit.call_args_list[0].args[0].status.value == "STARTED"

    def test_no_progress_without_job_id(
        self,
        raw_response: dict[str, Any],
    ) -> None:
        """No progress events when job_id/client_id are missing."""
        event = {
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "cached_results_prefix": "s3://bucket/cached-results",
        }

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = _pdf_body()
        mock_s3.head_object.side_effect = Exception("NoSuchKey")

        mock_textract_result = MagicMock()
        mock_textract_result.raw_response = raw_response

        mock_textract_svc = MagicMock()
        mock_textract_svc.process_s3_pdf.return_value = mock_textract_result

        with (
            patch(f"{MODULE}.boto3") as mock_boto3,
            patch(f"{MODULE}.AWSClientManager"),
            patch(f"{MODULE}.TextractService", return_value=mock_textract_svc),
            patch(f"{MODULE}.publisher") as mock_publisher,
        ):
            mock_boto3.client.return_value = mock_s3
            result = handler(event, None)

        assert result["status"] == "success"
        mock_publisher.emit.assert_not_called()


# ---------------------------------------------------------------------------
# Helper unit tests
# ---------------------------------------------------------------------------


class TestHelpers:
    """Tests for private helper functions."""

    def test_count_pages_and_blocks(self, textract_blocks: list[dict[str, Any]]) -> None:
        """Counts unique pages and total blocks."""
        pages, blocks = _count_pages_and_blocks({"Blocks": textract_blocks})
        assert pages == 2
        assert blocks == 4

    def test_count_pages_no_page_field(self) -> None:
        """Blocks without Page field default to 1 page."""
        pages, blocks = _count_pages_and_blocks(
            {"Blocks": [{"BlockType": "WORD", "Text": "hello"}]}
        )
        assert pages == 1
        assert blocks == 1

    def test_metadata_matches(self) -> None:
        """Metadata matches when hash, version, and features all align."""
        metadata = {
            "pdf_hash": "abc",
            "cache_version": 1,
            "textract_features": ["TABLES", "FORMS"],
        }
        assert _metadata_matches(metadata, "abc", 1, ["FORMS", "TABLES"]) is True
        assert _metadata_matches(metadata, "xyz", 1, ["FORMS", "TABLES"]) is False
        assert _metadata_matches(metadata, "abc", 2, ["FORMS", "TABLES"]) is False
        assert _metadata_matches(metadata, "abc", 1, ["LAYOUT"]) is False

    def test_resolve_features_from_env(self) -> None:
        """Features are parsed and normalized from env var."""
        with patch.dict("os.environ", {"TEXTRACT_FEATURES": "tables, forms , LAYOUT"}):
            result = _resolve_features()
        assert result == ["FORMS", "LAYOUT", "TABLES"]

    def test_resolve_features_default(self) -> None:
        """Default features when env var is absent."""
        with patch.dict("os.environ", {}, clear=True):
            result = _resolve_features()
        assert result == ["FORMS", "LAYOUT", "TABLES"]
