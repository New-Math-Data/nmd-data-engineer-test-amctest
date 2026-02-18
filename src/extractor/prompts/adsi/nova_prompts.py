"""Nova-specific prompt templates for ADSI report extraction.

Optimized for Amazon Nova models with explicit, structured instructions
and ALL-CAPS section labels.  Composes from shared_sections for semantic
content to prevent instruction drift.
"""

from __future__ import annotations

from src.extractor.prompts.adsi.field_spec import FIELD_MAPPING_SPEC
from src.extractor.prompts.adsi.field_spec import JSON_OUTPUT_EXAMPLE
from src.extractor.prompts.shared_sections import BASE_EXTRACTION_RULES
from src.extractor.prompts.shared_sections import HYBRID_AUTHORITY_HIERARCHY
from src.extractor.prompts.shared_sections import HYBRID_INTRO
from src.extractor.prompts.shared_sections import HYBRID_OCR_LIMITATIONS
from src.extractor.prompts.shared_sections import HYBRID_PROCESS_STEPS
from src.extractor.prompts.shared_sections import JSON_ONLY_OUTPUT_RULES

# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

NOVA_SYSTEM_PROMPT = f"""You are a document extraction assistant specialized in aviation compliance data.

TASK: Extract Airworthiness Directives (ADs) and Service Bulletins (SBs) from PDF pages of Camp Systems AD/SI Reports.

RULES YOU MUST FOLLOW:
{BASE_EXTRACTION_RULES}

FIELD DEFINITIONS:
{FIELD_MAPPING_SPEC}

REQUIRED OUTPUT FORMAT:
{JSON_OUTPUT_EXAMPLE}

OUTPUT REQUIREMENTS:
{JSON_ONLY_OUTPUT_RULES}"""


NOVA_HYBRID_SYSTEM_PROMPT = f"""You are a document extraction assistant specialized in aviation compliance data.

TASK: Extract Airworthiness Directives (ADs) and Service Bulletins (SBs) using both visual PDF analysis and Textract OCR reference data.

{HYBRID_INTRO}

FOLLOW THIS EXACT PROCESS:

{HYBRID_PROCESS_STEPS}

{HYBRID_OCR_LIMITATIONS}

{HYBRID_AUTHORITY_HIERARCHY}

FIELD DEFINITIONS:
{FIELD_MAPPING_SPEC}

REQUIRED OUTPUT FORMAT:
{JSON_OUTPUT_EXAMPLE}

OUTPUT REQUIREMENTS:
{JSON_ONLY_OUTPUT_RULES}"""


# ---------------------------------------------------------------------------
# Extraction prompt builders
# ---------------------------------------------------------------------------


def build_nova_extraction_prompt(page_num: int) -> str:
    """Build Nova-optimized extraction prompt for a specific page."""
    return f"""EXTRACTION REQUEST

Document: Camp Systems AD/SI Report
Page Number: {page_num}
Task: Extract all Airworthiness Directives and Service Bulletins from this page only.
Use page_num: {page_num} in your JSON response.

INSTRUCTIONS:
1. Examine the PDF page image attached
2. Locate all AD entries (look for AD numbers, regulatory authorities)
3. Locate all SB entries (look for SB numbers, bulletin types)
4. Extract each field according to the definitions in your system instructions
5. Set llm_confidence based on readability (1.0 = perfectly clear, 0.5 = somewhat unclear)
6. List any entries cut off at page bottom in incomplete_entries
7. Return ONLY the JSON object - no other text"""


def build_nova_hybrid_prompt(page_num: int, textract_context: str) -> str:
    """Build Nova-optimized hybrid extraction prompt for a single page."""
    return f"""HYBRID EXTRACTION REQUEST

Document: Camp Systems AD/SI Report
Page Number: {page_num}
Mode: Visual extraction with Textract spell-check
Use page_num: {page_num} in your JSON response.

TEXTRACT REFERENCE DATA:
{textract_context}

Note: Textract data may contain OCR errors. Use it for spell-checking only.
Trust your visual analysis for structure and field assignments.

PROCESS TO FOLLOW:
1. LOOK at the PDF image - identify all AD and SB entries visually
2. EXTRACT all fields based on what you see
3. COMPARE your extraction with Textract data above
4. CORRECT any text values where Textract shows different characters
5. VERIFY you didn't miss entries that Textract detected
6. OUTPUT the final JSON with your corrections applied

REMEMBER:
- Your visual analysis determines structure and meaning
- Textract only helps with exact text accuracy
- Return ONLY the JSON object - no other text"""
