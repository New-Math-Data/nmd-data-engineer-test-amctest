"""Hashing helpers."""

from __future__ import annotations

import hashlib
from contextlib import suppress
from typing import BinaryIO


def compute_sha256_from_stream(stream: BinaryIO, chunk_size: int = 1024 * 1024) -> str:
    """Compute SHA-256 for a binary stream."""
    original_pos: int | None = None
    if hasattr(stream, "seekable") and stream.seekable():
        try:
            original_pos = stream.tell()
            stream.seek(0)
        except Exception:
            original_pos = None
    hasher = hashlib.sha256()
    while True:
        chunk = stream.read(chunk_size)
        if not chunk:
            break
        hasher.update(chunk)
    if original_pos is not None:
        with suppress(Exception):
            stream.seek(original_pos)
    return hasher.hexdigest()
