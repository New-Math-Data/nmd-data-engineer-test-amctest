"""Tests for shared instruction sections used across prompt variants."""

from __future__ import annotations

from src.extractor.prompts.shared_sections import BASE_EXTRACTION_RULES
from src.extractor.prompts.shared_sections import HYBRID_AUTHORITY_HIERARCHY
from src.extractor.prompts.shared_sections import HYBRID_INTRO
from src.extractor.prompts.shared_sections import HYBRID_OCR_LIMITATIONS
from src.extractor.prompts.shared_sections import HYBRID_PROCESS_STEPS
from src.extractor.prompts.shared_sections import JSON_ONLY_OUTPUT_RULES
from src.extractor.prompts.shared_sections import MULTI_PAGE_OUTPUT_RULES
from src.extractor.prompts.shared_sections import MULTI_PAGE_RULES


class TestBaseExtractionRules:
    def test_contains_llm_confidence(self):
        assert "llm_confidence" in BASE_EXTRACTION_RULES

    def test_contains_null_guidance(self):
        assert "null" in BASE_EXTRACTION_RULES

    def test_contains_case_sensitivity_rule(self):
        assert "case sensitivity" in BASE_EXTRACTION_RULES.lower()

    def test_does_not_contain_adsi_specific_values(self):
        """Base rules must not leak ADSI domain concepts."""
        assert "FAA" not in BASE_EXTRACTION_RULES
        assert "TCCA" not in BASE_EXTRACTION_RULES
        assert "Complied With" not in BASE_EXTRACTION_RULES
        assert "Mandatory" not in BASE_EXTRACTION_RULES
        assert "Method of Compliance" not in BASE_EXTRACTION_RULES

    def test_does_not_contain_status_specific_values(self):
        """Base rules must not leak status domain concepts."""
        assert "inspection_name" not in BASE_EXTRACTION_RULES
        assert "component_name" not in BASE_EXTRACTION_RULES
        assert "life_limited" not in BASE_EXTRACTION_RULES


class TestHybridSections:
    def test_intro_mentions_textract(self):
        assert "Textract" in HYBRID_INTRO

    def test_process_has_four_steps(self):
        assert "STEP 1" in HYBRID_PROCESS_STEPS
        assert "STEP 2" in HYBRID_PROCESS_STEPS
        assert "STEP 3" in HYBRID_PROCESS_STEPS
        assert "STEP 4" in HYBRID_PROCESS_STEPS

    def test_process_steps_domain_neutral(self):
        """Hybrid steps must not reference ADSI-specific concepts."""
        assert "compliance status" not in HYBRID_PROCESS_STEPS.lower()
        assert "method of compliance" not in HYBRID_PROCESS_STEPS.lower()

    def test_authority_hierarchy_tiers(self):
        assert "Structure" in HYBRID_AUTHORITY_HIERARCHY
        assert "Text Content" in HYBRID_AUTHORITY_HIERARCHY
        assert "Completeness" in HYBRID_AUTHORITY_HIERARCHY

    def test_authority_hierarchy_domain_neutral(self):
        assert "compliance inference" not in HYBRID_AUTHORITY_HIERARCHY

    def test_ocr_limitations_present(self):
        assert "Case sensitivity" in HYBRID_OCR_LIMITATIONS
        assert "Field misalignment" in HYBRID_OCR_LIMITATIONS

    def test_ocr_limitations_domain_neutral(self):
        assert "compliance status" not in HYBRID_OCR_LIMITATIONS


class TestOutputRules:
    def test_json_only_rules_include_no_markdown(self):
        assert "markdown code blocks" in JSON_ONLY_OUTPUT_RULES

    def test_multi_page_mentions_pages_array(self):
        assert "pages" in MULTI_PAGE_OUTPUT_RULES

    def test_multi_page_rules_mention_page_number(self):
        assert "page number" in MULTI_PAGE_RULES
