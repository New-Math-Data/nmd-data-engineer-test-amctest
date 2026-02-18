"""Textract table → page/line parser for CAMP-style AD/SB reports.

STATUS: This is the next-generation parser, designed to be simpler and more
robust to changes. It avoids pre-grouping entries, letting the LLM handle
interpretation. When ready, this will replace parser.py.

This module parses Textract AnalyzeDocument JSON responses (with TABLE blocks)
and produces a simple intermediate structure per page:

{
  "pages": [
    {
      "page_num": 2,
      "lines": [
        {
          "line_index": 0,
          "table_index": 0,
          "row_index": 0,
          "raw_cells": [...],
          "text": "cell0 | cell1 | cell2 | ..."
        },
        ...
      ]
    }
  ]
}

Key design choices:
- We treat TABLE blocks as the canonical source of rows.
- For each CELL, we concatenate child WORD texts in reading order.
- For each ROW, we preserve all columns (empty cells become "").
- We do NOT:
  - group into entries
  - classify AD vs SB
  - use FORMS or LAYOUT

The LLM is responsible for interpreting / grouping / labeling based
on these row-wise lines.

ADAPTER MODE:
This file includes an adapter layer at the bottom that allows it to be
used as a drop-in replacement for parser.py. To swap parsers:
    mv src/textract/parser.py src/textract/parser_grouped.py
    mv src/textract/parser_new.py src/textract/parser.py

Usage as CLI:
    python -m src.textract.parser_new input.json output.json

Usage as module:
    from src.textract.parser_new import parse_textract_blocks
    result = parse_textract_blocks(blocks)
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel
from pydantic import Field

logger = logging.getLogger(__name__)


# ===== Pydantic Models =====


class ParsedLine(BaseModel):
    """Single table row rendered as a logical 'line'."""

    line_index: int = Field(description="Line index within the page (0-based)")
    table_index: int = Field(description="Index of the TABLE on this page (0-based)")
    row_index: int = Field(description="Row index within the TABLE (0-based)")
    raw_cells: list[str] = Field(description="Raw cell texts for this row")
    text: str = Field(description="Joined text representation of this row (for LLM input)")


class ParsedPage(BaseModel):
    """All lines for a single page."""

    page_num: int = Field(description="Page number (1-indexed)")
    lines: list[ParsedLine] = Field(default_factory=list, description="Lines on this page")


class ParsedTextractResult(BaseModel):
    """Complete parsed Textract result (pages → lines)."""

    pages: list[ParsedPage] = Field(default_factory=list, description="Pages with extracted lines")


# ===== Textract Block Helpers =====


def build_block_map(blocks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Build lookup map of block ID to block dictionary."""
    return {b["Id"]: b for b in blocks if "Id" in b}


def table_to_matrix(
    table_block: dict[str, Any],
    block_map: dict[str, dict[str, Any]],
) -> list[list[str]]:
    """Convert a TABLE block into a 2D matrix of cell texts.

    matrix[row][col] = cell text (may be empty string).
    """
    cells: list[dict[str, Any]] = []
    for rel in table_block.get("Relationships", []):
        if rel.get("Type") == "CHILD":
            for cid in rel.get("Ids", []):
                child = block_map.get(cid)
                if child and child.get("BlockType") == "CELL":
                    cells.append(child)

    if not cells:
        return []

    max_row = max(c["RowIndex"] for c in cells)
    max_col = max(c["ColumnIndex"] for c in cells)

    # Initialize empty matrix (0-indexed)
    mat: list[list[str]] = [["" for _ in range(max_col)] for _ in range(max_row)]

    for cell in cells:
        r = cell["RowIndex"] - 1  # Convert to 0-indexed
        cidx = cell["ColumnIndex"] - 1

        words: list[str] = []
        for rel in cell.get("Relationships", []):
            if rel.get("Type") == "CHILD":
                for wid in rel.get("Ids", []):
                    w = block_map.get(wid)
                    if w and w.get("BlockType") == "WORD":
                        t = w.get("Text")
                        if t:
                            words.append(t)

        mat[r][cidx] = " ".join(words).strip()

    return mat


# ===== Main Parsing Logic =====


