"""Tests for the process_document Lambda handler."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.lambdas.process_document.handler import handler

MODULE = "src.lambdas.process_document.handler"


@pytest.fixture
def base_event() -> dict[str, Any]:
    """Minimal valid Lambda event matching Step Functions Distributed Map input."""
    return {
        "batch_input": {
            "pdf_s3_uri": "s3://bucket/input/report.pdf",
            "output_s3_uri": "s3://bucket/output/batch_0001_0015.json",
            "page_numbers": [1, 2, 3],
            "batch_id": "batch_0001_0003",
            "report_family": "adsi",
        },
        "job_id": "job-001",
        "client_id": "client-001",
        "report_family": "adsi",
        "batch_index": 0,
        "total_batches": 5,
        "total_pages": 75,
    }


@pytest.fixture
def success_result() -> dict[str, Any]:
    """Successful ProcessDocumentTask.execute() result."""
    return {
        "status": "success",
        "pages_processed": 3,
        "total_ads": 5,
        "total_sbs": 2,
        "total_inspections": 0,
        "total_components": 0,
        "total_others": 0,
        "output_s3_uri": "s3://bucket/output/batch_0001_0003.json",
    }


class TestHandlerSuccess:
    """Tests for successful batch processing."""

    @patch(f"{MODULE}.ProcessDocumentTask")
    def test_returns_result(
        self,
        mock_task_cls: MagicMock,
        base_event: dict[str, Any],
        success_result: dict[str, Any],
    ) -> None:
        """Handler returns the execute() result on success."""
        task_instance = MagicMock()
        task_instance.execute.return_value = success_result
        mock_task_cls.return_value = task_instance

        result = handler(base_event, None)

        assert result["status"] == "success"
        assert result["pages_processed"] == 3
        assert result["total_ads"] == 5

    @patch(f"{MODULE}.ProcessDocumentTask")
    def test_passes_batch_input_to_execute(
        self,
        mock_task_cls: MagicMock,
        base_event: dict[str, Any],
        success_result: dict[str, Any],
    ) -> None:
        """Handler passes batch_input dict directly to task.execute()."""
        task_instance = MagicMock()
        task_instance.execute.return_value = success_result
        mock_task_cls.return_value = task_instance

        handler(base_event, None)

        task_instance.execute.assert_called_once_with(base_event["batch_input"])

    @patch(f"{MODULE}.ProcessDocumentTask")
    def test_sets_progress_context(
        self,
        mock_task_cls: MagicMock,
        base_event: dict[str, Any],
        success_result: dict[str, Any],
    ) -> None:
        """Handler sets progress tracking attributes on task instance."""
        task_instance = MagicMock()
        task_instance.execute.return_value = success_result
        mock_task_cls.return_value = task_instance

        handler(base_event, None)

        assert task_instance.job_id == "job-001"
        assert task_instance.job_client_id == "client-001"
        assert task_instance.batch_index == 0
        assert task_instance.total_batches == 5
        assert task_instance.total_pages == 75


class TestHandlerFailure:
    """Tests for failed batch processing."""

    @patch(f"{MODULE}.ProcessDocumentTask")
    def test_raises_on_failed_status(
        self,
        mock_task_cls: MagicMock,
        base_event: dict[str, Any],
    ) -> None:
        """Handler raises RuntimeError when execute() returns failed status."""
        task_instance = MagicMock()
        task_instance.execute.return_value = {
            "status": "failed",
            "error": "Bedrock throttling",
        }
        mock_task_cls.return_value = task_instance

        with pytest.raises(RuntimeError, match="Batch processing failed: Bedrock throttling"):
            handler(base_event, None)

    @patch(f"{MODULE}.ProcessDocumentTask")
    def test_propagates_execute_exception(
        self,
        mock_task_cls: MagicMock,
        base_event: dict[str, Any],
    ) -> None:
        """Handler lets unhandled exceptions from execute() propagate."""
        task_instance = MagicMock()
        task_instance.execute.side_effect = ValueError("Invalid page numbers")
        mock_task_cls.return_value = task_instance

        with pytest.raises(ValueError, match="Invalid page numbers"):
            handler(base_event, None)
