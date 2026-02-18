"""Extractor-specific test fixtures.

Provides fixtures for testing page processors including sample records,
page results, and mock services.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

import pytest
from src.bedrock.models import ExtractionConfig
from src.bedrock.models import ModelConfig
from src.schemas.page import PageExtractionResult
from src.schemas.records import ADRecord
from src.schemas.records import ExtractionMetadata
from src.schemas.records import SBRecord
from src.schemas.records import TokenUsage


@pytest.fixture
def sample_extraction_metadata() -> ExtractionMetadata:
    """Create sample extraction metadata."""
    return ExtractionMetadata(
        llm_confidence=0.95,
        textract_match_confidence=0.0,
        verified=False,
        discrepancies=[],
    )


@pytest.fixture
def sample_ad(sample_extraction_metadata: ExtractionMetadata) -> ADRecord:
    """Create a sample ADRecord for testing."""
    return ADRecord(
        ad_number="2022-02-15 PARA (G)",
        description="Wing spar inspection required",
        regulatory_authority="FAA",
        search_keyword="2022-02-15 PARA (G)",
        amendment="39-12345",
        effective_date="15-JAN-2022",
        compliance_date="20-MAR-2023",
        compliance_hours=1250.5,
        compliance_cycles=450,
        recurring="No",
        next_due_date=None,
        next_due_hours=None,
        next_due_cycles=None,
        method_of_compliance="COMPLIED WITH",
        compliance_status="Complied With",
        pdf_locations={},
        extraction_metadata=sample_extraction_metadata,
    )


@pytest.fixture
def sample_sb(sample_extraction_metadata: ExtractionMetadata) -> SBRecord:
    """Create a sample SBRecord for testing."""
    return SBRecord(
        sb_number="ASL560XL-72-19",
        description="Engine maintenance procedure update",
        search_keyword="ASL560XL-72-19",
        sb_type="Mandatory",
        compliance_date="12-MAR-2021",
        compliance_hours=5234.5,
        compliance_cycles=1234,
        next_due_date=None,
        next_due_hours=None,
        next_due_cycles=None,
        compliance_status="Complied With",
        pdf_locations={},
        extraction_metadata=sample_extraction_metadata,
    )


@pytest.fixture
def sample_token_usage() -> TokenUsage:
    """Create sample token usage."""
    return TokenUsage(input_tokens=1500, output_tokens=800)


@pytest.fixture
def sample_page_result(
    sample_ad: ADRecord,
    sample_sb: SBRecord,
    sample_token_usage: TokenUsage,
) -> PageExtractionResult:
    """Create a sample PageExtractionResult for testing."""
    return PageExtractionResult(
        page_num=1,
        ads=[sample_ad],
        sbs=[sample_sb],
        incomplete_entries=[],
        processing_time_ms=1234.5,
        textract_blocks_count=150,
        token_usage=sample_token_usage,
    )


@pytest.fixture
def sample_ad_field_dict() -> dict[str, Any]:
    """Sample AD field as dictionary (simulating Bedrock output)."""
    return {
        "ad_number": "2023-05-10",
        "description": "Landing gear inspection",
        "regulatory_authority": "FAA",
        "search_keyword": "2023-05-10",
        "amendment": "39-54321",
        "effective_date": "10-MAY-2023",
        "compliance_date": None,
        "compliance_hours": 2000.0,
        "compliance_cycles": 500,
        "recurring": "Yes",
        "next_due_date": "10-NOV-2023",
        "next_due_hours": 4000.0,
        "next_due_cycles": 1000,
        "method_of_compliance": "Inspection completed per AD",
        "compliance_status": "Recurring",
        "llm_confidence": 0.92,
    }


@pytest.fixture
def sample_sb_field_dict() -> dict[str, Any]:
    """Sample SB field as dictionary (simulating Bedrock output)."""
    return {
        "sb_number": "SB-2023-001",
        "description": "Avionics software update",
        "search_keyword": "SB-2023-001",
        "sb_type": "Recommended",
        "compliance_date": "15-JUN-2023",
        "compliance_hours": None,
        "compliance_cycles": None,
        "next_due_date": None,
        "next_due_hours": None,
        "next_due_cycles": None,
        "compliance_status": "Complied With",
        "llm_confidence": 0.88,
    }


@pytest.fixture
def mock_bedrock_service() -> MagicMock:
    """Create a mock BedrockService."""
    mock = MagicMock()
    mock.config.few_shot = False
    return mock


@pytest.fixture
def mock_textract_service() -> MagicMock:
    """Create a mock TextractService."""
    mock = MagicMock()
    return mock


@pytest.fixture
def sample_textract_blocks() -> list[dict[str, Any]]:
    """Sample Textract blocks for testing."""
    return [
        {"BlockType": "PAGE", "Id": "page-1", "Page": 1, "Confidence": 99.9},
        {
            "BlockType": "LINE",
            "Id": "line-1",
            "Page": 1,
            "Text": "2022-02-15 PARA (G)",
            "Confidence": 99.5,
        },
        {
            "BlockType": "LINE",
            "Id": "line-2",
            "Page": 1,
            "Text": "Wing spar inspection required",
            "Confidence": 99.3,
        },
    ]


@pytest.fixture
def sample_textract_cache() -> dict[int, list[dict[str, Any]]]:
    """Sample Textract cache by page."""
    return {
        1: [
            {"BlockType": "PAGE", "Id": "page-1", "Page": 1},
            {"BlockType": "LINE", "Id": "line-1", "Page": 1, "Text": "AD Content"},
        ],
        2: [
            {"BlockType": "PAGE", "Id": "page-2", "Page": 2},
            {"BlockType": "LINE", "Id": "line-2", "Page": 2, "Text": "SB Content"},
        ],
    }


@pytest.fixture
def sample_extraction_config() -> ExtractionConfig:
    """Create sample extraction config."""
    return ExtractionConfig(
        model=ModelConfig(
            model_id="anthropic.claude-sonnet-4-20250514-v1:0",
            max_tokens=16000,
            max_tokens_multi_page=32000,
            temperature=0.0,
        ),
        few_shot=False,
        prompt_caching=True,
    )
