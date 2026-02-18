"""Job progress tracking via SQS FIFO queue.

Provides a standardized event model and fire-and-forget publisher for
emitting pipeline status updates from Lambda handlers.
"""

from __future__ import annotations

import logging
import os
from datetime import UTC
from datetime import datetime
from enum import StrEnum
from typing import Any

import boto3
from botocore.config import Config
from pydantic import BaseModel
from pydantic import Field

__all__ = [
    "JobStatus",
    "PipelineStep",
    "ProgressEvent",
    "ProgressPublisher",
    "create_publisher",
    "STEP_INDEX",
    "TOTAL_PIPELINE_STEPS",
    "completed_seq",
    "failed_seq",
    "started_seq",
]

logger = logging.getLogger(__name__)


class JobStatus(StrEnum):
    """Status values for pipeline progress events."""

    STARTED = "STARTED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"


class PipelineStep(StrEnum):
    """Canonical step names in the pipeline."""

    PREPROCESS = "Preprocess"
    CLASSIFY_REPORT = "ClassifyReport"
    TEXTRACT = "Textract"
    BUILD_MANIFEST = "BuildManifest"
    SPLIT_BATCHES = "SplitBatches"
    PROCESS_BATCHES = "ProcessBatches"
    AGGREGATE_RESULTS = "AggregateResults"


STEP_INDEX: dict[PipelineStep, int] = {
    PipelineStep.PREPROCESS: 1,
    PipelineStep.CLASSIFY_REPORT: 2,
    PipelineStep.TEXTRACT: 3,
    PipelineStep.BUILD_MANIFEST: 4,
    PipelineStep.SPLIT_BATCHES: 5,
    PipelineStep.PROCESS_BATCHES: 6,
    PipelineStep.AGGREGATE_RESULTS: 7,
}

TOTAL_PIPELINE_STEPS = len(PipelineStep)


def started_seq(step: PipelineStep) -> int:
    """Sequence number for a step's STARTED event."""
    return STEP_INDEX[step] * 10 + 1


def completed_seq(step: PipelineStep) -> int:
    """Sequence number for a step's COMPLETED event."""
    return STEP_INDEX[step] * 10 + 2


def failed_seq(step: PipelineStep) -> int:
    """Sequence number for a step's FAILED event."""
    return STEP_INDEX[step] * 10 + 9


class ProgressEvent(BaseModel):
    """SQS message payload for pipeline progress updates.

    The ``sequence`` field combined with ``job_id`` forms a deterministic
    deduplication ID for SQS FIFO.  Sequence numbers follow a step_index * 10
    scheme:

        STARTED  = step_index * 10 + 1
        COMPLETED = step_index * 10 + 2
        FAILED   = step_index * 10 + 9

    E.g. Preprocess: STARTED=11, COMPLETED=12; Textract: STARTED=21, COMPLETED=22.
    """

    job_id: str = Field(description="Unique job identifier (ULID)")
    client_id: str = Field(description="Client/tenant identifier")
    status: JobStatus = Field(description="Current job status")
    step_name: str = Field(description="Pipeline step name")
    sequence: int = Field(description="Monotonic sequence for ordering/dedup")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="ISO 8601 UTC timestamp",
    )
    step_index: int | None = Field(default=None, description="1-based pipeline step position")
    total_steps: int | None = Field(default=None, description="Total pipeline steps")
    message: str | None = Field(default=None, description="Human-readable summary")
    details: dict[str, Any] | None = Field(default=None, description="Step-specific context")


class ProgressPublisher:
    """Fire-and-forget SQS FIFO publisher for progress events.

    When ``queue_url`` is ``None`` (local dev), all calls are silent no-ops.
    SQS errors are logged and swallowed so progress tracking never breaks
    the pipeline.
    """

    def __init__(self, sqs_client: Any, queue_url: str | None) -> None:
        self._sqs_client = sqs_client
        self._queue_url = queue_url

    @property
    def enabled(self) -> bool:
        """Whether the publisher will actually send messages."""
        return self._queue_url is not None

    def emit(self, event: ProgressEvent) -> None:
        """Publish a progress event to SQS FIFO.

        No-op when unconfigured.  Exceptions are caught and logged.
        """
        if not self._queue_url:
            return

        dedup_id = f"{event.job_id}:{event.step_name}:{event.sequence}"

        try:
            self._sqs_client.send_message(
                QueueUrl=self._queue_url,
                MessageBody=event.model_dump_json(),
                MessageGroupId=event.job_id,
                MessageDeduplicationId=dedup_id,
            )
        except Exception:
            logger.warning(
                "Failed to emit progress event",
                extra={
                    "job_id": event.job_id,
                    "step_name": event.step_name,
                    "sequence": event.sequence,
                    "status": event.status,
                },
                exc_info=True,
            )


def create_publisher(queue_url: str | None = None) -> ProgressPublisher:
    """Create a ProgressPublisher with fail-fast SQS config.

    Reads PROGRESS_QUEUE_URL from env if *queue_url* is not provided.
    Returns a no-op publisher when the URL is unset.
    """
    url = queue_url or os.environ.get("PROGRESS_QUEUE_URL")
    if not url:
        return ProgressPublisher(sqs_client=None, queue_url=None)

    sqs_client = boto3.client(
        "sqs",
        config=Config(
            connect_timeout=1,
            read_timeout=1,
            retries={"max_attempts": 1, "mode": "standard"},
        ),
    )
    return ProgressPublisher(sqs_client, url)
