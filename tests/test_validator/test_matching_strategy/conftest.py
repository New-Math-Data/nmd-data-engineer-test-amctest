"""Shared fixtures for matching strategy tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

# Path to test data directory
TEST_DATA_DIR = Path(__file__).parent.parent.parent / "data"


@pytest.fixture
def sample_textract_blocks() -> list[dict[str, Any]]:
    """Real Textract blocks from Camp Systems AD report (Page 2).

    Returns 71 blocks representing two complete AD entries:
    - AD 1974-08-09 R03 (recurring, complete fields)
    - AD 1988-20-04 (complied with)

    Includes LINE and WORD blocks with actual Textract geometry and confidence scores.
    """
    with (TEST_DATA_DIR / "textract" / "sample_ad_blocks.json").open() as f:
        return json.load(f)


@pytest.fixture
def sample_ad_entries() -> list[dict[str, Any]]:
    """Real AD entries extracted from Camp Systems report.

    Returns 4 AD entries with different compliance statuses:
    - 1974-08-09 R03 (Recurring)
    - 1988-20-04 (Complied With)
    - 2004-08-08 (N/A)
    - 2016-18-11 (Open)

    Each entry includes all fields: ad_number, description, dates, compliance info,
    extraction_metadata, and pdf_location_count.
    """
    with (TEST_DATA_DIR / "extracted" / "sample_ad_entries.json").open() as f:
        return json.load(f)


@pytest.fixture
def sample_ad_entry() -> dict[str, Any]:
    """Single real AD entry (1974-08-09 R03 - recurring).

    Returns a typical AD entry with all common fields populated from actual extraction.
    """
    with (TEST_DATA_DIR / "extracted" / "sample_ad_entries.json").open() as f:
        entries = json.load(f)
        return entries[0]  # First entry: 1974-08-09 R03


@pytest.fixture
def sample_ad_entry_with_metadata() -> dict[str, Any]:
    """Real AD entry with metadata fields (1974-08-09 R03).

    Returns an AD entry including metadata fields that matchers should filter:
    - extraction_metadata
    - pdf_locations (via location fixture)
    - pdf_location_count
    """
    with (TEST_DATA_DIR / "extracted" / "sample_ad_entries.json").open() as f:
        entries = json.load(f)
        return entries[0]  # Already includes extraction_metadata


@pytest.fixture
def sample_ad_locations() -> dict[str, Any]:
    """Real PDF location mappings for extracted AD fields.

    Returns location data for 4 AD entries, mapping each field to:
    - page number
    - bounding_box coordinates
    - textract_block_id
    - matched_text
    - clickable_url
    """
    with (TEST_DATA_DIR / "locations" / "sample_ad_locations.json").open() as f:
        return json.load(f)


@pytest.fixture
def sample_sb_entry() -> dict[str, Any]:
    """Sample SB entry (synthetic - no real SB data in test file).

    Returns a typical SB entry with common fields populated.
    Note: The test data file contained only AD entries, so this remains synthetic.
    """
    return {
        "sb_number": "ASL560XL-72-19",
        "description": "Engine maintenance procedure",
        "sb_type": "Mandatory",
        "compliance_date": "12-MAR-2021",
        "compliance_status": "N/A",
        "llm_confidence": 0.92,
    }


@pytest.fixture
def multi_entry_blocks() -> list[dict[str, Any]]:
    """Textract blocks containing multiple AD entries (from real data).

    Returns blocks representing two separate AD entries from page 2:
    - AD 1974-08-09 R03 (Y coordinates ~0.176-0.228)
    - AD 1988-20-04 (Y coordinates ~0.293-0.311)

    Useful for testing spatial filtering to prevent cross-entry contamination.
    """
    # Load real blocks and return all (contains 2 AD entries)
    with (TEST_DATA_DIR / "textract" / "sample_ad_blocks.json").open() as f:
        return json.load(f)


@pytest.fixture
def sample_table_blocks() -> list[dict[str, Any]]:
    """Sample Textract TABLE and CELL blocks (synthetic).

    Returns blocks representing a structured table with rows and cells.
    Note: Real data uses primarily LINE/WORD blocks, so this remains synthetic
    for testing table-specific matching strategies.
    """
    return [
        {
            "Id": "table-1",
            "BlockType": "TABLE",
            "Confidence": 99.0,
            "Relationships": [{"Type": "CHILD", "Ids": ["cell-1", "cell-2", "cell-3", "cell-4"]}],
            "Geometry": {"BoundingBox": {"Left": 0.05, "Top": 0.15, "Width": 0.9, "Height": 0.1}},
        },
        {
            "Id": "cell-1",
            "BlockType": "CELL",
            "RowIndex": 1,
            "ColumnIndex": 1,
            "Text": "FAA 2018-09-04",
            "Confidence": 99.5,
            "Relationships": [{"Type": "CHILD", "Ids": ["word-1", "word-2"]}],
            "Geometry": {"BoundingBox": {"Left": 0.05, "Top": 0.15, "Width": 0.2, "Height": 0.05}},
        },
        {
            "Id": "cell-2",
            "BlockType": "CELL",
            "RowIndex": 1,
            "ColumnIndex": 2,
            "Text": "ENGINE INSPECTION",
            "Confidence": 98.8,
            "Relationships": [{"Type": "CHILD", "Ids": ["word-3"]}],
            "Geometry": {"BoundingBox": {"Left": 0.25, "Top": 0.15, "Width": 0.4, "Height": 0.05}},
        },
        {
            "Id": "cell-3",
            "BlockType": "CELL",
            "RowIndex": 2,
            "ColumnIndex": 1,
            "Text": "07-AUG-2018",
            "Confidence": 99.2,
            "Relationships": [{"Type": "CHILD", "Ids": ["word-4"]}],
            "Geometry": {"BoundingBox": {"Left": 0.05, "Top": 0.20, "Width": 0.2, "Height": 0.05}},
        },
        {
            "Id": "cell-4",
            "BlockType": "CELL",
            "RowIndex": 2,
            "ColumnIndex": 2,
            "Text": "15-SEP-2020",
            "Confidence": 98.5,
            "Relationships": [{"Type": "CHILD", "Ids": ["word-5"]}],
            "Geometry": {"BoundingBox": {"Left": 0.25, "Top": 0.20, "Width": 0.2, "Height": 0.05}},
        },
        {
            "Id": "word-1",
            "BlockType": "WORD",
            "Text": "FAA",
            "Confidence": 99.8,
            "Geometry": {"BoundingBox": {"Left": 0.06, "Top": 0.15, "Width": 0.03, "Height": 0.02}},
        },
        {
            "Id": "word-2",
            "BlockType": "WORD",
            "Text": "2018-09-04",
            "Confidence": 99.5,
            "Geometry": {"BoundingBox": {"Left": 0.10, "Top": 0.15, "Width": 0.10, "Height": 0.02}},
        },
    ]
