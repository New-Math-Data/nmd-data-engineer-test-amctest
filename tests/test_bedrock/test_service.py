"""Tests for src/bedrock/service.py BedrockService."""

from __future__ import annotations

import json

import pytest
from botocore.exceptions import ClientError
from src.bedrock.exceptions import BedrockInvocationError
from src.bedrock.exceptions import BedrockResponseError
from src.bedrock.exceptions import BedrockValidationError
from src.bedrock.models import PageInput
from src.bedrock.request_builders import get_request_builder
from src.bedrock.request_builders.claude_builder import ClaudeRequestBuilder
from src.bedrock.request_builders.nova_builder import NovaRequestBuilder
from src.bedrock.response_parsers import get_response_parser
from src.bedrock.response_parsers.claude_parser import ClaudeResponseParser
from src.bedrock.response_parsers.nova_parser import NovaResponseParser
from src.bedrock.service import BedrockService
from src.schemas.examples import FewShotExample
from tests.test_bedrock.conftest import make_bedrock_invoke_response


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestBedrockServiceInit:
    """Tests for BedrockService initialization."""

    def test_init_with_custom_client_manager(self, mock_client_manager):
        """Service accepts injected AWSClientManager."""
        service = BedrockService(client_manager=mock_client_manager)
        assert service.client_manager is mock_client_manager

    def test_init_creates_default_client_manager(self):
        """Service creates default AWSClientManager if not provided."""
        service = BedrockService()
        assert service.client_manager is not None

    def test_init_loads_settings(self, mock_client_manager):
        """Settings are loaded during initialization."""
        service = BedrockService(client_manager=mock_client_manager)
        assert service.settings is not None

    def test_init_creates_request_builder(self, mock_client_manager):
        """Service creates model-specific request builder."""
        service = BedrockService(client_manager=mock_client_manager)
        assert service._request_builder is not None

    def test_init_creates_response_parser(self, mock_client_manager):
        """Service creates model-specific response parser."""
        service = BedrockService(client_manager=mock_client_manager)
        assert service._response_parser is not None


