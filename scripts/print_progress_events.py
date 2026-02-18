"""Print sample SQS progress events for each pipeline step as formatted JSON."""

import json

from src.common.progress import (
    JobStatus,
    PipelineStep,
    ProgressEvent,
    STEP_INDEX,
    TOTAL_PIPELINE_STEPS,
    completed_seq,
    failed_seq,
    started_seq,
)

JOB_ID = "01JM8K9X2VBCDEF0123456789"
CLIENT_ID = "client-acme-aircraft"


def _event(
    step: PipelineStep,
    status: JobStatus,
    *,
    message: str | None = None,
    details: dict | None = None,
) -> ProgressEvent:
    seq_fn = {
        JobStatus.STARTED: started_seq,
        JobStatus.COMPLETED: completed_seq,
        JobStatus.FAILED: failed_seq,
    }
    return ProgressEvent(
        job_id=JOB_ID,
        client_id=CLIENT_ID,
        status=status,
        step_name=step.value,
        sequence=seq_fn[status](step),
        step_index=STEP_INDEX[step],
        total_steps=TOTAL_PIPELINE_STEPS,
        message=message,
        details=details,
    )


# Build a realistic sequence of events for a successful pipeline run
events: list[ProgressEvent] = []

for step, msg_started, msg_completed, details in [
    (
        PipelineStep.PREPROCESS,
        "Preprocessing uploaded document",
        "Document preprocessed successfully",
        {"s3_key": "uploads/acme/report-2024.pdf", "file_size_mb": 12.4},
    ),
    (
        PipelineStep.CLASSIFY_REPORT,
        "Classifying report family",
        "Report classified",
        {"report_family": "status", "confidence": 0.97},
    ),
    (
        PipelineStep.TEXTRACT,
        "Running Textract OCR",
        "Textract complete",
        {"total_pages": 42, "pages_processed": 42},
    ),
    (
        PipelineStep.BUILD_MANIFEST,
        "Building extraction manifest",
        "Manifest built",
        {"page_ranges": ["1-15", "16-30", "31-42"]},
    ),
    (
        PipelineStep.SPLIT_BATCHES,
        "Splitting into extraction batches",
        "Batches created",
        {"batch_count": 3},
    ),
    (
        PipelineStep.PROCESS_BATCHES,
        "Processing extraction batches",
        "All batches processed",
        {"batches_succeeded": 3, "batches_failed": 0},
    ),
    (
        PipelineStep.AGGREGATE_RESULTS,
        "Aggregating batch results",
        "Extraction complete",
        {"total_records": 87, "records_flagged": 4},
    ),
]:
    events.append(_event(step, JobStatus.STARTED, message=msg_started))
    events.append(_event(step, JobStatus.COMPLETED, message=msg_completed, details=details))

# Add one example of a failed event
failed_event = _event(
    PipelineStep.TEXTRACT,
    JobStatus.FAILED,
    message="Textract job timed out after 300s",
    details={"error": "TextractTimeout", "textract_job_id": "abc123def456"},
)

if __name__ == "__main__":
    print("=" * 60)
    print("SUCCESSFUL PIPELINE RUN - Progress Events")
    print("=" * 60)
    for event in events:
        print(json.dumps(event.model_dump(mode="json", exclude_none=True), indent=2))
        print()

    print("=" * 60)
    print("EXAMPLE FAILURE EVENT")
    print("=" * 60)
    print(json.dumps(failed_event.model_dump(mode="json", exclude_none=True), indent=2))
