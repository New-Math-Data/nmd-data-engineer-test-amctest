from __future__ import annotations

import json
import logging
import logging.config
import os
import sys
import time
from typing import Any
from typing import ClassVar

_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}
_LOG_FORMATS = {"text", "json"}
_configured = False


class JsonFormatter(logging.Formatter):
    """Minimal JSON formatter with UTC timestamps."""

    converter = time.gmtime

    extra_keys: ClassVar[set[str]] = {
        "job_id",
        "client_id",
        "duration_seconds",
        "cache_type",
        "pdf_hash",
        "cache_version",
        "textract_results_prefix",
        "cache_table",
        "source_prefix",
        "destination_prefix",
        "files",
        "total_pages",
        "total_blocks",
        "textract_s3_uri",
    }

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": self.formatTime(record, datefmt="%Y-%m-%dT%H:%M:%SZ"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        for k, v in record.__dict__.items():
            if k in self.extra_keys:
                payload[k] = v

        if record.exc_info:
            payload["exc_info"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


class TextFormatter(logging.Formatter):
    """Text formatter with UTC timestamps matching JSON output."""

    converter = time.gmtime

    def __init__(self) -> None:
        super().__init__(
            fmt="%(asctime)s %(levelname)s %(name)s - %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%SZ",
        )


class JobContextFilter(logging.Filter):
    """Injects job_id and client_id into every log record."""

    def __init__(self, job_id: str = "", client_id: str = "") -> None:
        super().__init__()
        self.job_id = job_id
        self.client_id = client_id

    def filter(self, record: logging.LogRecord) -> bool:
        record.job_id = self.job_id  # type: ignore[attr-defined]
        record.client_id = self.client_id  # type: ignore[attr-defined]
        return True


def bind_job_context(job_id: str, client_id: str) -> None:
    """Attach job context so all subsequent logs include job_id and client_id.

    Adds the filter to every handler on the root logger (shared by all loggers
    regardless of propagate setting) and to the root logger itself as a fallback.
    """
    ctx = JobContextFilter(job_id=job_id, client_id=client_id)
    root = logging.getLogger()

    # Attach to root logger
    root.filters = [f for f in root.filters if not isinstance(f, JobContextFilter)]
    root.addFilter(ctx)

    # Attach to all handlers — this is the key part, since named loggers
    # with propagate=False bypass root logger filters but still use handlers.
    for handler in root.handlers:
        handler.filters = [f for f in handler.filters if not isinstance(f, JobContextFilter)]
        handler.addFilter(ctx)


def _get_env(key: str, default: str, valid: set[str]) -> str:
    value = os.environ.get(key, default).strip()
    normalized = value.upper() if valid == _LOG_LEVELS else value.lower()
    return normalized if normalized in valid else default


def configure_logging(
    level: str | None = None,
    fmt: str | None = None,
    logger_prefix: str | None = None,
) -> None:
    """Configure application logging. Call once at startup."""
    global _configured
    if _configured:
        return
    _configured = True

    level = level or _get_env("APP_LOG_LEVEL", "INFO", _LOG_LEVELS)
    fmt = fmt or _get_env("APP_LOG_FORMAT", "text", _LOG_FORMATS)
    logger_prefix = logger_prefix or os.environ.get("APP_LOGGER_PREFIX", "src").strip()

    config: dict[str, Any] = {
        "version": 1,
        "disable_existing_loggers": False,
        "formatters": {
            "text": {"()": TextFormatter},
            "json": {"()": JsonFormatter},
        },
        "handlers": {
            "console": {
                "class": "logging.StreamHandler",
                "stream": sys.stdout,
                "formatter": fmt,
            }
        },
        "root": {"level": "WARNING", "handlers": ["console"]},
        "loggers": {
            # Application packages - use configured level
            logger_prefix: {"level": level, "handlers": ["console"], "propagate": False},
            # Validation harness - use configured level
            "validation_harness": {"level": level, "handlers": ["console"], "propagate": False},
            "__main__": {"level": level, "handlers": ["console"], "propagate": False},
            # Third-party packages - clamp to reduce noise
            "boto3": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "botocore": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "cryptography": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "urllib3": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "s3transfer": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "pydantic": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "pyyaml": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "pydantic-settings": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "rapidfuzz": {"level": "WARNING", "handlers": ["console"], "propagate": False},
            "pypdf": {"level": "WARNING", "handlers": ["console"], "propagate": False},
        },
    }

    logging.config.dictConfig(config)
