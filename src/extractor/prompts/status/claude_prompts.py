"""Claude-specific prompt templates for Status report extraction.

Optimized for Anthropic Claude models with conversational tone
and markdown formatting.  Composes from shared_sections for semantic
content to prevent instruction drift.
"""

from __future__ import annotations

from src.extractor.prompts.shared_sections import BASE_EXTRACTION_RULES
from src.extractor.prompts.shared_sections import HYBRID_AUTHORITY_HIERARCHY
from src.extractor.prompts.shared_sections import HYBRID_INTRO
from src.extractor.prompts.shared_sections import HYBRID_OCR_LIMITATIONS
from src.extractor.prompts.shared_sections import HYBRID_PROCESS_STEPS
from src.extractor.prompts.shared_sections import JSON_ONLY_OUTPUT_RULES
from src.extractor.prompts.shared_sections import MULTI_PAGE_OUTPUT_RULES
from src.extractor.prompts.shared_sections import MULTI_PAGE_RULES
from src.extractor.prompts.status.field_spec import FIELD_MAPPING_SPEC
from src.extractor.prompts.status.field_spec import JSON_OUTPUT_EXAMPLE
from src.extractor.prompts.status.field_spec import MULTI_PAGE_JSON_OUTPUT_EXAMPLE

# ---------------------------------------------------------------------------
# System prompts
# ---------------------------------------------------------------------------

CLAUDE_SYSTEM_PROMPT = f"""You are an expert at extracting structured aviation compliance data from Status Reports (Camp, Veryon, Traxxall).

Your task is to extract ADs, SBs, Inspections, Components, and Other items from PDF pages with high accuracy.

Key Instructions:
{BASE_EXTRACTION_RULES}

{FIELD_MAPPING_SPEC}

Output Format (JSON):
{JSON_OUTPUT_EXAMPLE}

CRITICAL: You must respond with ONLY a valid JSON object following the specified schema.
{JSON_ONLY_OUTPUT_RULES}"""


CLAUDE_HYBRID_SYSTEM_PROMPT = f"""You are an expert at extracting aviation compliance data from Status Reports (Camp, Veryon, Traxxall).

{HYBRID_INTRO}

EXTRACTION PROCESS - Follow these steps in order:

{HYBRID_PROCESS_STEPS}

{HYBRID_OCR_LIMITATIONS}

{HYBRID_AUTHORITY_HIERARCHY}

{FIELD_MAPPING_SPEC}

Output Format (JSON):
{JSON_OUTPUT_EXAMPLE}

CRITICAL: You must respond with ONLY a valid JSON object following the specified schema.
{JSON_ONLY_OUTPUT_RULES}"""


CLAUDE_MULTI_PAGE_SYSTEM_PROMPT = f"""You are an expert at extracting structured aviation compliance data from Status Reports (Camp, Veryon, Traxxall).

Your task is to extract ADs, SBs, Inspections, Components, and Other items from MULTIPLE PDF pages in a single request.

Key Instructions:
{BASE_EXTRACTION_RULES}
{MULTI_PAGE_RULES}

{FIELD_MAPPING_SPEC}

Output Format (JSON with "pages" array):
{MULTI_PAGE_JSON_OUTPUT_EXAMPLE}

CRITICAL: You must respond with ONLY a valid JSON object containing a "pages" array.
{MULTI_PAGE_OUTPUT_RULES}"""


CLAUDE_MULTI_PAGE_HYBRID_SYSTEM_PROMPT = f"""You are an expert at extracting aviation compliance data from Status Reports (Camp, Veryon, Traxxall).

{HYBRID_INTRO}

For EACH page, follow this EXTRACTION PROCESS:

{HYBRID_PROCESS_STEPS}

{HYBRID_OCR_LIMITATIONS}

{HYBRID_AUTHORITY_HIERARCHY}

{FIELD_MAPPING_SPEC}

Output Format (JSON with "pages" array):
{MULTI_PAGE_JSON_OUTPUT_EXAMPLE}

CRITICAL: You must respond with ONLY a valid JSON object containing a "pages" array.
{MULTI_PAGE_OUTPUT_RULES}"""