def parse_textract_blocks(blocks: list[dict[str, Any]]) -> ParsedTextractResult:
    """Parse Textract blocks into simple page → lines structure.

    For each page:
      - Find all TABLE blocks on that page.
      - Convert each TABLE to a cell matrix.
      - For each row in each matrix, create a ParsedLine with:
          - line_index (per page)
          - table_index (per page)
          - row_index (per table)
          - raw_cells (all columns)
          - text (cells joined by " | ")

    No grouping, no AD/SB classification.
    """
    block_map = build_block_map(blocks)

    # Group TABLE blocks by page number
    tables_by_page: dict[int, list[dict[str, Any]]] = {}
    for b in blocks:
        if b.get("BlockType") == "TABLE":
            page = b.get("Page", 1)
            tables_by_page.setdefault(page, []).append(b)

    pages_out: list[ParsedPage] = []

    for page_num in sorted(tables_by_page.keys()):
        tables = tables_by_page[page_num]
        lines: list[ParsedLine] = []
        line_counter = 0

        for t_idx, table in enumerate(tables):
            matrix = table_to_matrix(table, block_map)
            if not matrix:
                continue

            for r_idx, row in enumerate(matrix):
                # raw_cells preserves all columns, including empties
                raw_cells = [c or "" for c in row]
                # text is a simple joined representation for LLM
                text = " | ".join(raw_cells).rstrip()

                # Skip rows that are completely empty
                if not text.strip():
                    continue

                lines.append(
                    ParsedLine(
                        line_index=line_counter,
                        table_index=t_idx,
                        row_index=r_idx,
                        raw_cells=raw_cells,
                        text=text,
                    )
                )
                line_counter += 1

        if lines:
            pages_out.append(ParsedPage(page_num=page_num, lines=lines))

    return ParsedTextractResult(pages=pages_out)


# ===== Prompt Formatting =====


def format_lines_for_prompt(page_lines: list[ParsedLine]) -> str:
    """Format parsed Textract lines for inclusion in LLM prompts.

    This is a simpler formatter for the line-based parser output.
    No grouping or classification - just raw table lines.

    Args:
        page_lines: List of ParsedLine objects for one page

    Returns:
        Formatted string showing all table rows as lines
    """
    if not page_lines:
        return "No Textract table data detected on this page."

    lines = []
    lines.append(f"## Textract Table Data ({len(page_lines)} lines)\n")

    for line in page_lines:
        # Use the pre-joined text representation
        lines.append(f"Line {line.line_index}: {line.text}")

    return "\n".join(lines)


# ===== CLI Entry Point =====


def main() -> int:
    """CLI entry point for parsing Textract JSON files."""
    parser = argparse.ArgumentParser(
        description="Parse Textract tables into simple page → lines structure (no grouping)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Parse Textract output (simple lines, no entry grouping)
  python -m src.textract.parser_new input.json output.json

  # Parse from validation harness folder
  python -m src.textract.parser_new validation_harness/2023_camp_adsi/textract/raw.json output.json
        """,
    )
    parser.add_argument("input_path", type=Path, help="Path to Textract AnalyzeDocument JSON file")
    parser.add_argument("output_path", type=Path, help="Path to write parsed lines JSON")
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging level (default: INFO)",
    )

    args = parser.parse_args()

    # Setup logging
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%SZ",
    )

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
        total_lines = sum(len(p.lines) for p in result.pages)
        logger.info(f"Parsed {total_lines} lines across {len(result.pages)} pages")
        for page in result.pages:
            logger.info(f"  Page {page.page_num}: {len(page.lines)} lines")
        logger.info(f"Output written to: {args.output_path}")

        return 0

    except Exception as e:
        logger.error(f"Failed to parse Textract data: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())


# =============================================================================
# ADAPTER LAYER - Drop-in replacement compatibility for parser.py
# =============================================================================
#
# TODO(tech-debt): This adapter enables swapping parsers by renaming files.
# When parser_new.py is renamed to parser.py, imports like:
#   from src.textract.parser import ParsedEntry, format_textract_for_prompt
# will work, but with different behavior:
#
# - ParsedEntry is aliased to ParsedLine (different structure)
# - format_textract_for_prompt formats lines instead of grouped entries
# - The LLM receives raw table lines and must do its own grouping/classification
#
# FUTURE: Create a proper abstraction layer with:
# 1. Parser interface (protocol/ABC)
# 2. Parser factory configurable via manifest
# 3. Separate formatter interface
# =============================================================================

# Type alias for import compatibility
# WARNING: ParsedLine has different fields than the original ParsedEntry:
#   - line_index (instead of entry_index)
#   - raw_cells (instead of raw_rows - single row, not list of rows)
#   - text (new field with pre-joined representation)
#   - NO entry_type (the LLM must classify)
ParsedEntry = ParsedLine


def format_textract_for_prompt(page_entries: list[ParsedLine]) -> str:
    """Adapter: Format lines for LLM prompt (drop-in replacement).

    This is an adapter function that allows parser_new.py to be used as a
    drop-in replacement for parser.py. It delegates to format_lines_for_prompt.

    Args:
        page_entries: List of ParsedLine objects (named 'entries' for compatibility)

    Returns:
        Formatted markdown string for LLM prompt
    """
    return format_lines_for_prompt(page_entries)
