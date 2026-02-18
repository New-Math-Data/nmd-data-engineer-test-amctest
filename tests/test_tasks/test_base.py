"""Tests for src/tasks/base.py BaseTask class."""

from __future__ import annotations

import json
import sys
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.tasks.base import BaseTask


class ConcreteTask(BaseTask):
    """Concrete implementation of BaseTask for testing."""

    def __init__(
        self,
        return_value: dict[str, Any] | None = None,
        raise_exception: Exception | None = None,
    ):
        """Initialize with configurable behavior.

        Args:
            return_value: Value to return from execute()
            raise_exception: Exception to raise in execute()
        """
        self._return_value = return_value or {"status": "success"}
        self._raise_exception = raise_exception
        super().__init__()

    def execute(self, event: dict[str, Any]) -> dict[str, Any]:  # noqa: ARG002
        """Execute the task.

        Args:
            event: Task input

        Returns:
            Configured return value

        Raises:
            Configured exception if set
        """
        if self._raise_exception:
            raise self._raise_exception
        return self._return_value


@pytest.mark.usefixtures("mock_aws_settings")
class TestBaseTaskInit:
    """Tests for BaseTask initialization."""

    def test_init_creates_settings(self) -> None:
        """Test that init creates settings."""
        task = ConcreteTask()
        assert task.settings is not None

    def test_init_creates_client_manager(self) -> None:
        """Test that init creates client manager."""
        task = ConcreteTask()
        assert task.client_manager is not None

    def test_init_creates_logger(self) -> None:
        """Test that init creates logger with correct name."""
        task = ConcreteTask()
        assert task.logger is not None
        assert "ConcreteTask" in task.logger.name


@pytest.mark.usefixtures("mock_aws_settings")
class TestParseS3Uri:
    """Tests for parse_s3_uri method."""

    def test_parse_valid_uri(self) -> None:
        """Test parsing valid S3 URI."""
        task = ConcreteTask()
        bucket, key = task.parse_s3_uri("s3://my-bucket/path/to/file.pdf")

        assert bucket == "my-bucket"
        assert key == "path/to/file.pdf"

    def test_parse_uri_root_key(self) -> None:
        """Test parsing S3 URI with file at bucket root."""
        task = ConcreteTask()
        bucket, key = task.parse_s3_uri("s3://bucket/file.txt")

        assert bucket == "bucket"
        assert key == "file.txt"

    def test_parse_uri_nested_path(self) -> None:
        """Test parsing S3 URI with deeply nested path."""
        task = ConcreteTask()
        bucket, key = task.parse_s3_uri("s3://bucket/a/b/c/d/e/file.pdf")

        assert bucket == "bucket"
        assert key == "a/b/c/d/e/file.pdf"

    def test_parse_uri_bucket_only(self) -> None:
        """Test parsing S3 URI with bucket only returns empty key."""
        task = ConcreteTask()
        bucket, key = task.parse_s3_uri("s3://bucket/")

        assert bucket == "bucket"
        assert key == ""

    def test_parse_invalid_uri_raises(self) -> None:
        """Test parsing invalid URI raises ValueError."""
        task = ConcreteTask()

        with pytest.raises(ValueError, match="Invalid S3 URI"):
            task.parse_s3_uri("http://bucket/key")

    def test_parse_uri_without_prefix_raises(self) -> None:
        """Test parsing URI without s3:// prefix raises ValueError."""
        task = ConcreteTask()

        with pytest.raises(ValueError, match="Invalid S3 URI"):
            task.parse_s3_uri("bucket/key")


