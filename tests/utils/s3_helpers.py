"""Helpers for building mocked S3 responses in tests."""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any


def make_s3_body(payload: Any) -> dict[str, Any]:
    """Create a boto3-style get_object response Body for payloads."""
    if isinstance(payload, BytesIO):
        return {"Body": payload}

    if isinstance(payload, bytes):
        data = payload
    elif isinstance(payload, str):
        data = payload.encode()
    else:
        data = json.dumps(payload).encode()

    return {"Body": BytesIO(data)}
