"""Base class for pipeline tasks with common initialization and execution patterns."""

from __future__ import annotations

import json
import logging
import os
import sys
from abc import ABC
from abc import abstractmethod
from typing import TYPE_CHECKING
from typing import Any

from src.aws.client import AWSClientManager
from src.common.logging import bind_job_context
from src.common.progress import create_publisher
from src.common.settings import get_settings

if TYPE_CHECKING:
    from mypy_boto3_s3.client import S3Client


class BaseTask(ABC):
    """Base class for all pipeline tasks.

    Provides common setup for logging, configuration, and AWS clients.
    Subclasses must implement the `execute` method.

    Example:
        >>> class MyTask(BaseTask):
        ...     def execute(self, event: Dict[str, Any]) -> Dict[str, Any]:
        ...         # Task implementation
        ...         return {"status": "success"}
        >>> task = MyTask()
        >>> result = task.run()

    Attributes:
        settings: Application settings from environment
        client_manager: AWSClientManager for AWS service clients
        logger: Logger instance for the task
    """

    def __init__(self) -> None:
        """Initialize the task with common setup."""
        self.settings = get_settings()
        self.client_manager = AWSClientManager()
        self.logger = logging.getLogger(f"src.tasks.{self.__class__.__name__}")

        # Progress tracking (no-op when PROGRESS_QUEUE_URL is unset)
        self.publisher = create_publisher(self.settings.progress_queue_url)

        # Progress context (overridden by Lambda handler or read from env)
        self.job_id: str | None = os.environ.get("JOB_ID")
        self.job_client_id: str | None = os.environ.get("CLIENT_ID")
        self.batch_index: int | None = (
            int(os.environ["BATCH_INDEX"]) if "BATCH_INDEX" in os.environ else None
        )
        self.total_batches: int | None = (
            int(os.environ["TOTAL_BATCHES"]) if "TOTAL_BATCHES" in os.environ else None
        )
        self.total_pages: int | None = (
            int(os.environ["TOTAL_PAGES"]) if "TOTAL_PAGES" in os.environ else None
        )

    @abstractmethod
    def execute(self, event: dict[str, Any]) -> dict[str, Any]:
        """Execute the task logic.

        Args:
            event: Task input, typically from Step Functions

        Returns:
            Task output to be passed to the next step

        Raises:
            Exception: On task failure
        """
        pass

    def run(self) -> int:
        """Entry point for local/CLI task execution.

        Reads input from environment variable (TASK_INPUT), stdin, or CLI args.
        Writes output to stdout as JSON.

        Returns:
            Exit code (0 for success, 1 for failure)
        """
        event = self._get_task_input()
        bind_job_context(self.job_id or "", self.job_client_id or "")

        self.logger.info("Task starting", extra={"event_keys": list(event.keys())})

        try:
            result = self.execute(event)

            # Output result for Step Functions
            print(json.dumps(result))

            # Check if result indicates failure (execute() may catch exceptions and return failure dict)
            if result.get("status") == "failed":
                self.logger.error(
                    "Task failed", extra={"error": result.get("error", "Unknown error")}
                )
                return 1

            self.logger.info(
                "Task completed successfully", extra={"result_keys": list(result.keys())}
            )
            return 0

        except Exception as e:
            self.logger.error("Task failed", extra={"error": str(e)}, exc_info=True)
            # Output error for Step Functions
            print(json.dumps({"error": str(e), "status": "failed"}))
            return 1

    def _get_task_input(self) -> dict[str, Any]:
        """Get task input from environment, stdin, or CLI args.

        Priority:
        1. TASK_INPUT environment variable (Step Functions integration)
        2. stdin (for piped input)
        3. First CLI argument (for local testing)
        4. Empty dict (for tasks with no input)

        Returns:
            Task input dictionary
        """
        # Option 1: From environment variable (local/Docker testing)
        if "TASK_INPUT" in os.environ:
            try:
                return json.loads(os.environ["TASK_INPUT"])
            except json.JSONDecodeError as e:
                raise ValueError("TASK_INPUT must be valid JSON") from e

        # Option 2: From stdin (for piped input)
        if not sys.stdin.isatty():
            try:
                return json.load(sys.stdin)
            except json.JSONDecodeError as e:
                raise ValueError("stdin input must be valid JSON") from e

        # Option 3: From command line args (for local testing)
        if len(sys.argv) > 1:
            try:
                return json.loads(sys.argv[1])
            except json.JSONDecodeError as e:
                raise ValueError(f"CLI arg must be valid JSON: {sys.argv[1]}") from e

        # Option 4: Empty dict for tasks with no required input
        return {}

    def get_s3_client(self) -> S3Client:
        """Get S3 client from client manager."""
        return self.client_manager.get_client("s3")

    def parse_s3_uri(self, uri: str) -> tuple[str, str]:
        """Parse s3://bucket/key into (bucket, key).

        Args:
            uri: S3 URI in format s3://bucket/key

        Returns:
            Tuple of (bucket, key)

        Raises:
            ValueError: If URI format is invalid
        """
        if not uri.startswith("s3://"):
            raise ValueError(f"Invalid S3 URI: {uri}")
        parts = uri[5:].split("/", 1)
        return parts[0], parts[1] if len(parts) > 1 else ""
