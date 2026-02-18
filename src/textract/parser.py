"""Textract table parser for CAMP-style AD/SB reports (grouped entries).

This module parses Textract AnalyzeDocument JSON responses (with TABLE blocks)
and groups table rows into directive-like entries for AD/SB extraction.

The goal is a *robust, column-agnostic intermediate*:

{
  "pages": [
    {
      "page_num": 1,
      "entries": [
        {
          "entry_index": 0,
          "entry_type": "sb",
          "raw_rows": [
            ["ASB 750-27-22", "FLIGHT CONTROL- SECONDARY SERVICE BULLETIN", ...],
            ["02-JUL-1998", "", "MOS HRS/MSC AFL", "A/R", "09-NOV-1998 465", "", "", ""]
          ]
        },
        ...
      ]
    }
  ]
}

ALTERNATIVE PARSER:
TODO
See parser_experimental.py for a simpler, more robust parser that outputs raw lines
without pre-grouping entries. That parser is designed to let the LLM handle interpretation
and will eventually replace this one.

FUTURE DIRECTION:
When parser_experimental.py is validated and ready:
1. Rename this file to parser_grouped.py (for reference)
2. Rename parser_experimental.py to parser.py
3. Update imports as needed

Usage as CLI:
    python -m src.textract.parser input.json output.json

Usage as module:
    from src.textract.parser import parse_textract_blocks
    result = parse_textract_blocks(blocks)
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import sys
from pathlib import Path
from typing import Any

from src.textract.models import ParsedEntry
from src.textract.models import ParsedPage
from src.textract.models import ParsedTextractResult

logger = logging.getLogger(__name__)

# Regular expressions for pattern matching
DATE_RE = re.compile(r"\b\d{2}-[A-Z]{3}-\d{4}\b")
AD_ID_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")


# ===== Textract Block Helpers =====


def build_block_map(blocks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Build lookup map of block ID to block dictionary."""
    return {b["Id"]: b for b in blocks}


def table_to_matrix(
    table_block: dict[str, Any],
    block_map: dict[str, dict[str, Any]],
) -> list[list[str]]:
    """Convert a TABLE block into a 2D matrix of cell texts.

    Args:
        table_block: Textract TABLE block
        block_map: Map of block ID to block dictionary

    Returns:
        2D matrix where matrix[row][col] = cell text
    """
    cells: list[dict[str, Any]] = []
    for rel in table_block.get("Relationships", []):
        if rel["Type"] == "CHILD":
            for cid in rel["Ids"]:
                child = block_map.get(cid)
                if child and child.get("BlockType") == "CELL":
                    cells.append(child)

    if not cells:
        return []

    max_row = max(c["RowIndex"] for c in cells)
    max_col = max(c["ColumnIndex"] for c in cells)

    # Create empty matrix (0-indexed)
    mat: list[list[str]] = [["" for _ in range(max_col)] for _ in range(max_row)]

    for cell in cells:
        r = cell["RowIndex"] - 1  # Convert to 0-indexed
        cidx = cell["ColumnIndex"] - 1  # Convert to 0-indexed

        words: list[str] = []
        for rel in cell.get("Relationships", []):
            if rel["Type"] == "CHILD":
                for wid in rel["Ids"]:
                    w = block_map.get(wid)
                    if w and w.get("BlockType") == "WORD":
                        t = w.get("Text")
                        if t:
                            words.append(t)

        mat[r][cidx] = " ".join(words).strip()

    return mat


# ===== Row Classification Helpers (header / section detection) =====


def is_header_row(row: list[str]) -> bool:
    """Check if a table row is a column header row."""
    text = " ".join(row).lower()
    return ("task" in text and "description" in text) or (
        "task no" in text and "description" in text
    )


def is_date_like(text: str) -> bool:
    """Check if text matches DD-MMM-YYYY date format."""
    return bool(DATE_RE.fullmatch((text or "").strip()))


def is_section_header_row(row: list[str]) -> bool:
    """Check if a table row is a section header (not an actual AD/SB entry).

    Section headers include organizational markers like:
    - AIRFRAME - AD
    - APPLIANCE - 1450/N435HC
    - ENGINE NO. 2 - AD - 18030/TAY611-8
    - PROPELLER NO. 1 - AD - 150403/...
    """
    if not row:
        return False

    col0 = (row[0] or "").strip().upper()

    # Date-like rows are never section headers
    if is_date_like(col0):
        return False

    # Hard rule: FAA/AD identifiers are NOT section headers
    # e.g. "FAA 2010-20-10", "AD 2010-20-10"
    if col0.startswith("FAA ") or col0.startswith("AD "):
        return False

    section_keywords = {"AIRFRAME", "APPLIANCE", "POWERPLANT", "ALL"}

    if any(col0.startswith(kw) for kw in section_keywords):
        return True

    return col0.startswith("ENGINE NO.") or col0.startswith("PROPELLER NO.")


