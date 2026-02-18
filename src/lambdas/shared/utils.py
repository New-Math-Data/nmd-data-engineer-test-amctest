"""Shared utilities for Lambda handlers."""

from __future__ import annotations

import logging
import os

from src.common.logging import JsonFormatter


def parse_s3_uri(s3_uri: str) -> tuple[str, str]:
    """Parse S3 URI into bucket and key."""
    if not s3_uri.startswith("s3://"):
        raise ValueError(f"Invalid S3 URI: {s3_uri}")
    parts = s3_uri[5:].split("/", 1)
    return parts[0], parts[1] if len(parts) > 1 else ""


def configure_lambda_logging() -> logging.Logger:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)

    # If no handler exists (local runs/tests), attach one with JSON formatting.
    if not root.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(JsonFormatter())
        root.addHandler(handler)
    else:
        # Lambda runtime provides a handler — replace its formatter with JSON.
        for handler in root.handlers:
            handler.setFormatter(JsonFormatter())

    return logging.getLogger(__name__)
