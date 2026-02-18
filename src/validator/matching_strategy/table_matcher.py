"""Table-based matching strategy using Textract TABLE/CELL blocks."""

from __future__ import annotations

import logging
from typing import Any

from rapidfuzz import fuzz
from src.validator.matching_strategy.matching_strategy import MatchingStrategy
from src.validator.models import BoundingBox
from src.validator.models import MatchResult
from src.validator.models import PDFLocation


class TableCell:
    """Represents a single cell in a Textract table.

    Attributes:
        row_index: Row number (1-indexed)
        col_index: Column number (1-indexed)
        text: Combined text from all content in the cell
        confidence: Textract confidence score
        bounding_box: Cell bounding box
        block_id: Textract block ID
    """

    def __init__(
        self,
        row_index: int,
        col_index: int,
        text: str,
        confidence: float,
        bounding_box: dict[str, float],
        block_id: str,
    ):
        self.row_index = row_index
        self.col_index = col_index
        self.text = text
        self.confidence = confidence
        self.bounding_box = bounding_box
        self.block_id = block_id

    def __repr__(self) -> str:
        return f"TableCell(row={self.row_index}, col={self.col_index}, text='{self.text[:30]}...')"


class TableMatcher(MatchingStrategy):
    """Matching strategy that uses Textract TABLE/CELL structure.

    This strategy is designed for tabular documents where each row represents
    a distinct entry (e.g., AD/SI reports). It prevents cross-row contamination
    by only matching fields within the same table row.

    Algorithm:
    1. Parse TABLE blocks into row/column structure
    2. Match primary field (ad_number/sb_number) to identify the row
    3. Match remaining fields only within cells from that row
    4. Use fuzzy matching for text comparison

    Example:
        >>> matcher = TableBasedMatcher(threshold=0.8)
        >>> entry = {"ad_number": "2018-09-04", "description": "..."}
        >>> matches = matcher.match_entry(entry, blocks, page_num=1)
    """

    def __init__(self, threshold: float = 0.8):
        """Initialize table-based matcher.

        Args:
            threshold: Minimum confidence threshold for matches (0.0-1.0)
        """
        if not 0.0 <= threshold <= 1.0:
            raise ValueError(f"Threshold must be between 0.0 and 1.0, got {threshold}")

        self.threshold = threshold
        self.logger = logging.getLogger(__name__)

    def can_handle(self, textract_blocks: list[dict[str, Any]]) -> bool:
        """Check if textract blocks contain TABLE structures.

        Args:
            textract_blocks: List of Textract blocks

        Returns:
            True if TABLE blocks are present
        """
        return any(block.get("BlockType") == "TABLE" for block in textract_blocks)

    def match_entry(
        self,
        entry: dict[str, Any],
        textract_blocks: list[dict[str, Any]],
        page_num: int,
    ) -> dict[str, MatchResult | None]:
        """Match entry fields using table row structure.

        Args:
            entry: Dictionary of field names to values
            textract_blocks: Textract blocks for the page
            page_num: Page number (1-indexed)

        Returns:
            Dictionary mapping field names to MatchResult objects
        """
        # Parse table structure
        tables = self._parse_tables(textract_blocks)

        if not tables:
            self.logger.warning(f"No tables found on page {page_num}")
            # Return None only for matchable fields
            return {
                field: None
                for field, value in entry.items()
                if self._is_matchable_field(field, value)
            }

        # Determine primary field for row identification
        primary_field = self._get_primary_field(entry)

        if not primary_field or primary_field not in entry:
            self.logger.warning(f"No primary field found in entry: {list(entry.keys())}")
            # Return None only for matchable fields
            return {
                field: None
                for field, value in entry.items()
                if self._is_matchable_field(field, value)
            }

        primary_value = entry[primary_field]

        # Find matching row across all tables
        matching_row_index = None
        matching_table = None

        for table in tables:
            row_index = self._find_matching_row(table, primary_value)
            if row_index is not None:
                matching_row_index = row_index
                matching_table = table
                break

        if matching_row_index is None or matching_table is None:
            self.logger.warning(
                f"Could not find row for {primary_field}='{primary_value}' on page {page_num}"
            )
            # Return None only for matchable fields
            return {
                field: None
                for field, value in entry.items()
                if self._is_matchable_field(field, value)
            }

        # Get cells from both rows (N and N+1)
        matching_row_cells = self._get_entry_cells(matching_table, matching_row_index)

        self.logger.info(
            f"Found matching entry at row {matching_row_index} "
            f"(spans rows {matching_row_index}-{matching_row_index + 1}) "
            f"with {len(matching_row_cells)} cells for {primary_field}='{primary_value}'"
        )

        # Match all fields within this row
        results: dict[str, MatchResult | None] = {}

        for field_name, field_value in entry.items():
            # Skip non-matchable fields (None, dicts, lists, metadata, etc.)
            if not self._is_matchable_field(field_name, field_value):
                results[field_name] = None
                continue

            match = self._match_field_in_row(str(field_value), matching_row_cells, page_num)
            results[field_name] = match

        return results

    def _parse_tables(
        self, textract_blocks: list[dict[str, Any]]
    ) -> list[dict[int, list[TableCell]]]:
        """Parse Textract blocks into table structures.

        Args:
            textract_blocks: List of all Textract blocks

        Returns:
            List of tables, where each table is a dict mapping row_index to list of cells
        """
        # Build block ID lookup
        block_map = {block["Id"]: block for block in textract_blocks}

        # Find all TABLE blocks
        table_blocks = [b for b in textract_blocks if b.get("BlockType") == "TABLE"]

        tables = []

        for table_block in table_blocks:
            # Get all CELL blocks for this table
            cells_dict: dict[int, list[TableCell]] = {}

            relationships = table_block.get("Relationships", [])
            for rel in relationships:
                if rel.get("Type") == "CHILD":
                    cell_ids = rel.get("Ids", [])

                    for cell_id in cell_ids:
                        cell_block = block_map.get(cell_id)
                        if not cell_block or cell_block.get("BlockType") != "CELL":
                            continue

                        # Extract cell properties
                        row_index = cell_block.get("RowIndex")
                        col_index = cell_block.get("ColumnIndex")

                        if row_index is None or col_index is None:
                            continue

                        # Get cell text from child WORD blocks
                        cell_text = self._get_cell_text(cell_block, block_map)

                        # Create TableCell object
                        cell = TableCell(
                            row_index=row_index,
                            col_index=col_index,
                            text=cell_text,
                            confidence=cell_block.get("Confidence", 0.0),
                            bounding_box=cell_block["Geometry"]["BoundingBox"],
                            block_id=cell_id,
                        )

                        # Group by row
                        if row_index not in cells_dict:
                            cells_dict[row_index] = []

                        cells_dict[row_index].append(cell)

            # Sort cells in each row by column index
            for row_cells in cells_dict.values():
                row_cells.sort(key=lambda c: c.col_index)

            tables.append(cells_dict)

        self.logger.info(f"Parsed {len(tables)} tables")
        return tables

    def _get_cell_text(self, cell_block: dict[str, Any], block_map: dict[str, Any]) -> str:
        """Extract text from a CELL block by combining child WORD blocks.

        Args:
            cell_block: CELL block
            block_map: Lookup of block ID to block

        Returns:
            Combined text from all WORD blocks in the cell
        """
        words = []

        relationships = cell_block.get("Relationships", [])
        for rel in relationships:
            if rel.get("Type") == "CHILD":
                child_ids = rel.get("Ids", [])

                for child_id in child_ids:
                    child_block = block_map.get(child_id)
                    if child_block and child_block.get("BlockType") == "WORD":
                        text = child_block.get("Text", "")
                        if text:
                            words.append(text)

        return " ".join(words)

    def _get_primary_field(self, entry: dict[str, Any]) -> str | None:
        """Determine the primary field for row identification.

        Args:
            entry: Entry dictionary

        Returns:
            Field name to use for row matching (ad_number or sb_number)
        """
        if "ad_number" in entry:
            return "ad_number"
        elif "sb_number" in entry:
            return "sb_number"
        return None

    def _find_matching_row(
        self, table: dict[int, list[TableCell]], primary_value: str
    ) -> int | None:
        """Find the table row index that contains the primary field value.

        Args:
            table: Table structure (row_index -> cells)
            primary_value: Value to search for (e.g., "2018-09-04")

        Returns:
            Row index if found, or None if not found
        """
        best_row_index = None
        best_score = 0.0

        primary_normalized = primary_value.strip()

        for row_index, cells in table.items():
            # Check all cells in the row for a match
            for cell in cells:
                if not cell.text:
                    continue

                # Use fuzzy matching
                score = fuzz.token_sort_ratio(primary_normalized, cell.text.strip()) / 100.0

                if score > best_score and score >= self.threshold:
                    best_score = score
                    best_row_index = row_index

        return best_row_index

    def _get_entry_cells(
        self, table: dict[int, list[TableCell]], start_row_index: int
    ) -> list[TableCell]:
        """Get all cells for a multi-row entry.

        AD/SB entries span 2 consecutive rows:
        - Row N: Primary field (ad_number/sb_number), description, disposition, MOC
        - Row N+1: Dates, compliance data, next due data, recurring status

        Args:
            table: Table structure (row_index -> cells)
            start_row_index: Starting row index (contains primary field)

        Returns:
            Combined list of cells from both rows
        """
        cells = []

        # Get cells from starting row
        if start_row_index in table:
            cells.extend(table[start_row_index])

        # Get cells from next row (if exists)
        next_row_index = start_row_index + 1
        if next_row_index in table:
            cells.extend(table[next_row_index])

        return cells

    def _match_field_in_row(
        self,
        field_value: str,
        row_cells: list[TableCell],
        page_num: int,
    ) -> MatchResult | None:
        """Match a field value within a specific table row.

        Args:
            field_value: Value to match
            row_cells: List of cells in the row
            page_num: Page number

        Returns:
            MatchResult if match found, None otherwise
        """
        best_cell = None
        best_score = 0.0

        field_normalized = field_value.strip()

        for cell in row_cells:
            if not cell.text:
                continue

            # Use token_sort_ratio for word order variations
            score = fuzz.token_sort_ratio(field_normalized, cell.text.strip()) / 100.0

            if score > best_score:
                best_score = score
                best_cell = cell

        if best_cell and best_score >= self.threshold:
            # Create MatchResult
            bbox = BoundingBox(
                left=best_cell.bounding_box["Left"],
                top=best_cell.bounding_box["Top"],
                width=best_cell.bounding_box["Width"],
                height=best_cell.bounding_box["Height"],
            )

            location = PDFLocation(
                page=page_num,
                bounding_box=bbox,
                textract_block_id=best_cell.block_id,
                matched_text=best_cell.text,
            )

            return MatchResult(
                llm_value=field_value,
                matched_value=best_cell.text,
                confidence=best_score,
                pdf_location=location,
                verified=best_score >= self.threshold,
            )

        return None
