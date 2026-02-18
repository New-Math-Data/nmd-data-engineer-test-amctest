"""Resolve output paths from an S3 input key."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any
from typing import TypedDict

from src.common.logging import bind_job_context
from src.common.progress import TOTAL_PIPELINE_STEPS
from src.common.progress import JobStatus
from src.common.progress import ProgressEvent
from src.common.progress import create_publisher
from src.lambdas.shared.utils import configure_lambda_logging

# ULID validation: Crockford's Base32 (0-9, A-Z excluding I, L, O, U)
# First char constrained to 0-7 (timestamp overflow protection)
_ULID_PATTERN = re.compile(r"^[0-7][0-9A-HJKMNP-TV-Z]{25}$", re.IGNORECASE)

logger = configure_lambda_logging()
publisher = create_publisher()


def _is_valid_ulid(value: str) -> bool:
    """Check if string is a valid ULID format."""
    return bool(_ULID_PATTERN.match(value))


class ResolverOutput(TypedDict):
    bucket: str
    key: str
    report_id: str
    relative_path: str
    output_s3_prefix: str
    cached_results_prefix: str
    bluetail_job_id: str
    client_id: str
    max_concurrency_cap: int | None


@dataclass(frozen=True)
class JobPaths:
    bucket: str
    client_id: str
    job_id: str

    def __post_init__(self) -> None:
        if not self.bucket or not self.bucket.strip():
            raise ValueError("bucket must be non-empty")
        if not self.client_id or not self.client_id.strip():
            raise ValueError("client_id must be non-empty")
        if not self.job_id or not self.job_id.strip():
            raise ValueError("job_id must be non-empty")
        # TODO: Enable ULID validation when testing against real system
        # if not _is_valid_ulid(self.job_id):
        #     raise ValueError(f"job_id must be a valid ULID: {self.job_id}")

    @property
    def input_prefix(self) -> str:
        return f"s3://{self.bucket}/{self.client_id}/{self.job_id}/input"

    @property
    def cached_results_prefix(self) -> str:
        return f"s3://{self.bucket}/{self.client_id}/{self.job_id}/cached-results"

    @property
    def output_prefix(self) -> str:
        return f"s3://{self.bucket}/{self.client_id}/{self.job_id}/output"


def parse_input_key(bucket: str, key: str) -> tuple[JobPaths, str]:
    parts = key.split("/")
    if "input" not in parts:
        raise ValueError(f"Input key must contain 'input': {key}")
    input_index = parts.index("input")
    if input_index < 2:
        raise ValueError(f"Input key must include client_id/job_id: {key}")
    client_id = parts[input_index - 2]
    job_id = parts[input_index - 1]
    relative_path = "/".join(parts[input_index + 1 :])
    return JobPaths(bucket=bucket, client_id=client_id, job_id=job_id), relative_path


def handler(event: dict[str, Any], _context: Any) -> ResolverOutput:
    """Resolve output prefix and relative path from input key."""
    key = event["key"]
    bucket = event.get("bucket")
    if not bucket:
        raise ValueError("Missing bucket in event")

    job_paths, relative_path = parse_input_key(bucket, key)
    bind_job_context(job_paths.job_id, job_paths.client_id)
    logger.info(
        "Resolved output prefix bucket=%s key=%s relative_path=%s",
        bucket,
        key,
        relative_path,
    )
    publisher.emit(
        ProgressEvent(
            job_id=job_paths.job_id,
            client_id=job_paths.client_id,
            status=JobStatus.STARTED,
            step_name="Preprocess",
            sequence=11,
            step_index=1,
            total_steps=TOTAL_PIPELINE_STEPS,
            message="Pipeline started",
        )
    )

    result: ResolverOutput = {
        "bucket": bucket,
        "key": key,
        "max_concurrency_cap": event.get("max_concurrency_cap"),
        "report_id": key,
        "relative_path": relative_path,
        "output_s3_prefix": job_paths.output_prefix,
        "cached_results_prefix": job_paths.cached_results_prefix,
        "bluetail_job_id": job_paths.job_id,
        "client_id": job_paths.client_id,
    }

    publisher.emit(
        ProgressEvent(
            job_id=job_paths.job_id,
            client_id=job_paths.client_id,
            status=JobStatus.COMPLETED,
            step_name="Preprocess",
            sequence=12,
            step_index=1,
            total_steps=TOTAL_PIPELINE_STEPS,
            message="Preprocessing complete",
        )
    )

    return result
