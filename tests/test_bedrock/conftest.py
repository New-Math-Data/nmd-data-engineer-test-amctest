"""Bedrock-specific test fixtures.

Provides mock fixtures for testing BedrockService and prompt modules
without hitting actual Bedrock APIs.
"""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import pytest
from src.aws.client import AWSClientManager
from src.bedrock.service import BedrockService
from src.textract.parser import ParsedEntry


@pytest.fixture
def mock_bedrock_client() -> MagicMock:
    """Create a mock Bedrock runtime client."""
    return MagicMock()


@pytest.fixture
def mock_client_manager(mock_bedrock_client: MagicMock) -> MagicMock:
    """Create a mock AWSClientManager that returns mock Bedrock client."""
    manager = MagicMock(spec=AWSClientManager)
    manager.get_client.return_value = mock_bedrock_client
    return manager


@pytest.fixture
def bedrock_service(
    mock_client_manager: MagicMock,
    mock_bedrock_settings: None,  # noqa: ARG001 - fixture dependency
) -> BedrockService:
    """Create BedrockService with mocked dependencies."""
    return BedrockService(client_manager=mock_client_manager)


@pytest.fixture
def claude_success_response() -> dict[str, Any]:
    """Mock successful Claude API response.

    Returns a properly structured Claude response with sample AD extraction.
    """
    return {
        "content": [
            {
                "type": "text",
                "text": json.dumps(
                    {
                        "page_num": 1,
                        "ads": [
                            {
                                "ad_number": "2022-02-15 PARA (G)",
                                "search_keyword": "2022-02-15 PARA (G)",
                                "description": "Wing spar inspection",
                                "regulatory_authority": "FAA",
                                "amendment": "39-12345",
                                "effective_date": "15-JAN-2022",
                                "compliance_date": "20-MAR-2023",
                                "compliance_hours": 1250.5,
                                "compliance_cycles": 450,
                                "recurring": "No",
                                "next_due_date": None,
                                "next_due_hours": None,
                                "next_due_cycles": None,
                                "method_of_compliance": "COMPLIED WITH",
                                "compliance_status": "Complied With",
                                "llm_confidence": 0.95,
                            }
                        ],
                        "sbs": [],
                        "incomplete_entries": [],
                    }
                ),
            }
        ],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": 1000, "output_tokens": 500},
    }


@pytest.fixture
def nova_success_response() -> dict[str, Any]:
    """Mock successful Nova API response.

    Returns a properly structured Nova response with sample SB extraction.
    """
    return {
        "output": {
            "message": {
                "role": "assistant",
                "content": [
                    {
                        "text": json.dumps(
                            {
                                "page_num": 1,
                                "ads": [],
                                "sbs": [
                                    {
                                        "sb_number": "ASL560XL-72-19",
                                        "search_keyword": "ASL560XL-72-19",
                                        "description": "Engine maintenance procedure",
                                        "sb_type": "Mandatory",
                                        "compliance_date": "12-MAR-2021",
                                        "compliance_hours": 5234.5,
                                        "compliance_cycles": 1234,
                                        "next_due_date": None,
                                        "next_due_hours": None,
                                        "next_due_cycles": None,
                                        "compliance_status": "Complied With",
                                        "llm_confidence": 0.92,
                                    }
                                ],
                                "incomplete_entries": [],
                            }
                        )
                    }
                ],
            }
        },
        "stopReason": "end_turn",
        "usage": {"inputTokens": 1000, "outputTokens": 500},
    }


@pytest.fixture
def claude_markdown_wrapped_response() -> dict[str, Any]:
    """Mock Claude response with JSON wrapped in markdown code blocks."""
    json_content = json.dumps(
        {
            "page_num": 1,
            "ads": [],
            "sbs": [],
            "incomplete_entries": [],
        }
    )
    return {
        "content": [
            {
                "type": "text",
                "text": f"```json\n{json_content}\n```",
            }
        ],
        "stop_reason": "end_turn",
    }


@pytest.fixture
def sample_parsed_entries() -> list[ParsedEntry]:
    """Sample parsed Textract entries for hybrid mode tests."""
    return [
        ParsedEntry(
            entry_index=0,
            entry_type="ad",
            raw_rows=[
                [
                    "FAA 2022-02-15",
                    "Wing spar inspection",
                    "",
                    "",
                    "15-FEB-2022",
                    "",
                    "O",
                    "COMPLIED WITH",
                ],
                ["", "", "MOS HRS/MSC AFL", "", "1234.5 500", "", "", ""],
            ],
        ),
        ParsedEntry(
            entry_index=1,
            entry_type="sb",
            raw_rows=[
                ["ASL560XL-72-19", "Engine maintenance", "", "", "", "", "O", "N/A"],
            ],
        ),
    ]


@pytest.fixture
def empty_parsed_entries() -> list[ParsedEntry]:
    """Empty list of parsed entries for testing edge cases."""
    return []


def make_bedrock_invoke_response(body: dict[str, Any]) -> dict[str, Any]:
    """Helper to create mock invoke_model response with streaming body.

    Args:
        body: The response body to return

    Returns:
        Dict mimicking boto3 invoke_model response structure
    """
    mock_body = MagicMock()
    mock_body.read.return_value = json.dumps(body).encode("utf-8")
    return {"body": mock_body}


@pytest.fixture
def setup_mock_bedrock_response(mock_bedrock_client: MagicMock):
    """Factory fixture for setting up mock Bedrock responses.

    Usage:
        def test_something(setup_mock_bedrock_response, claude_success_response):
            setup_mock_bedrock_response(claude_success_response)
            # Now mock_bedrock_client.invoke_model returns this response
    """

    def _setup(response_body: dict[str, Any]):
        mock_bedrock_client.invoke_model.return_value = make_bedrock_invoke_response(response_body)

    return _setup


# Model ID fixtures for parametrized tests
CLAUDE_MODEL_IDS = [
    "anthropic.claude-sonnet-4-20250514-v1:0",
    "anthropic.claude-opus-4-20250514-v1:0",
    "anthropic.claude-3-5-sonnet-20241022-v2:0",
    "anthropic.claude-3-haiku-20240307-v1:0",
]

NOVA_MODEL_IDS = [
    "amazon.nova-premier-v1:0",
    "amazon.nova-pro-v1:0",
    "amazon.nova-lite-v1:0",
]

INVALID_MODEL_IDS = [
    "mistral.mistral-large",
    "unknown.model-v1",
    "claude-sonnet",  # Missing provider prefix
    "",
]
