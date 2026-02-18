"""Tests for hashing helpers."""

from __future__ import annotations

import hashlib
import io

from src.common.hashing import compute_sha256_from_stream


def test_compute_sha256_from_stream_matches_hashlib() -> None:
    data = b"sample-pdf-bytes"
    expected = hashlib.sha256(data).hexdigest()
    result = compute_sha256_from_stream(io.BytesIO(data))
    assert result == expected