# ===== Entry Anchor Detection & Grouping =====


def is_entry_anchor_row(row: list[str]) -> bool:
    """Return True if this row looks like the first row of an entry.

    This is intentionally column-agnostic: we just look at the joined row text
    and skip obvious headers/section headers.
    """
    # Skip completely empty rows
    if not any((c or "").strip() for c in row):
        return False

    # Skip column headers and section headers
    if is_header_row(row) or is_section_header_row(row):
        return False

    text = " ".join(c for c in row if c).strip().upper()

    # AD-style IDs anywhere in the row:
    #   "FAA 2017-20-08", "AD 2017-20-08", "2017-20-08 R3", etc.
    if AD_ID_RE.search(text):
        return True

    # SB-style IDs – use stricter patterns so we don't catch filter lines like
    # "('AD','SI','SB','SL','ASB')"
    # Examples:
    #   "ASB 750-27-22", "ASB-750-27-22"
    if re.search(r"\bASB[-\s]\S+", text):
        return True

    #   "SB 750-27-22", "SB-750-27-22"
    if re.search(r"\bSB[-\s]\d", text):
        return True

    # Plain "SERVICE BULLETIN" line
    if "SERVICE BULLETIN" in text:
        return True

    # Service letters / SI / SL – we still want them grouped as entries,
    # even if entry_type ends up 'unknown'
    if re.search(r"\bSI[-\s]\S+", text):
        return True
    if re.search(r"\bSL[-\s]\S+", text):
        return True

    return "SERVICE LETTER" in text


def group_rows_simple(matrix: list[list[str]]) -> list[list[list[str]]]:
    """Group rows into entry-like chunks using anchor rows.

    Each group starts at an anchor row (is_entry_anchor_row == True) and
    continues up to (but not including) the next anchor row.

    Header rows and completely empty rows inside the slice are skipped.
    """
    anchor_idxs: list[int] = []
    for idx, row in enumerate(matrix):
        if is_entry_anchor_row(row):
            anchor_idxs.append(idx)

    if not anchor_idxs:
        return []

    groups: list[list[list[str]]] = []

    for i, start in enumerate(anchor_idxs):
        end = anchor_idxs[i + 1] if i + 1 < len(anchor_idxs) else len(matrix)

        group: list[list[str]] = []
        for r_idx in range(start, end):
            row = matrix[r_idx]

            # Skip empty or header rows inside the block
            if not any((c or "").strip() for c in row):
                continue
            if is_header_row(row) or is_section_header_row(row):
                continue

            group.append(row)

        if group:
            groups.append(group)

    return groups


# ===== Entry Type Classification =====


def classify_group_type(rows: list[list[str]]) -> str:
    """Classify a grouped entry as 'ad', 'sb', or 'unknown'.

    This is a coarse classification based on textual patterns only; it is
    intended for LLM prompting and not as a final regulatory label.
    """
    text_all = " ".join(" ".join(r) for r in rows).upper()
    first_text = " ".join(rows[0]).upper()

    # Strong AD indicators
    if re.search(r"\bAD\s+\d{4}-\d{2}-\d{2}\b", text_all):
        return "ad"
    if "FAA" in first_text and AD_ID_RE.search(first_text):
        return "ad"

    # Strong SB indicators – same stricter patterns as the anchor detector
    if re.search(r"\bASB[-\s]\S+", text_all):
        return "sb"
    if re.search(r"\bSB[-\s]\d", text_all):
        return "sb"
    if "SERVICE BULLETIN" in text_all:
        return "sb"

    # DO NOT treat generic "SERVICE LETTER"/SI/SL as SB; leave as unknown.

    # Generic AD number pattern as a fallback
    if AD_ID_RE.search(text_all):
        return "ad"

    return "unknown"


# ===== Main Parsing Logic =====


