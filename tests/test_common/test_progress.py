"""Tests for job progress tracking module."""

from __future__ import annotations

import json
from unittest.mock import MagicMock
from unittest.mock import patch

from src.common.progress import STEP_INDEX
from src.common.progress import TOTAL_PIPELINE_STEPS
from src.common.progress import JobStatus
from src.common.progress import PipelineStep
from src.common.progress import ProgressEvent
from src.common.progress import ProgressPublisher
from src.common.progress import completed_seq
from src.common.progress import create_publisher
from src.common.progress import failed_seq
from src.common.progress import started_seq


class TestJobStatus:
    """Verify enum values match the documented schema."""

    def test_enum_values(self) -> None:
        assert JobStatus.STARTED == "STARTED"
        assert JobStatus.COMPLETED == "COMPLETED"
        assert JobStatus.FAILED == "FAILED"

    def test_total_pipeline_steps(self) -> None:
        assert TOTAL_PIPELINE_STEPS == 7


class TestPipelineStep:
    """Verify pipeline step enum and helpers."""

    def test_step_names(self) -> None:
        assert PipelineStep.PREPROCESS == "Preprocess"
        assert PipelineStep.CLASSIFY_REPORT == "ClassifyReport"
        assert PipelineStep.TEXTRACT == "Textract"
        assert PipelineStep.BUILD_MANIFEST == "BuildManifest"
        assert PipelineStep.SPLIT_BATCHES == "SplitBatches"
        assert PipelineStep.PROCESS_BATCHES == "ProcessBatches"
        assert PipelineStep.AGGREGATE_RESULTS == "AggregateResults"

    def test_all_steps_have_index(self) -> None:
        for step in PipelineStep:
            assert step in STEP_INDEX

    def test_sequence_helpers(self) -> None:
        assert started_seq(PipelineStep.PREPROCESS) == 11
        assert completed_seq(PipelineStep.PREPROCESS) == 12
        assert failed_seq(PipelineStep.PREPROCESS) == 19

        assert started_seq(PipelineStep.CLASSIFY_REPORT) == 21
        assert completed_seq(PipelineStep.CLASSIFY_REPORT) == 22
        assert failed_seq(PipelineStep.CLASSIFY_REPORT) == 29

        assert started_seq(PipelineStep.TEXTRACT) == 31
        assert completed_seq(PipelineStep.TEXTRACT) == 32
        assert failed_seq(PipelineStep.TEXTRACT) == 39

        assert started_seq(PipelineStep.AGGREGATE_RESULTS) == 71
        assert completed_seq(PipelineStep.AGGREGATE_RESULTS) == 72
        assert failed_seq(PipelineStep.AGGREGATE_RESULTS) == 79

    def test_sequences_are_unique(self) -> None:
        all_seqs = set()
        for step in PipelineStep:
            seqs = {started_seq(step), completed_seq(step), failed_seq(step)}
            assert not seqs & all_seqs, f"Duplicate sequences for {step}"
            all_seqs |= seqs


class TestProgressEvent:
    """Verify model validation and serialization."""

    def test_minimal_event(self) -> None:
        event = ProgressEvent(
            job_id="job-123",
            client_id="acme",
            status=JobStatus.STARTED,
            step_name="Preprocess",
            sequence=11,
        )
        assert event.job_id == "job-123"
        assert event.client_id == "acme"
        assert event.status == JobStatus.STARTED
        assert event.step_name == "Preprocess"
        assert event.sequence == 11
        assert event.timestamp  # auto-generated
        assert event.step_index is None
        assert event.total_steps is None
        assert event.message is None
        assert event.details is None

    def test_full_event(self) -> None:
        event = ProgressEvent(
            job_id="job-456",
            client_id="acme",
            status=JobStatus.COMPLETED,
            step_name="BuildManifest",
            sequence=42,
            step_index=4,
            total_steps=7,
            message="Manifest built: 100 pages",
            details={"total_pages": 100, "page_count_verified": True},
        )
        assert event.step_index == 4
        assert event.total_steps == 7
        assert event.message == "Manifest built: 100 pages"
        assert event.details == {"total_pages": 100, "page_count_verified": True}

    def test_json_serialization(self) -> None:
        event = ProgressEvent(
            job_id="job-789",
            client_id="acme",
            status=JobStatus.COMPLETED,
            step_name="AggregateResults",
            sequence=62,
            timestamp="2026-02-06T12:00:00+00:00",
        )
        data = json.loads(event.model_dump_json())
        assert data["job_id"] == "job-789"
        assert data["status"] == "COMPLETED"
        assert data["sequence"] == 62
        assert data["timestamp"] == "2026-02-06T12:00:00+00:00"

    def test_timestamp_auto_generated(self) -> None:
        event = ProgressEvent(
            job_id="j",
            client_id="c",
            status=JobStatus.STARTED,
            step_name="Textract",
            sequence=21,
        )
        assert "T" in event.timestamp  # ISO 8601 format


