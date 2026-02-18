"""Tests for prompt versioning utilities."""

from __future__ import annotations

import pytest
from src.extractor.prompts.versioning import ADSI_PROMPT_VERSION
from src.extractor.prompts.versioning import STATUS_PROMPT_VERSION
from src.extractor.prompts.versioning import compute_prompt_hash
from src.extractor.prompts.versioning import get_prompt_version
from src.schemas.enums import ReportFamily


class TestGetPromptVersion:
    def test_adsi_returns_version(self):
        assert get_prompt_version(ReportFamily.ADSI) == ADSI_PROMPT_VERSION

    def test_status_returns_version(self):
        assert get_prompt_version(ReportFamily.STATUS) == STATUS_PROMPT_VERSION

    def test_unknown_family_raises(self):
        """Should raise ValueError, not silently return 'unknown'."""
        with pytest.raises(ValueError, match="No prompt version registered"):
            get_prompt_version("nonexistent")  # type: ignore[arg-type]


class TestComputePromptHash:
    def test_returns_12_char_hex(self):
        h = compute_prompt_hash("hello world")
        assert len(h) == 12
        assert all(c in "0123456789abcdef" for c in h)

    def test_deterministic(self):
        a = compute_prompt_hash("same text")
        b = compute_prompt_hash("same text")
        assert a == b

    def test_different_input_different_hash(self):
        a = compute_prompt_hash("text one")
        b = compute_prompt_hash("text two")
        assert a != b

    def test_empty_string(self):
        h = compute_prompt_hash("")
        assert len(h) == 12