def parse_textract_blocks(blocks: list[dict[str, Any]]) -> ParsedTextractResult:
    """Parse Textract blocks into structured AD/SB entries.

    This version focuses on robust row grouping only:
    - Converts each TABLE into a row matrix
    - Uses anchor-based grouping (no LINE/WORD crosswalk)
    - Classifies each group as 'ad', 'sb', or 'unknown'
    - Returns raw_rows for LLM consumption
    """
    block_map = build_block_map(blocks)

    # Group tables by page
    tables_by_page: dict[int, list[dict[str, Any]]] = {}
    for b in blocks:
        if b.get("BlockType") == "TABLE":
            page = b.get("Page", 1)
            tables_by_page.setdefault(page, []).append(b)

    pages_out: list[ParsedPage] = []

    # Process each page independently
    for page in sorted(tables_by_page.keys()):
        tables = tables_by_page[page]
        entries: list[ParsedEntry] = []

        # Build matrices per table
        matrices: list[list[list[str]]] = []
        for table in tables:
            matrix = table_to_matrix(table, block_map)
            matrices.append(matrix)

        # Group rows per table using anchor-based grouping
        for matrix in matrices:
            if not matrix:
                continue

            groups = group_rows_simple(matrix)
            for rows in groups:
                entry_type = classify_group_type(rows)
                entries.append(
                    ParsedEntry(
                        entry_index=len(entries),
                        entry_type=entry_type,
                        raw_rows=rows,
                    )
                )

        if entries:
            pages_out.append(ParsedPage(page_num=page, entries=entries))

    return ParsedTextractResult(pages=pages_out)


# ===== Prompt Formatting =====


def format_textract_for_prompt(page_entries: list[ParsedEntry]) -> str:
    """Format parsed Textract entries for inclusion in LLM prompts.

    Args:
        page_entries: List of ParsedEntry objects for one page

    Returns:
        Formatted string showing entry structure with raw table rows
    """
    if not page_entries:
        return "No Textract entries detected on this page."

    lines = []
    lines.append(f"## Textract Parsed Data ({len(page_entries)} entries)\n")

    for entry in page_entries:
        entry_type = entry.entry_type.upper()
        lines.append(f"### Entry {entry.entry_index + 1} (Type: {entry_type})")

        for row_idx, row in enumerate(entry.raw_rows, 1):
            row_text = " | ".join(cell.strip() for cell in row if cell.strip())
            if row_text:
                lines.append(f"Row {row_idx}: {row_text}")

        lines.append("")

    return "\n".join(lines)


# ===== CLI Entry Point =====


def main() -> int:
    """CLI entry point for parsing Textract JSON files."""
    parser = argparse.ArgumentParser(
        description="Parse Textract AD/SB tables into structured entry groups",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Parse Textract output (page-based structure with raw rows)
  python -m src.textract.parser input.json output.json

  # Parse from validation harness folder
  python -m src.textract.parser validation_harness/2023_camp_adsi/textract/raw.json output.json
        """,
    )
    parser.add_argument("input_path", type=Path, help="Path to Textract AnalyzeDocument JSON file")
    parser.add_argument("output_path", type=Path, help="Path to write parsed entries JSON")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (default: INFO)",
    )

    args = parser.parse_args()

    # Setup logging using centralized config
    from src.common.logging import configure_logging

    configure_logging()
    # Override level for CLI if specified
    if args.log_level != "INFO":
        logging.getLogger("src.textract").setLevel(getattr(logging, args.log_level))

    # Validate input exists
    if not args.input_path.exists():
        logger.error(f"Input file not found: {args.input_path}")
        return 1

    try:
        logger.info(f"Loading Textract data from: {args.input_path}")
        with args.input_path.open("r", encoding="utf-8") as f:
            textract_json = json.load(f)

        blocks = textract_json.get("Blocks", [])
        logger.info(f"Found {len(blocks)} Textract blocks")

        result = parse_textract_blocks(blocks)

        # Write output
        args.output_path.parent.mkdir(parents=True, exist_ok=True)
        with args.output_path.open("w", encoding="utf-8") as f:
            json.dump(result.model_dump(), f, indent=2)

        # Print summary
        total_entries = sum(len(p.entries) for p in result.pages)
        logger.info(f"Parsed {total_entries} entries across {len(result.pages)} pages")
        for page in result.pages:
            ad_count = sum(1 for e in page.entries if e.entry_type == "ad")
            sb_count = sum(1 for e in page.entries if e.entry_type == "sb")
            unknown_count = sum(1 for e in page.entries if e.entry_type == "unknown")
            logger.info(
                f"  Page {page.page_num}: {len(page.entries)} entries "
                f"({ad_count} ADs, {sb_count} SBs, {unknown_count} unknown)"
            )
        logger.info(f"Output written to: {args.output_path}")

        return 0

    except Exception as e:
        logger.error(f"Failed to parse Textract data: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