class TestBuildRequestBody:
    """Tests for request body building via request builders."""

    @pytest.fixture
    def claude_builder(self) -> ClaudeRequestBuilder:
        """Create Claude request builder for testing."""
        return ClaudeRequestBuilder()

    @pytest.fixture
    def nova_builder(self) -> NovaRequestBuilder:
        """Create Nova request builder for testing."""
        return NovaRequestBuilder()

    # Claude format tests
    def test_claude_anthropic_version(self, claude_builder):
        """Claude request has anthropic_version field."""
        result = claude_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        assert "anthropic_version" in result
        assert result["anthropic_version"] == "bedrock-2023-05-31"

    def test_claude_max_tokens(self, claude_builder):
        """Claude request has max_tokens field."""
        result = claude_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        assert "max_tokens" in result
        assert result["max_tokens"] == 16000

    def test_claude_temperature_zero(self, claude_builder):
        """Claude request has temperature: 0.0."""
        result = claude_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        assert "temperature" in result
        assert result["temperature"] == 0.0

    def test_claude_system_prompt_string(self, claude_builder):
        """Claude system prompt is a string (not list) when no examples."""
        result = claude_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        assert "system" in result
        assert isinstance(result["system"], str)
        assert result["system"] == "system prompt"

    def test_claude_document_format(self, claude_builder):
        """Claude document block has correct structure."""
        result = claude_builder.build_single_page_request(
            "pdf_base64_data", "test prompt", "system prompt"
        )
        messages = result["messages"]
        assert len(messages) == 1
        content = messages[0]["content"]
        # Find document block
        doc_block = next((c for c in content if c.get("type") == "document"), None)
        assert doc_block is not None
        assert doc_block["source"]["type"] == "base64"
        assert doc_block["source"]["media_type"] == "application/pdf"
        assert doc_block["source"]["data"] == "pdf_base64_data"

    def test_claude_text_block(self, claude_builder):
        """Claude text block contains the prompt."""
        result = claude_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        content = result["messages"][0]["content"]
        text_block = next((c for c in content if c.get("type") == "text"), None)
        assert text_block is not None
        assert text_block["text"] == "test prompt"

    # Nova format tests
    def test_nova_schema_version(self, nova_builder):
        """Nova request has schemaVersion field."""
        result = nova_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        assert "schemaVersion" in result
        assert result["schemaVersion"] == "messages-v1"

    def test_nova_system_list_format(self, nova_builder):
        """Nova system prompt is a list of objects with text key."""
        result = nova_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        assert "system" in result
        assert isinstance(result["system"], list)
        assert result["system"][0]["text"] == "system prompt"

    def test_nova_inference_config(self, nova_builder):
        """Nova has inferenceConfig with maxTokens and temperature."""
        result = nova_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        assert "inferenceConfig" in result
        assert result["inferenceConfig"]["maxTokens"] == 16000
        assert result["inferenceConfig"]["temperature"] == 0.0

    def test_nova_document_format(self, nova_builder):
        """Nova document block has correct structure."""
        result = nova_builder.build_single_page_request(
            "pdf_base64_data", "test prompt", "system prompt"
        )
        content = result["messages"][0]["content"]
        # Find document block in Nova format
        doc_block = next((c for c in content if "document" in c), None)
        assert doc_block is not None
        assert doc_block["document"]["format"] == "pdf"
        assert doc_block["document"]["source"]["bytes"] == "pdf_base64_data"

    def test_nova_text_block(self, nova_builder):
        """Nova text block contains the prompt."""
        result = nova_builder.build_single_page_request(
            "pdf_base64", "test prompt", "system prompt"
        )
        content = result["messages"][0]["content"]
        text_block = next((c for c in content if "text" in c), None)
        assert text_block is not None
        assert text_block["text"] == "test prompt"

    def test_claude_multi_page_examples_with_caching(self, claude_builder):
        """Claude multi-page request uses cache_control for system and last example."""
        example = FewShotExample(
            name="example-1",
            image_base64="image-data",
            image_media_type="image/png",
            expected_output={"page_num": 1, "ads": [], "sbs": [], "incomplete_entries": []},
        )
        result = claude_builder.build_multi_page_request(
            pages_data=[(b"pdf", 1)],
            prompt="final prompt",
            system_prompt="system prompt",
            examples=[example],
            enable_caching=True,
        )
        assert isinstance(result["system"], list)
        assert result["system"][0]["cache_control"]["type"] == "ephemeral"
        content = result["messages"][0]["content"]
        example_text_block = next(
            (c for c in content if c.get("type") == "text" and "Expected extraction" in c["text"]),
            None,
        )
        assert example_text_block is not None
        assert example_text_block["cache_control"]["type"] == "ephemeral"

    def test_nova_multi_page_examples_with_caching(self, nova_builder):
        """Nova multi-page request uses cachePoint for system and last example."""
        example = FewShotExample(
            name="example-1",
            image_base64="image-data",
            image_media_type="image/png",
            expected_output={"page_num": 1, "ads": [], "sbs": [], "incomplete_entries": []},
        )
        result = nova_builder.build_multi_page_request(
            pages_data=[(b"pdf", 1)],
            prompt="final prompt",
            system_prompt="system prompt",
            examples=[example],
            enable_caching=True,
        )
        assert isinstance(result["system"], list)
        assert result["system"][0]["cachePoint"]["type"] == "default"
        content = result["messages"][0]["content"]
        example_text_block = next(
            (c for c in content if "text" in c and "Expected extraction" in c["text"]),
            None,
        )
        assert example_text_block is not None
        assert example_text_block["cachePoint"]["type"] == "default"


