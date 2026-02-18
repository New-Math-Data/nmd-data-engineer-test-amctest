"""Tests for get_prompt_metadata() registry function."""

from __future__ import annotations

import pytest
from src.extractor.prompts import get_prompt_metadata
from src.extractor.prompts.versioning import ADSI_PROMPT_VERSION
from src.extractor.prompts.versioning import STATUS_PROMPT_VERSION
from src.schemas.enums import ReportFamily

CLAUDE_MODEL = "anthropic.claude-sonnet-4-20250514-v1:0"
NOVA_MODEL = "amazon.nova-premier-v1:0"


class TestGetPromptMetadata:
    def test_returns_expected_keys(self):
        meta = get_prompt_metadata(ReportFamily.ADSI, CLAUDE_MODEL, "standard")
        assert "prompt_version" in meta
        assert "system_prompt_hash" in meta
        assert "model_family" in meta
        assert "mode" in meta
        assert "report_family" in meta

    def test_adsi_version(self):
        meta = get_prompt_metadata(ReportFamily.ADSI, CLAUDE_MODEL, "standard")
        assert meta["prompt_version"] == ADSI_PROMPT_VERSION

    def test_status_version(self):
        meta = get_prompt_metadata(ReportFamily.STATUS, CLAUDE_MODEL, "standard")
        assert meta["prompt_version"] == STATUS_PROMPT_VERSION

    def test_model_family_claude(self):
        meta = get_prompt_metadata(ReportFamily.ADSI, CLAUDE_MODEL, "standard")
        assert meta["model_family"] == "claude"

    def test_model_family_nova(self):
        meta = get_prompt_metadata(ReportFamily.ADSI, NOVA_MODEL, "standard")
        assert meta["model_family"] == "nova"

    def test_hash_is_12_char_hex(self):
        meta = get_prompt_metadata(ReportFamily.ADSI, CLAUDE_MODEL, "standard")
        h = meta["system_prompt_hash"]
        assert len(h) == 12
        assert all(c in "0123456789abcdef" for c in h)

    def test_different_modes_different_hashes(self):
        std = get_prompt_metadata(ReportFamily.ADSI, CLAUDE_MODEL, "standard")
        hyb = get_prompt_metadata(ReportFamily.ADSI, CLAUDE_MODEL, "hybrid")
        assert std["system_prompt_hash"] != hyb["system_prompt_hash"]

    def test_different_families_different_hashes(self):
        adsi = get_prompt_metadata(ReportFamily.ADSI, CLAUDE_MODEL, "standard")
        status = get_prompt_metadata(ReportFamily.STATUS, CLAUDE_MODEL, "standard")
        assert adsi["system_prompt_hash"] != status["system_prompt_hash"]

    def test_invalid_mode_raises(self):
        with pytest.raises(ValueError):
            get_prompt_metadata(ReportFamily.ADSI, CLAUDE_MODEL, "invalid")

    def test_not_implemented_raises(self):
        with pytest.raises(NotImplementedError):
            get_prompt_metadata(ReportFamily.ADSI, NOVA_MODEL, "multi_page")
