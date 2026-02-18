"""Status report field specifications and JSON output examples.

Contains the field mapping spec for all five record types found in status
reports (AD, SB, Inspection, Component, Other), plus JSON output templates
used by all model-specific prompt modules.

Sources: Camp, Veryon, and Traxxall status report formats; client field
mapping specification.
"""

FIELD_MAPPING_SPEC = """
# Classification: 5 Record Types

Before extracting fields, classify each entry using this **strict precedence**:

1. **AD** -- entry has an explicit Airworthiness Directive number (e.g., "AD 2023-01-01",
   "FAA AD", CF-20XX patterns). AD numbers are typically regulatory references.
2. **SB** -- entry has an explicit Service Bulletin or Service Letter identifier
   (e.g., "SB700-25-04", "SL700-23-02", "ASL560XL-72-19", SB/SL prefixes).
3. **Component** -- entry has a part_number (PN) and/or serial_number (SN).
   This is the strongest signal for components. If an entry has PN/SN, it is
   ALWAYS a component even if it also looks like an inspection.
4. **Inspection** -- entry has compliance/interval data but NO PN/SN and is
   NOT an AD or SB. Newer reports (2025+) may label these "Service" sections.
5. **Other** -- does not fit any of the above categories.

Apply these rules top-down: an entry matching rule 1 is an AD regardless of
whether it also has PN/SN or compliance data.

# Airworthiness Directives (AD) -- when found in status reports

Status reports sometimes include AD entries inline (especially Traxxall/Skyshare).
Extract them as AD records with these fields:

Required Fields:
- ad_number: The AD number (e.g., "2023-01-01", "CF-2019-36")
- search_keyword: MUST match ad_number exactly

Optional Fields:
- description: AD description text
- regulatory_authority: One of: FAA, TCCA, EASA, CAA-UK, ANAC, CASA (CASE SENSITIVE)
- effective_date: Effective date
- compliance_date: Compliance date
- compliance_hours: Compliance hours (numeric)
- compliance_cycles: Compliance cycles (numeric)
- recurring: "Yes" or "No"
- next_due_date: Next due date
- next_due_hours: Next due hours (numeric)
- next_due_cycles: Next due cycles (numeric)
- method_of_compliance: MOC text
- compliance_status: Infer from MOC text -- Open, Complied With, Recurring, N/A, Superseded, Terminated, Deferred (CASE SENSITIVE)

# Service Bulletins (SB) -- when found in status reports

Status reports (especially Traxxall) include SBs and Service Letters inline.

Required Fields:
- sb_number: SB/SL number (e.g., "SB700-25-04", "SL700-23-02")
- search_keyword: MUST match sb_number exactly

Optional Fields:
- description: SB description text
- sb_type: One of: Mandatory, Recommended, Informational, Optional, Alert, Temporary (CASE SENSITIVE)
- compliance_date: Compliance date
- compliance_hours: Compliance hours (numeric)
- compliance_cycles: Compliance cycles (numeric)
- next_due_date: Next due date
- next_due_hours: Next due hours (numeric)
- next_due_cycles: Next due cycles (numeric)
- compliance_status: Same inference rules as ADs (CASE SENSITIVE)

# Inspections (12 Fields)

Extraction should be inclusive of airframe + all equipment (Engines 1, 2, 3, APU, Propellers, etc.)

Required Fields:
- inspection_name: The description text (full value, same as description)
- search_keyword: Task code. If the task code ends with "(s)", strip the "(s)" suffix.

Optional Fields:
- task_code: Same value as search_keyword (the task code)
- description: Full description text
- compliance_date: Compliance date (formats: DD-MMM-YYYY, MMM/DD/YYYY, D-MMM-YYYY, MMM/D/YYYY)
- compliance_hours: Compliance hours (numeric)
- compliance_cycles: Compliance cycles (numeric)
- next_due_date: Next due date (same formats). If it ends with "(M)", strip the "(M)" suffix.
- next_due_hours: Next due hours (numeric). If it ends with "(M)", strip the "(M)" suffix.
- next_due_cycles: Next due cycles (numeric). If it ends with "(M)", strip the "(M)" suffix.
- ata_chapter: ATA chapter, formatted as exactly 2 digits (e.g., "23", "32", "05").
  Can be identified by: section header, first 2 digits of the task code, or the
  far-right ATA column on newer (2025+) reports.
- notes: Any notes. Source from PROC. REF lines or "Note:" blocks. Do NOT fabricate.

# Components (15 Fields)

The key differentiator: components have part_number (PN) and/or serial_number (SN).

Required Fields:
- component_name: The description text (full value, same as description)
- search_keyword: Task code. If the task code ends with "(s)", strip the "(s)" suffix.

Optional Fields:
- task_code: Same value as search_keyword (the task code)
- description: Full description text
- part_number: Part number (PN)
- serial_number: Serial number (SN)
- life_limited: "Yes" or "No" -- vendor-specific inference rules:
  * Camp: "Yes" if the entry has a numeric interval value; "No" if interval = "O/C" (On Condition)
  * Veryon: "Yes" if type label says "Life Limited" or "Overhaul"; "No" if label is blank or just "PART"
  * Traxxall: "Yes" if "RE" (Recurring) with intervals present; "No" if REQ = "RE (N/A)"
  * If unsure, leave as null
- compliance_date: Compliance date (formats: DD-MMM-YYYY, MMM/DD/YYYY, D-MMM-YYYY, MMM/D/YYYY)
- compliance_hours: Compliance hours (numeric)
- compliance_cycles: Compliance cycles (numeric)
- next_due_date: Next due date (same formats). If it ends with "(M)", strip the "(M)" suffix.
- next_due_hours: Next due hours (numeric). If it ends with "(M)", strip the "(M)" suffix.
- next_due_cycles: Next due cycles (numeric). If it ends with "(M)", strip the "(M)" suffix.
- ata_chapter: ATA chapter, formatted as exactly 2 digits (e.g., "23", "32", "05").
  Same identification rules as inspections.
- notes: Any notes. Source from PROC. REF lines or "Note:" blocks. Do NOT fabricate.

# Other (4 Fields)

Rarely used -- only for items that do not fit AD, SB, inspection, or component.

Required Fields:
- name: Record name
- search_keyword: Search keyword

Optional Fields:
- description: Description text
- notes: Any notes

# Data Location Guidance

Compliance vs next-due fields come from different columns/areas:
- **Compliance data** = when the task was LAST performed. Found in C/W (Complied With) column.
  Look for the date in the MOS row, hours in HRS row, cycles in AFL/ENC/Ldg row.
- **Next-due data** = when the task must be performed NEXT. Found in the Next Due or DUE column.
- **Interval** = gap between performances. Do NOT extract interval directly; it is not a field.
- **Remaining/Tolerance** = time left until next due. Do NOT extract these.

# Hard Cases

- **Multiline rows:** A single entry may span 3-8 lines (task code, description, MOS/HRS/AFL
  rows, PN/SN, notes). Stitch all lines for the same entry together before extracting.
- **Duplicate task codes:** The same task number may appear for different equipment
  (e.g., Engine 1 and Engine 2). Extract each occurrence as a SEPARATE record.
- **Ambiguous compliance vs next-due:** If you cannot confidently distinguish which
  column a value belongs to, lower llm_confidence to 0.6 or below.
- **Cut-off entries:** If an entry is visibly cut off at the page boundary, add it to
  incomplete_entries with whatever identifying text is visible (task code or description).
  Do NOT guess at missing values.

STATUS-SPECIFIC REQUIREMENTS:
1. Classification first: apply the 5-way precedence (AD > SB > Component > Inspection > Other)
2. Strip suffixes: remove trailing "(s)" from task codes, remove trailing "(M)" from next-due values
3. ATA chapter: always 2 digits, zero-padded (e.g., "05" not "5")
4. life_limited: must be "Yes" or "No" (string), not boolean; use vendor heuristics above
5. Notes sourcing: extract notes from PROC. REF lines, "Note:" blocks, or similar; never fabricate
"""