class TestExtractTextFromResponse:
    """Tests for extract_text_content via response parsers."""

    @pytest.fixture
    def claude_parser(self) -> ClaudeResponseParser:
        """Create Claude response parser for testing."""
        return ClaudeResponseParser()

    @pytest.fixture
    def nova_parser(self) -> NovaResponseParser:
        """Create Nova response parser for testing."""
        return NovaResponseParser()

    # Claude response format tests
    def test_claude_extracts_from_content_array(self, claude_parser):
        """Claude: extracts text from content[] where type='text'."""
        response = {
            "content": [{"type": "text", "text": "extracted text"}],
        }
        result = claude_parser.extract_text_content(response)
        assert result == "extracted text"

    def test_claude_multiple_content_blocks(self, claude_parser):
        """Claude: finds text block among multiple content items."""
        response = {
            "content": [
                {"type": "thinking", "text": "thinking..."},
                {"type": "text", "text": "actual response"},
            ],
        }
        result = claude_parser.extract_text_content(response)
        assert result == "actual response"

    def test_claude_empty_content_returns_none(self, claude_parser):
        """Claude: empty content array returns None."""
        response = {"content": []}
        result = claude_parser.extract_text_content(response)
        assert result is None

    def test_claude_no_text_block_returns_none(self, claude_parser):
        """Claude: no type='text' block returns None."""
        response = {
            "content": [{"type": "thinking", "text": "only thinking"}],
        }
        result = claude_parser.extract_text_content(response)
        assert result is None

    # Nova response format tests
    def test_nova_extracts_from_output_message(self, nova_parser):
        """Nova: extracts from output.message.content[].text."""
        response = {
            "output": {
                "message": {
                    "content": [{"text": "nova response"}],
                }
            }
        }
        result = nova_parser.extract_text_content(response)
        assert result == "nova response"

    def test_nova_empty_content_returns_none(self, nova_parser):
        """Nova: empty content array returns None."""
        response = {"output": {"message": {"content": []}}}
        result = nova_parser.extract_text_content(response)
        assert result is None

    def test_nova_no_text_in_content_returns_none(self, nova_parser):
        """Nova: content without text key returns None."""
        response = {"output": {"message": {"content": [{"other": "data"}]}}}
        result = nova_parser.extract_text_content(response)
        assert result is None

    # Edge cases
    def test_malformed_response_returns_none(self, claude_parser):
        """Malformed response returns None."""
        response = {"unexpected": "structure"}
        result = claude_parser.extract_text_content(response)
        assert result is None