class TestProgressPublisher:
    """Verify publisher behavior with mocked SQS client."""

    def test_emit_sends_message(self) -> None:
        mock_sqs = MagicMock()
        publisher = ProgressPublisher(mock_sqs, "https://sqs.us-west-2.amazonaws.com/queue.fifo")

        event = ProgressEvent(
            job_id="job-123",
            client_id="acme",
            status=JobStatus.COMPLETED,
            step_name="BuildManifest",
            sequence=32,
        )
        publisher.emit(event)

        mock_sqs.send_message.assert_called_once()
        call_kwargs = mock_sqs.send_message.call_args.kwargs
        assert call_kwargs["QueueUrl"] == "https://sqs.us-west-2.amazonaws.com/queue.fifo"
        assert call_kwargs["MessageGroupId"] == "job-123"
        assert call_kwargs["MessageDeduplicationId"] == "job-123:BuildManifest:32"

        # Verify the body is valid JSON matching the event
        body = json.loads(call_kwargs["MessageBody"])
        assert body["job_id"] == "job-123"
        assert body["status"] == "COMPLETED"
        assert body["step_name"] == "BuildManifest"

    def test_noop_when_queue_url_is_none(self) -> None:
        mock_sqs = MagicMock()
        publisher = ProgressPublisher(mock_sqs, None)

        event = ProgressEvent(
            job_id="job-123",
            client_id="acme",
            status=JobStatus.STARTED,
            step_name="Preprocess",
            sequence=11,
        )
        publisher.emit(event)

        mock_sqs.send_message.assert_not_called()

    def test_enabled_property(self) -> None:
        assert ProgressPublisher(MagicMock(), "https://queue.fifo").enabled is True
        assert ProgressPublisher(MagicMock(), None).enabled is False

    def test_fire_and_forget_on_sqs_error(self) -> None:
        """SQS failures must be swallowed - never break the pipeline."""
        mock_sqs = MagicMock()
        mock_sqs.send_message.side_effect = RuntimeError("SQS unavailable")
        publisher = ProgressPublisher(mock_sqs, "https://queue.fifo")

        event = ProgressEvent(
            job_id="job-123",
            client_id="acme",
            status=JobStatus.STARTED,
            step_name="Textract",
            sequence=21,
        )

        # Must not raise
        with patch("src.common.progress.logger") as mock_logger:
            publisher.emit(event)
            mock_logger.warning.assert_called_once()

    def test_dedup_id_format(self) -> None:
        """Verify dedup ID follows {job_id}:{step_name}:{sequence} pattern."""
        mock_sqs = MagicMock()
        publisher = ProgressPublisher(mock_sqs, "https://queue.fifo")

        event = ProgressEvent(
            job_id="job-abc",
            client_id="acme",
            status=JobStatus.COMPLETED,
            step_name="SplitBatches",
            sequence=42,
        )
        publisher.emit(event)
        dedup_id = mock_sqs.send_message.call_args.kwargs["MessageDeduplicationId"]
        assert dedup_id == "job-abc:SplitBatches:42"

    def test_retried_task_produces_same_dedup_id(self) -> None:
        """Same step + sequence always produces the same dedup ID (retry safety)."""
        mock_sqs = MagicMock()
        publisher = ProgressPublisher(mock_sqs, "https://queue.fifo")

        for _ in range(3):  # Simulate 3 retries
            event = ProgressEvent(
                job_id="job-retry",
                client_id="acme",
                status=JobStatus.COMPLETED,
                step_name="Textract",
                sequence=22,
                timestamp="2026-02-06T12:00:00+00:00",
            )
            publisher.emit(event)

        dedup_ids = [
            call.kwargs["MessageDeduplicationId"] for call in mock_sqs.send_message.call_args_list
        ]
        assert len(set(dedup_ids)) == 1  # All identical
        assert dedup_ids[0] == "job-retry:Textract:22"


class TestCreatePublisher:
    """Verify the create_publisher factory."""

    def test_disabled_when_no_url(self) -> None:
        with patch.dict("os.environ", {}, clear=True):
            pub = create_publisher()
            assert pub.enabled is False

    def test_disabled_when_explicit_none(self) -> None:
        pub = create_publisher(None)
        assert pub.enabled is False

    def test_enabled_when_url_provided(self) -> None:
        with patch("src.common.progress.boto3") as mock_boto3:
            mock_boto3.client.return_value = MagicMock()
            pub = create_publisher("https://sqs.us-east-1.amazonaws.com/queue.fifo")
            assert pub.enabled is True
            mock_boto3.client.assert_called_once()

    def test_reads_env_when_no_arg(self) -> None:
        with patch.dict("os.environ", {"PROGRESS_QUEUE_URL": "https://queue.fifo"}):  # noqa: SIM117
            with patch("src.common.progress.boto3") as mock_boto3:
                mock_boto3.client.return_value = MagicMock()
                pub = create_publisher()
                assert pub.enabled is True