@pytest.mark.usefixtures("mock_aws_settings")
class TestGetTaskInput:
    """Tests for _get_task_input method."""

    def test_get_input_from_env(self, monkeypatch) -> None:
        """Test reading input from TASK_INPUT environment variable."""
        input_data = {"pdf_s3_uri": "s3://bucket/doc.pdf", "pages": "all"}
        monkeypatch.setenv("TASK_INPUT", json.dumps(input_data))

        task = ConcreteTask()
        result = task._get_task_input()

        assert result == input_data

    def test_get_input_invalid_env_json_raises(self, monkeypatch) -> None:
        """Test invalid TASK_INPUT JSON raises ValueError."""
        monkeypatch.setenv("TASK_INPUT", "not valid json{")

        task = ConcreteTask()
        with pytest.raises(ValueError, match="TASK_INPUT must be valid JSON"):
            task._get_task_input()

    def test_get_input_from_cli_arg(self, monkeypatch) -> None:
        """Test reading input from CLI argument."""
        # Remove TASK_INPUT if set
        monkeypatch.delenv("TASK_INPUT", raising=False)

        input_data = {"test": "value"}
        original_argv = sys.argv
        sys.argv = ["script.py", json.dumps(input_data)]

        try:
            # Make stdin appear as a tty so it doesn't try to read from it
            with patch.object(sys.stdin, "isatty", return_value=True):
                task = ConcreteTask()
                result = task._get_task_input()
                assert result == input_data
        finally:
            sys.argv = original_argv

    def test_get_input_invalid_stdin_json_raises(self, monkeypatch) -> None:
        """Test invalid stdin JSON raises ValueError."""
        monkeypatch.delenv("TASK_INPUT", raising=False)

        with patch.object(sys.stdin, "isatty", return_value=False):  # noqa: SIM117
            with patch.object(sys.stdin, "read", return_value="not valid json{"):
                with pytest.raises(ValueError, match="stdin input must be valid JSON"):
                    task = ConcreteTask()
                    task._get_task_input()

    def test_get_input_empty_returns_dict(self, monkeypatch) -> None:
        """Test returns empty dict when no input available."""
        monkeypatch.delenv("TASK_INPUT", raising=False)

        original_argv = sys.argv
        sys.argv = ["script.py"]

        try:
            with patch.object(sys.stdin, "isatty", return_value=True):
                task = ConcreteTask()
                result = task._get_task_input()
                assert result == {}
        finally:
            sys.argv = original_argv

    def test_get_input_invalid_cli_json_returns_empty(self, monkeypatch) -> None:
        """Test invalid CLI JSON raises ValueError."""
        monkeypatch.delenv("TASK_INPUT", raising=False)

        original_argv = sys.argv
        sys.argv = ["script.py", "not valid json{"]

        try:
            with patch.object(sys.stdin, "isatty", return_value=True):
                task = ConcreteTask()
                with pytest.raises(ValueError, match="CLI arg must be valid JSON"):
                    task._get_task_input()
        finally:
            sys.argv = original_argv


def _extract_json_line(output: str) -> dict[str, Any]:
    """Extract JSON line from output that may contain log lines.

    Args:
        output: Captured stdout which may contain log messages

    Returns:
        Parsed JSON from the JSON-only line
    """
    for line in output.strip().split("\n"):
        stripped = line.strip()
        if stripped.startswith("{") and stripped.endswith("}"):
            return json.loads(stripped)
    raise ValueError(f"No JSON line found in output: {output}")


@pytest.mark.usefixtures("mock_aws_settings")
class TestRun:
    """Tests for run method."""

    def test_run_success_returns_zero(self, monkeypatch, capsys) -> None:
        """Test successful run returns exit code 0."""
        monkeypatch.setenv("TASK_INPUT", json.dumps({"test": "input"}))

        task = ConcreteTask(return_value={"status": "success", "data": "test"})
        exit_code = task.run()

        assert exit_code == 0

        # Check output contains valid JSON (may have log lines too)
        captured = capsys.readouterr()
        output = _extract_json_line(captured.out)
        assert output["status"] == "success"

    def test_run_failure_returns_one(self, monkeypatch, capsys) -> None:
        """Test failed run returns exit code 1."""
        monkeypatch.setenv("TASK_INPUT", json.dumps({}))

        task = ConcreteTask(raise_exception=ValueError("Test error"))
        exit_code = task.run()

        assert exit_code == 1

        # Check error output
        captured = capsys.readouterr()
        output = _extract_json_line(captured.out)
        assert output["status"] == "failed"
        assert "Test error" in output["error"]

    def test_run_failure_status_returns_one(self, monkeypatch, capsys) -> None:
        """Test run returns exit code 1 when execute returns failure status dict.

        This tests the case where execute() catches an exception internally and
        returns a failure dict instead of raising. The run() method should detect
        the 'status: failed' in the result and return exit code 1.
        """
        monkeypatch.setenv("TASK_INPUT", json.dumps({}))

        # Return failure dict without raising exception
        task = ConcreteTask(return_value={"status": "failed", "error": "Internal failure"})
        exit_code = task.run()

        assert exit_code == 1

        # Check error output - should still have the failure dict
        captured = capsys.readouterr()
        output = _extract_json_line(captured.out)
        assert output["status"] == "failed"
        assert output["error"] == "Internal failure"

    def test_run_outputs_json(self, monkeypatch, capsys) -> None:
        """Test run outputs JSON to stdout."""
        monkeypatch.setenv("TASK_INPUT", json.dumps({}))

        result_data = {"status": "success", "count": 42}
        task = ConcreteTask(return_value=result_data)
        task.run()

        captured = capsys.readouterr()
        output = _extract_json_line(captured.out)
        assert output == result_data


@pytest.mark.usefixtures("mock_aws_settings")
class TestGetS3Client:
    """Tests for get_s3_client method."""

    def test_get_s3_client_returns_client(self) -> None:
        """Test get_s3_client returns client from manager."""
        task = ConcreteTask()

        with patch.object(task.client_manager, "get_client") as mock_get:
            mock_get.return_value = MagicMock()
            client = task.get_s3_client()

            mock_get.assert_called_once_with("s3")
            assert client is not None
