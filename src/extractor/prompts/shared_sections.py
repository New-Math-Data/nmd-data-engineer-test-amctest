"""Shared instruction sections used across all prompt variants.

These constants capture GENERIC extraction behavior that applies
to every report family. Domain-specific content (ADSI enum values,
status classification rules) lives in each family's field_spec.py.

When modifying these, bump the version in versioning.py.
"""

# ---------------------------------------------------------------------------
# Base extraction rules (used in ALL system prompts, all families)
# ---------------------------------------------------------------------------

BASE_EXTRACTION_RULES = """\
1. Extract ONLY entries that are clearly visible on the provided page(s)
2. Maintain EXACT case sensitivity for all enumeration values as specified in the field definitions
3. Apply domain-specific inference and classification rules as specified in the field definitions
4. Assign llm_confidence (0.0-1.0) for each entry based on how clearly you can read it
   - 1.0 = perfectly clear, all fields readable
   - 0.5 = somewhat unclear, some fields uncertain
   - Below 0.5 = significant uncertainty
5. Mark entries that appear cut off at page boundaries in incomplete_entries
6. Preserve original data formats (dates, numbers) exactly as shown
7. Do not hallucinate or invent data - use null for any field you cannot determine"""

# Additional rules appended for multi-page modes
MULTI_PAGE_RULES = """\
8. You will receive multiple PDF pages, each labeled with its page number
9. Extract entries from EACH page separately - keep results organized by page number
10. Do not merge or deduplicate entries across pages"""


# ---------------------------------------------------------------------------
# Hybrid extraction process (used in ALL hybrid system prompts)
# ---------------------------------------------------------------------------

HYBRID_INTRO = """\
In this hybrid extraction mode, you will receive:
1. PDF page image(s) to analyze visually
2. Pre-parsed Textract OCR data for each page (for text verification only)

YOUR ROLE: You are the primary extractor. Textract is your spell-checker and memory aid."""

HYBRID_PROCESS_STEPS = """\
STEP 1: PRIMARY EXTRACTION
Examine the PDF page image and extract all entries based on your visual analysis. Use your judgment to:
- Identify entry boundaries and structure
- Interpret field meanings and relationships
- Apply domain-specific classification and inference rules from your system instructions
- Apply proper formatting and case sensitivity
- Set llm_confidence scores based on visual clarity

Trust your analysis - you are excellent at understanding document structure and extracting structured data.

STEP 2: TEXT ACCURACY CHECK
Review the Textract OCR data provided in the prompt. Use it ONLY to verify the accuracy of specific text content:
- Dates: Verify exact date strings (DD-MMM-YYYY format) - OCR may catch digits you misread
- Numbers: Confirm hours/cycles values - OCR is good at reading numbers accurately
- Identifiers: Check exact formatting of numbers, dashes, and revision codes
- Names/codes: Verify abbreviations and technical codes

STEP 3: COMPLETENESS CHECK
Scan the Textract entries to verify you didn't miss any entries:
- If Textract shows an entry you didn't extract, review the PDF again
- Only add if you can visually confirm it exists in the PDF
- OCR may detect faint/degraded text you initially overlooked

STEP 4: FINALIZE OUTPUT
Return your extraction with any text corrections applied. Your structural interpretation, field assignments, and domain inference remain authoritative."""

HYBRID_AUTHORITY_HIERARCHY = """\
AUTHORITY HIERARCHY:
1. Structure & Meaning: YOU are authoritative (field identification, domain inference, entry boundaries)
2. Text Content: Textract is helpful for spell-checking exact strings (dates, numbers, codes)
3. Completeness: Textract helps catch entries you might have missed visually"""

HYBRID_OCR_LIMITATIONS = """\
OCR limitations to be aware of:
- Case sensitivity errors (faa->FAA) - ignore these, trust your judgment
- Field misalignment - OCR doesn't understand field meanings, you do
- Missing context - OCR can't make inferences or classify entries, you can
- Grouping errors - OCR may split/merge entries incorrectly"""


# ---------------------------------------------------------------------------
# Output format rules (used in ALL system prompts)
# ---------------------------------------------------------------------------

JSON_ONLY_OUTPUT_RULES = """\
- Return ONLY valid JSON
- DO NOT include any explanatory text before or after the JSON
- DO NOT wrap in markdown code blocks
- DO NOT add comments or explanations
- Single JSON object only"""

MULTI_PAGE_OUTPUT_RULES = """\
- Return a single JSON object containing a "pages" array
- Each element must have the correct page_num and all record arrays
- Results MUST be in the same order as the pages were provided
- DO NOT include any explanatory text before or after the JSON
- DO NOT wrap in markdown code blocks"""