class TestParseResponse:
    """Tests for parse_single_page_response via response parsers."""

    @pytest.fixture
    def claude_parser(self) -> ClaudeResponseParser:
        """Create Claude response parser for testing."""
        return ClaudeResponseParser()

    def test_valid_json_parsed(self, claude_parser):
        """Valid JSON returns RawExtractionResult with parsed_data."""
        response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "page_num": 1,
                            "ads": [{"ad_number": "2022-01-01", "description": "Test AD"}],
                            "sbs": [],
                            "incomplete_entries": [],
                        }
                    ),
                }
            ]
        }
        result = claude_parser.parse_single_page_response(response, page_num=1)
        assert result.page_num == 1
        assert len(result.parsed_data["ads"]) == 1

    def test_strips_markdown_code_blocks_json(self, claude_parser):
        """```json ... ``` wrapper is removed."""
        json_content = json.dumps(
            {
                "page_num": 1,
                "ads": [],
                "sbs": [],
                "incomplete_entries": [],
            }
        )
        response = {"content": [{"type": "text", "text": f"```json\n{json_content}\n```"}]}
        result = claude_parser.parse_single_page_response(response, page_num=1)
        assert result.page_num == 1

    def test_strips_triple_backticks(self, claude_parser):
        """``` ... ``` wrapper is removed."""
        json_content = json.dumps(
            {
                "page_num": 1,
                "ads": [],
                "sbs": [],
                "incomplete_entries": [],
            }
        )
        response = {"content": [{"type": "text", "text": f"```\n{json_content}\n```"}]}
        result = claude_parser.parse_single_page_response(response, page_num=1)
        assert result.page_num == 1

    def test_page_num_from_response(self, claude_parser):
        """page_num is taken from parsed JSON."""
        response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "page_num": 5,
                            "ads": [],
                            "sbs": [],
                            "incomplete_entries": [],
                        }
                    ),
                }
            ]
        }
        result = claude_parser.parse_single_page_response(response, page_num=1)
        assert result.page_num == 5

    def test_page_num_fallback(self, claude_parser):
        """If page_num missing in JSON, uses function argument."""
        response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "ads": [],
                            "sbs": [],
                            "incomplete_entries": [],
                        }
                    ),
                }
            ]
        }
        result = claude_parser.parse_single_page_response(response, page_num=3)
        assert result.page_num == 3

    def test_ads_parsed_as_list(self, claude_parser):
        """ads array is parsed correctly."""
        response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "page_num": 1,
                            "ads": [
                                {"ad_number": "AD-1", "description": "First AD"},
                                {"ad_number": "AD-2", "description": "Second AD"},
                            ],
                            "sbs": [],
                            "incomplete_entries": [],
                        }
                    ),
                }
            ]
        }
        result = claude_parser.parse_single_page_response(response, page_num=1)
        assert len(result.parsed_data["ads"]) == 2

    def test_sbs_parsed_as_list(self, claude_parser):
        """sbs array is parsed correctly."""
        response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "page_num": 1,
                            "ads": [],
                            "sbs": [{"sb_number": "SB-1", "description": "Service bulletin"}],
                            "incomplete_entries": [],
                        }
                    ),
                }
            ]
        }
        result = claude_parser.parse_single_page_response(response, page_num=1)
        assert len(result.parsed_data["sbs"]) == 1

    def test_incomplete_entries_parsed(self, claude_parser):
        """incomplete_entries array is parsed correctly."""
        response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "page_num": 1,
                            "ads": [],
                            "sbs": [],
                            "incomplete_entries": ["2023-01-01"],
                        }
                    ),
                }
            ]
        }
        result = claude_parser.parse_single_page_response(response, page_num=1)
        assert len(result.parsed_data["incomplete_entries"]) == 1

    def test_raw_response_preserved(self, claude_parser):
        """raw_response field contains original response."""
        response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "page_num": 1,
                            "ads": [],
                            "sbs": [],
                            "incomplete_entries": [],
                        }
                    ),
                }
            ]
        }
        result = claude_parser.parse_single_page_response(response, page_num=1)
        assert result.raw_response == response

    # Error cases
    def test_invalid_json_raises_response_error(self, claude_parser):
        """Invalid JSON raises BedrockResponseError."""
        response = {"content": [{"type": "text", "text": "not valid json{"}]}
        with pytest.raises(BedrockResponseError, match="Invalid JSON"):
            claude_parser.parse_single_page_response(response, page_num=1)

    def test_empty_text_raises_response_error(self, claude_parser):
        """Empty text content raises BedrockResponseError."""
        response = {"content": []}
        with pytest.raises(BedrockResponseError, match="No text content"):
            claude_parser.parse_single_page_response(response, page_num=1)


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestExtractFromPage:
    """Tests for extract_page() public method."""

    @pytest.fixture
    def service(
        self,
        mock_client_manager,
        mock_bedrock_client,
        claude_success_response,
    ) -> BedrockService:
        """Create BedrockService with successful mock response."""
        mock_bedrock_client.invoke_model.return_value = make_bedrock_invoke_response(
            claude_success_response
        )
        return BedrockService(client_manager=mock_client_manager)

    # Validation tests
    def test_empty_pdf_bytes_raises(self, service):
        """Empty pdf_bytes raises BedrockValidationError."""
        with pytest.raises(BedrockValidationError, match="empty"):
            service.extract_page(
                pdf_bytes=b"",
                page_num=1,
                prompt="test prompt",
                system_prompt="test system prompt",
            )

    def test_page_num_zero_raises(self, service):
        """page_num=0 raises BedrockValidationError."""
        with pytest.raises(BedrockValidationError, match="page_num"):
            service.extract_page(
                pdf_bytes=b"test",
                page_num=0,
                prompt="test prompt",
                system_prompt="test system prompt",
            )

    def test_page_num_negative_raises(self, service):
        """page_num=-1 raises BedrockValidationError."""
        with pytest.raises(BedrockValidationError, match="page_num"):
            service.extract_page(
                pdf_bytes=b"test",
                page_num=-1,
                prompt="test prompt",
                system_prompt="test system prompt",
            )

    # Model ID handling
    def test_uses_default_model_from_profile(
        self, mock_client_manager, mock_bedrock_client, claude_success_response
    ):
        """When config=None, uses model_id from extraction profile."""
        mock_bedrock_client.invoke_model.return_value = make_bedrock_invoke_response(
            claude_success_response
        )
        service = BedrockService(client_manager=mock_client_manager)

        service.extract_page(
            pdf_bytes=b"test pdf",
            page_num=1,
            prompt="test prompt",
            system_prompt="test system prompt",
        )

        call_kwargs = mock_bedrock_client.invoke_model.call_args.kwargs
        assert "claude" in call_kwargs["modelId"].lower()

    def test_model_id_override_via_config(
        self, mock_client_manager, mock_bedrock_client, nova_success_response
    ):
        """Explicit model in config overrides settings."""
        from src.bedrock.models import ExtractionConfig
        from src.bedrock.models import ModelConfig

        mock_bedrock_client.invoke_model.return_value = make_bedrock_invoke_response(
            nova_success_response
        )
        config = ExtractionConfig(model=ModelConfig(model_id="amazon.nova-premier-v1:0"))
        service = BedrockService(
            client_manager=mock_client_manager,
            config=config,
        )

        service.extract_page(
            pdf_bytes=b"test pdf",
            page_num=1,
            prompt="test prompt",
            system_prompt="test system prompt",
        )

        call_kwargs = mock_bedrock_client.invoke_model.call_args.kwargs
        assert call_kwargs["modelId"] == "amazon.nova-premier-v1:0"

    # Successful extraction
    def test_successful_extraction(self, service, sample_pdf_bytes):
        """Full flow with mocked Bedrock client returns RawExtractionResult."""
        result = service.extract_page(
            pdf_bytes=sample_pdf_bytes,
            page_num=1,
            prompt="test prompt",
            system_prompt="test system prompt",
        )

        assert result.page_num == 1
        assert len(result.parsed_data["ads"]) == 1
        assert result.parsed_data["ads"][0]["ad_number"] == "2022-02-15 PARA (G)"

    def test_token_usage_recorded(self, service, sample_pdf_bytes):
        """token_usage is set on result."""
        result = service.extract_page(
            pdf_bytes=sample_pdf_bytes,
            page_num=1,
            prompt="test prompt",
            system_prompt="test system prompt",
        )
        # RawExtractionResult has token_usage, not processing_time_ms
        assert result.token_usage is not None

    # Error handling
    def test_client_error_raises_invocation_error(self, mock_client_manager, mock_bedrock_client):
        """ClientError raises BedrockInvocationError."""
        mock_bedrock_client.invoke_model.side_effect = ClientError(
            {"Error": {"Code": "ServiceException", "Message": "Test error"}},
            "InvokeModel",
        )
        service = BedrockService(client_manager=mock_client_manager)

        with pytest.raises(BedrockInvocationError, match="Failed to invoke"):
            service.extract_page(
                pdf_bytes=b"test",
                page_num=1,
                prompt="test prompt",
                system_prompt="test system prompt",
            )


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestExtractFromPages:
    """Tests for extract_pages() public method."""

    @pytest.fixture
    def service(
        self,
        mock_client_manager,
        mock_bedrock_client,
    ) -> BedrockService:
        """Create BedrockService with successful mock response."""
        multi_page_response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "pages": [
                                {"page_num": 1, "ads": [], "sbs": [], "incomplete_entries": []},
                                {"page_num": 2, "ads": [], "sbs": [], "incomplete_entries": []},
                            ]
                        }
                    ),
                }
            ],
            "usage": {"input_tokens": 100, "output_tokens": 50},
        }
        mock_bedrock_client.invoke_model.return_value = make_bedrock_invoke_response(
            multi_page_response
        )
        return BedrockService(client_manager=mock_client_manager)

    def test_empty_pages_raises(self, service: BedrockService) -> None:
        """Empty pages list raises BedrockValidationError."""
        with pytest.raises(BedrockValidationError, match="pages cannot be empty"):
            service.extract_pages([], prompt="p", system_prompt="s")

    def test_invalid_page_num_raises(self, service: BedrockService) -> None:
        """Invalid page_num raises BedrockValidationError."""
        bad_page = PageInput.model_construct(pdf_bytes=b"pdf", page_num=0, textract_entries=None)
        with pytest.raises(BedrockValidationError, match="page_num"):
            service.extract_pages([bad_page], prompt="p", system_prompt="s")

    def test_successful_multi_page_extraction(self, service: BedrockService) -> None:
        """Multi-page extraction returns per-page RawExtractionResult."""
        pages = [
            PageInput(pdf_bytes=b"pdf-1", page_num=1),
            PageInput(pdf_bytes=b"pdf-2", page_num=2),
        ]
        results = service.extract_pages(pages, prompt="test prompt", system_prompt="test system")
        assert set(results.keys()) == {1, 2}
        assert results[1].page_num == 1

    def test_client_error_raises_invocation_error(
        self, mock_client_manager, mock_bedrock_client
    ) -> None:
        """Bedrock invocation errors raise BedrockInvocationError."""
        mock_bedrock_client.invoke_model.side_effect = ClientError(
            {"Error": {"Code": "ServiceException", "Message": "Test error"}},
            "InvokeModel",
        )
        service = BedrockService(client_manager=mock_client_manager)
        pages = [PageInput(pdf_bytes=b"pdf-1", page_num=1)]
        with pytest.raises(BedrockInvocationError, match="Failed to invoke Bedrock"):
            service.extract_pages(pages, prompt="p", system_prompt="s")


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestExtractFromPagesHybrid:
    """Tests for extract_pages_hybrid() public method."""

    @pytest.fixture
    def service(
        self,
        mock_client_manager,
        mock_bedrock_client,
    ) -> BedrockService:
        """Create BedrockService with successful mock response."""
        multi_page_response = {
            "content": [
                {
                    "type": "text",
                    "text": json.dumps(
                        {
                            "pages": [
                                {"page_num": 1, "ads": [], "sbs": [], "incomplete_entries": []},
                                {"page_num": 2, "ads": [], "sbs": [], "incomplete_entries": []},
                            ]
                        }
                    ),
                }
            ],
            "usage": {"input_tokens": 100, "output_tokens": 50},
        }
        mock_bedrock_client.invoke_model.return_value = make_bedrock_invoke_response(
            multi_page_response
        )
        return BedrockService(client_manager=mock_client_manager)

    def test_empty_pages_raises(self, service: BedrockService) -> None:
        """Empty pages list raises BedrockValidationError."""
        with pytest.raises(BedrockValidationError, match="pages cannot be empty"):
            service.extract_pages_hybrid([], prompt="p", system_prompt="s")

    def test_invalid_page_num_raises(self, service: BedrockService) -> None:
        """Invalid page_num raises BedrockValidationError."""
        bad_page = PageInput.model_construct(pdf_bytes=b"pdf", page_num=0, textract_entries=[])
        with pytest.raises(BedrockValidationError, match="page_num"):
            service.extract_pages_hybrid([bad_page], prompt="p", system_prompt="s")

    def test_successful_multi_page_hybrid_extraction(self, service: BedrockService) -> None:
        """Hybrid multi-page extraction returns per-page RawExtractionResult."""
        pages = [
            PageInput(pdf_bytes=b"pdf-1", page_num=1, textract_entries=[]),
            PageInput(pdf_bytes=b"pdf-2", page_num=2, textract_entries=[]),
        ]
        results = service.extract_pages_hybrid(
            pages,
            prompt="test prompt",
            system_prompt="test system",
        )
        assert set(results.keys()) == {1, 2}
        assert results[1].page_num == 1

    def test_client_error_raises_invocation_error(
        self, mock_client_manager, mock_bedrock_client
    ) -> None:
        """Bedrock invocation errors raise BedrockInvocationError."""
        mock_bedrock_client.invoke_model.side_effect = ClientError(
            {"Error": {"Code": "ServiceException", "Message": "Test error"}},
            "InvokeModel",
        )
        service = BedrockService(client_manager=mock_client_manager)
        pages = [PageInput(pdf_bytes=b"pdf-1", page_num=1, textract_entries=[])]
        with pytest.raises(BedrockInvocationError, match="Failed to invoke Bedrock"):
            service.extract_pages_hybrid(pages, prompt="p", system_prompt="s")


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestRequestBuilderRegistry:
    """Tests for request builder registry functions."""

    def test_get_request_builder_claude(self):
        """get_request_builder returns ClaudeRequestBuilder for Claude models."""
        builder = get_request_builder("anthropic.claude-sonnet-4-20250514-v1:0")
        assert isinstance(builder, ClaudeRequestBuilder)

    def test_get_request_builder_nova(self):
        """get_request_builder returns NovaRequestBuilder for Nova models."""
        builder = get_request_builder("amazon.nova-premier-v1:0")
        assert isinstance(builder, NovaRequestBuilder)

    def test_get_request_builder_unknown_raises(self):
        """get_request_builder raises ValueError for unknown model family."""
        with pytest.raises(ValueError, match="Unknown model family"):
            get_request_builder("unknown.model-v1:0")


@pytest.mark.usefixtures("mock_bedrock_settings")
class TestResponseParserRegistry:
    """Tests for response parser registry functions."""

    def test_get_response_parser_claude(self):
        """get_response_parser returns ClaudeResponseParser for Claude models."""
        parser = get_response_parser("anthropic.claude-sonnet-4-20250514-v1:0")
        assert isinstance(parser, ClaudeResponseParser)

    def test_get_response_parser_nova(self):
        """get_response_parser returns NovaResponseParser for Nova models."""
        parser = get_response_parser("amazon.nova-premier-v1:0")
        assert isinstance(parser, NovaResponseParser)

    def test_get_response_parser_unknown_raises(self):
        """get_response_parser raises ValueError for unknown model family."""
        with pytest.raises(ValueError, match="Unknown model family"):
            get_response_parser("unknown.model-v1:0")
