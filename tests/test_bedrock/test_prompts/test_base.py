"""Tests for bedrock utilities (get_model_family) and extractor prompt content."""

from __future__ import annotations

import json

import pytest
from src.bedrock.utils import get_model_family
from src.extractor.prompts.adsi.field_spec import FIELD_MAPPING_SPEC
from src.extractor.prompts.adsi.field_spec import JSON_OUTPUT_EXAMPLE
from src.extractor.prompts.base import format_json_output_example


class TestGetModelFamily:
    """Tests for get_model_family() function."""

    def test_claude_sonnet_4_returns_claude(self):
        assert get_model_family("anthropic.claude-sonnet-4-20250514-v1:0") == "claude"

    def test_claude_opus_4_returns_claude(self):
        assert get_model_family("anthropic.claude-opus-4-20250514-v1:0") == "claude"

    def test_claude_3_5_sonnet_returns_claude(self):
        assert get_model_family("anthropic.claude-3-5-sonnet-20241022-v2:0") == "claude"

    def test_claude_3_haiku_returns_claude(self):
        assert get_model_family("anthropic.claude-3-haiku-20240307-v1:0") == "claude"

    def test_nova_premier_returns_nova(self):
        assert get_model_family("amazon.nova-premier-v1:0") == "nova"

    def test_nova_premier_us_prefix_returns_nova(self):
        assert get_model_family("us.amazon.nova-premier-v1:0") == "nova"

    def test_nova_pro_returns_nova(self):
        assert get_model_family("amazon.nova-pro-v1:0") == "nova"

    def test_nova_lite_returns_nova(self):
        assert get_model_family("amazon.nova-lite-v1:0") == "nova"

    def test_unknown_model_raises_value_error(self):
        with pytest.raises(ValueError, match="Unknown model family"):
            get_model_family("mistral.mistral-large-v1:0")

    def test_empty_model_id_raises_value_error(self):
        with pytest.raises(ValueError, match="Unknown model family"):
            get_model_family("")

    def test_partial_match_not_enough(self):
        with pytest.raises(ValueError, match="Unknown model family"):
            get_model_family("claude-sonnet-4-20250514-v1:0")

    def test_case_sensitivity(self):
        with pytest.raises(ValueError, match="Unknown model family"):
            get_model_family("ANTHROPIC.CLAUDE-SONNET-4")

    @pytest.mark.parametrize(
        "model_id",
        [
            "anthropic.claude-sonnet-4-20250514-v1:0",
            "anthropic.claude-opus-4-20250514-v1:0",
            "anthropic.claude-3-5-sonnet-20241022-v2:0",
        ],
    )
    def test_various_claude_models(self, model_id: str):
        assert get_model_family(model_id) == "claude"

    @pytest.mark.parametrize(
        "model_id",
        [
            "amazon.nova-premier-v1:0",
            "amazon.nova-pro-v1:0",
            "amazon.nova-lite-v1:0",
            "us.amazon.nova-premier-v1:0",
            "us.amazon.nova-pro-v1:0",
            "us.amazon.nova-lite-v1:0",
        ],
    )
    def test_various_nova_models(self, model_id: str):
        assert get_model_family(model_id) == "nova"


class TestFormatJsonOutputExample:
    """Tests for format_json_output_example() function."""

    def test_page_num_substitution(self):
        result = format_json_output_example(5)
        assert '"page_num": 5' in result

    def test_output_is_valid_json(self):
        result = format_json_output_example(1)
        parsed = json.loads(result)
        assert isinstance(parsed, dict)

    def test_json_structure_preserved(self):
        result = format_json_output_example(1)
        parsed = json.loads(result)
        assert "page_num" in parsed
        assert "ads" in parsed
        assert "sbs" in parsed
        assert "incomplete_entries" in parsed

    def test_ads_structure(self):
        result = format_json_output_example(1)
        parsed = json.loads(result)
        assert len(parsed["ads"]) > 0
        ad = parsed["ads"][0]
        assert "ad_number" in ad
        assert "regulatory_authority" in ad

    def test_sbs_structure(self):
        result = format_json_output_example(1)
        parsed = json.loads(result)
        assert len(parsed["sbs"]) > 0
        sb = parsed["sbs"][0]
        assert "sb_number" in sb
        assert "sb_type" in sb


class TestFieldMappingSpec:
    """Tests for FIELD_MAPPING_SPEC constant."""

    def test_contains_ad_section(self):
        assert "Airworthiness Directives" in FIELD_MAPPING_SPEC

    def test_contains_ad_fields(self):
        assert "ad_number" in FIELD_MAPPING_SPEC
        assert "regulatory_authority" in FIELD_MAPPING_SPEC
        assert "compliance_status" in FIELD_MAPPING_SPEC

    def test_contains_sb_section(self):
        assert "Service Bulletins" in FIELD_MAPPING_SPEC

    def test_contains_sb_fields(self):
        assert "sb_number" in FIELD_MAPPING_SPEC
        assert "sb_type" in FIELD_MAPPING_SPEC

    def test_contains_case_sensitivity_note(self):
        assert "CASE SENSITIVE" in FIELD_MAPPING_SPEC or "Case sensitivity" in FIELD_MAPPING_SPEC

    def test_contains_regulatory_authorities(self):
        assert "FAA" in FIELD_MAPPING_SPEC
        assert "EASA" in FIELD_MAPPING_SPEC
        assert "TCCA" in FIELD_MAPPING_SPEC

    def test_contains_compliance_status_values(self):
        assert "Complied With" in FIELD_MAPPING_SPEC
        assert "Open" in FIELD_MAPPING_SPEC
        assert "N/A" in FIELD_MAPPING_SPEC


class TestJsonOutputExample:
    """Tests for JSON_OUTPUT_EXAMPLE constant."""

    def test_contains_placeholder(self):
        assert "{page_num}" in JSON_OUTPUT_EXAMPLE

    def test_is_template(self):
        with pytest.raises(json.JSONDecodeError):
            json.loads(JSON_OUTPUT_EXAMPLE)
