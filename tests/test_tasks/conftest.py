"""Task-specific test fixtures.

Provides fixtures for testing pipeline tasks including mock extraction profiles
and sample input data structures.
"""

from __future__ import annotations

from typing import Any
from unittest.mock import patch

import pytest
from src.common.extraction_config import ExtractionProfile


@pytest.fixture
def mock_extraction_profile() -> ExtractionProfile:
    """Create a mock ExtractionProfile for task tests.

    Note: textract_features is not part of the profile - it comes from Settings.

    Returns:
        ExtractionProfile: Profile with default test settings
    """
    return ExtractionProfile(
        name="test-profile",
        model_id="anthropic.claude-sonnet-4-20250514-v1:0",
        max_tokens=16000,
        max_tokens_multi_page=32000,
        temperature=0.0,
        approach="llm",
        batch_size=5,
        few_shot=False,
        prompt_caching=True,
        examples=[],
    )


@pytest.fixture
def mock_hybrid_extraction_profile() -> ExtractionProfile:
    """Create a mock hybrid ExtractionProfile for task tests.

    Note: textract_features is not part of the profile - it comes from Settings.

    Returns:
        ExtractionProfile: Profile configured for hybrid extraction
    """
    return ExtractionProfile(
        name="test-hybrid-profile",
        model_id="anthropic.claude-sonnet-4-20250514-v1:0",
        max_tokens=16000,
        max_tokens_multi_page=32000,
        temperature=0.0,
        approach="hybrid",
        batch_size=5,
        few_shot=False,
        prompt_caching=True,
        examples=[],
    )


@pytest.fixture
def sample_process_document_input() -> dict[str, Any]:
    """Sample ProcessDocumentInput as a dictionary.

    Returns:
        Dict[str, Any]: Valid input for ProcessDocumentTask
    """
    return {
        "pdf_s3_uri": "s3://test-bucket/documents/test.pdf",
        "output_s3_uri": "s3://test-bucket/cached-results/batches/batch_0001_0001.json",
        "page_numbers": [1],
        "batch_id": "batch_0001_0001",
        "approach": "llm",
        "batch_size": 5,
    }


@pytest.fixture
def mock_load_extraction_profile(mock_extraction_profile: ExtractionProfile):
    """Fixture to patch load_extraction_profile to return mock profile.

    Args:
        mock_extraction_profile: The mock profile to return

    Yields:
        MagicMock: The patched function
    """
    with patch("src.tasks.process_document.load_extraction_profile") as mock_load:
        mock_load.return_value = mock_extraction_profile
        yield mock_load
