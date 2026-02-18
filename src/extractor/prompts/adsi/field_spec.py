"""ADSI report field specifications and JSON output examples.

Contains the field mapping spec for ADs and SBs, plus JSON output
templates used by all model-specific prompt modules.
"""

FIELD_MAPPING_SPEC = """
# Airworthiness Directives (15 Fields)

Required Fields:
- ad_number: AD number WITHOUT regulatory authority prefix (e.g., "1974-08-09 R02", NOT "FAA 1974-08-09 R02")
- search_keyword: Search keyword - MUST match ad_number exactly
- description: AD description (required) - IF AD Number in description, include it.
- regulatory_authority: CASE SENSITIVE - Must be one of: FAA, TCCA, EASA, CAA-UK, ANAC, CASA

Optional Fields:
- amendment: Amendment (format: 39-xxxxx)
- effective_date: Effective date (formats: DD-MMM-YYYY, MMM/DD/YYYY, D-MMM-YYYY, MMM/D/YYYY). Generally located under the AD number.
- compliance_date: Compliance date (same formats). Generally found to right of 'MOS'
- compliance_hours: Compliance hours (numeric)
- compliance_cycles: Compliance cycles (numeric)
- recurring: Recurring (Yes/No)
- next_due_date: Next due date (same formats)
- next_due_hours: Next due hours (numeric)
- next_due_cycles: Next due cycles (numeric)
- method_of_compliance: Method of compliance text
- compliance_status: CASE SENSITIVE - Must be inferred from MOC text and compliance data.
  Allowed values: Open, Complied With, Recurring, N/A, Superseded, Terminated, Deferred

Compliance Status Inference Rules:
- If MOC contains "COMPLIED WITH" or "CW" → "Complied With"
- If MOC contains "NOT APPLICABLE" or "NA" → "N/A"
- If MOC contains "RECURRING" → "Recurring"
- If MOC contains "SUPERSEDED" → "Superseded"
- If MOC contains "TERMINATED" → "Terminated"
- If MOC contains "DEFERRED" → "Deferred"
- If no compliance_date and next_due_date exists → "Open"
- Otherwise → "Open"

# Service Bulletins (11 Fields)

Required Fields:
- sb_number: SB number (e.g., "ASL560XL-72-19")
- description: SB description (required)
- search_keyword: Search keyword - MUST match sb_number exactly

Optional Fields:
- sb_type: CASE SENSITIVE - Must be one of: Mandatory, Recommended, Informational, Optional, Alert, Temporary
- compliance_date: Compliance date (formats: DD-MMM-YYYY, MMM/DD/YYYY, D-MMM-YYYY, MMM/D/YYYY)
- compliance_hours: Compliance hours (numeric)
- compliance_cycles: Compliance cycles (numeric)
- next_due_date: Next due date (same formats)
- next_due_hours: Next due hours (numeric)
- next_due_cycles: Next due cycles (numeric)
- compliance_status: CASE SENSITIVE - Same inference rules as ADs

ADSI-SPECIFIC REQUIREMENTS:
1. Case sensitivity for ADSI enumerations: FAA not faa, N/A not n/a, Complied With not COMPLIED WITH
2. Infer compliance_status using the Compliance Status Inference Rules above
"""

JSON_OUTPUT_EXAMPLE = """{
  "page_num": {page_num},
  "ads": [
    {
      "ad_number": "2022-02-15 PARA (G)",
      "search_keyword": "2022-02-15 PARA (G)",
      "description": "...",
      "regulatory_authority": "FAA",
      "amendment": "39-12345",
      "effective_date": "15-JAN-2022",
      "compliance_date": "20-MAR-2023",
      "compliance_hours": 1250.5,
      "compliance_cycles": 450,
      "recurring": "No",
      "next_due_date": null,
      "next_due_hours": null,
      "next_due_cycles": null,
      "method_of_compliance": "COMPLIED WITH",
      "compliance_status": "Complied With",
      "llm_confidence": 0.95
    }
  ],
  "sbs": [
    {
      "sb_number": "ASL560XL-72-19",
      "search_keyword": "ASL560XL-72-19",
      "description": "...",
      "sb_type": "Mandatory",
      "compliance_date": "12-MAR-2021",
      "compliance_hours": 5234.5,
      "compliance_cycles": 1234,
      "next_due_date": null,
      "next_due_hours": null,
      "next_due_cycles": null,
      "compliance_status": "N/A",
      "llm_confidence": 0.90
    }
  ],
  "incomplete_entries": ["2023-12-01"]
}"""

MULTI_PAGE_JSON_OUTPUT_EXAMPLE = """{
  "pages": [
    {
      "page_num": 1,
      "ads": [
        {
          "ad_number": "2022-02-15 PARA (G)",
          "search_keyword": "2022-02-15 PARA (G)",
          "description": "...",
          "regulatory_authority": "FAA",
          "compliance_status": "Complied With",
          "llm_confidence": 0.95
        }
      ],
      "sbs": [],
      "incomplete_entries": []
    },
    {
      "page_num": 2,
      "ads": [],
      "sbs": [
        {
          "sb_number": "ASL560XL-72-19",
          "search_keyword": "ASL560XL-72-19",
          "description": "...",
          "sb_type": "Mandatory",
          "compliance_status": "N/A",
          "llm_confidence": 0.90
        }
      ],
      "incomplete_entries": []
    }
  ]
}"""