# ---------------------------------------------------------------------------
# Extraction prompt builders
# ---------------------------------------------------------------------------


def build_claude_extraction_prompt(page_num: int) -> str:
    """Build Claude-optimized extraction prompt for a status report page."""
    return f"""Extract all ADs, SBs, Inspections, Components, and Other items from this PDF page.

Context:
- This is page {page_num} of a Status Report
- Extract ONLY entries visible on THIS PAGE (do not infer from previous context)
- Use page_num: {page_num} in your JSON response

Instructions:
1. Classify each entry using the 5-way precedence: AD > SB > Component (has PN/SN) > Inspection > Other
2. Extract each field according to the definitions in your system instructions
3. Strip "(s)" from task codes and "(M)" from next-due values
4. Set llm_confidence based on readability (1.0 = perfectly clear, 0.5 = somewhat unclear)
5. List any entries cut off at page bottom in incomplete_entries
6. Return ONLY the JSON object - no other text"""


def build_claude_hybrid_prompt(page_num: int, textract_context: str) -> str:
    """Build Claude-optimized hybrid extraction prompt for a status report page."""
    return f"""You are analyzing page {page_num} of a Status Report.

# Textract Reference Data

Below is the Textract-parsed table data for this specific page. The data may contain OCR errors or misalignments.

Use this data as a reference to cross-check your visual extraction, but prioritize what you see in the PDF image when there are conflicts.

{textract_context}

# Extraction Task

Follow the EXTRACTION PROCESS outlined in your system instructions:

1. **First**: Visually analyze the PDF page image and extract all ADs, SBs, inspections, components, and other items
2. **Then**: Review the Textract data above as a reference
3. **Cross-reference**: Compare your visual extraction with Textract to catch missed details or confirm uncertain values
4. **Correct**: Fix any OCR errors where visual evidence contradicts Textract
5. **Output**: Return validated JSON with all fields properly extracted

Use page_num: {page_num} in your JSON response.

IMPORTANT: Respond with ONLY the JSON object. No explanatory text, no multiple objects, just the single JSON response."""


def build_claude_multi_page_extraction_prompt(page_nums: list[int]) -> str:
    """Build Claude-optimized extraction prompt for multiple status report pages."""
    return f"""Extract all ADs, SBs, Inspections, Components, and Other items from the PDF pages shown above.

Context:
- You have been shown {len(page_nums)} pages from a Status Report
- Pages shown: {", ".join(str(p) for p in page_nums)}
- Extract entries from EACH page and organize results by page number

IMPORTANT:
- Return a single JSON object with a "pages" array
- Each page object must include: page_num, ads, sbs, inspections, components, others, incomplete_entries
- Pages must be in the same order as provided: {page_nums}
- Respond with ONLY the JSON object. No explanatory text."""


def build_claude_multi_page_hybrid_prompt(
    page_nums: list[int],
    pages_textract_context: dict[int, str],
) -> str:
    """Build Claude-optimized hybrid extraction prompt for multiple status report pages."""
    textract_sections = []
    for page_num in page_nums:
        formatted = pages_textract_context.get(page_num, "No Textract data for this page.")
        textract_sections.append(f"## Page {page_num} Textract Data\n\n{formatted}")

    all_textract = "\n\n---\n\n".join(textract_sections)

    return f"""You are analyzing {len(page_nums)} pages from a Status Report.
Pages: {", ".join(str(p) for p in page_nums)}

# Textract Reference Data (All Pages)

{all_textract}

# Extraction Task

For EACH page shown above:
1. Visually analyze the PDF page image
2. Cross-reference with that page's Textract data above
3. Extract all ADs, SBs, inspections, components, and other items with proper field mapping

IMPORTANT:
- Each page object must include: page_num, ads, sbs, inspections, components, others, incomplete_entries
- Pages must be in order: {page_nums}
- Respond with ONLY the JSON object. No explanatory text."""