JSON_OUTPUT_EXAMPLE = """{
  "page_num": {page_num},
  "ads": [
    {
      "ad_number": "CF-2019-36",
      "search_keyword": "CF-2019-36",
      "description": "Inspection of Engine Fuel Filter Housing",
      "regulatory_authority": "TCCA",
      "compliance_date": "15-JAN-2024",
      "compliance_status": "Complied With",
      "llm_confidence": 0.90
    }
  ],
  "sbs": [
    {
      "sb_number": "SB700-25-04",
      "search_keyword": "SB700-25-04",
      "description": "Cockpit Seat Belt Restraint System Replacement",
      "sb_type": "Mandatory",
      "compliance_date": "10-MAR-2023",
      "compliance_status": "Complied With",
      "llm_confidence": 0.85
    }
  ],
  "inspections": [
    {
      "inspection_name": "Engine 1 - Hot Section Inspection",
      "search_keyword": "72-00-001",
      "task_code": "72-00-001",
      "description": "Engine 1 - Hot Section Inspection per MM 72-00-001",
      "compliance_date": "15-JAN-2024",
      "compliance_hours": 8500.0,
      "compliance_cycles": 4200,
      "next_due_date": "15-JAN-2026",
      "next_due_hours": 12500.0,
      "next_due_cycles": 6200,
      "ata_chapter": "72",
      "notes": null,
      "llm_confidence": 0.95
    }
  ],
  "components": [
    {
      "component_name": "Fuel Control Unit",
      "search_keyword": "73-21-001",
      "task_code": "73-21-001",
      "description": "Fuel Control Unit - Hamilton Sundstrand",
      "part_number": "829912-3",
      "serial_number": "A12345",
      "life_limited": "Yes",
      "compliance_date": "20-MAR-2023",
      "compliance_hours": 7500.0,
      "compliance_cycles": 3800,
      "next_due_date": null,
      "next_due_hours": 15000.0,
      "next_due_cycles": null,
      "ata_chapter": "73",
      "notes": null,
      "llm_confidence": 0.90
    }
  ],
  "others": [],
  "incomplete_entries": []
}"""

MULTI_PAGE_JSON_OUTPUT_EXAMPLE = """{
  "pages": [
    {
      "page_num": 1,
      "ads": [],
      "sbs": [],
      "inspections": [
        {
          "inspection_name": "Engine 1 - Hot Section Inspection",
          "search_keyword": "72-00-001",
          "task_code": "72-00-001",
          "description": "...",
          "ata_chapter": "72",
          "llm_confidence": 0.95
        }
      ],
      "components": [],
      "others": [],
      "incomplete_entries": []
    },
    {
      "page_num": 2,
      "ads": [],
      "sbs": [
        {
          "sb_number": "SB700-25-04",
          "search_keyword": "SB700-25-04",
          "description": "...",
          "compliance_status": "Complied With",
          "llm_confidence": 0.85
        }
      ],
      "inspections": [],
      "components": [
        {
          "component_name": "Fuel Control Unit",
          "search_keyword": "73-21-001",
          "task_code": "73-21-001",
          "description": "...",
          "part_number": "829912-3",
          "serial_number": "A12345",
          "llm_confidence": 0.90
        }
      ],
      "others": [],
      "incomplete_entries": []
    }
  ]
}"""
