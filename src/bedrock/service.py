"""Bedrock service for multi-model PDF extraction.

This service supports multiple Bedrock models (Claude, Nova) with model-specific
request formats, delegating to specialized builders and parsers.

This service is prompt- and example-agnostic: the caller (PageProcessor)
provides prompt strings, system_prompt strings, and optional few-shot
examples. The service handles invocation, response parsing, and returns
raw parsed data.
"""

from __future__ import annotations

import base64
import json
import logging
import time
from typing import Any

from botocore.exceptions import BotoCoreError
from botocore.exceptions import ClientError
from src.aws.client import AWSClientManager
from src.bedrock.exceptions import BedrockInvocationError
from src.bedrock.exceptions import BedrockResponseError
from src.bedrock.exceptions import BedrockValidationError
from src.bedrock.models import ExtractionConfig
from src.bedrock.models import PageInput
from src.bedrock.models import RawExtractionResult
from src.bedrock.request_builders import get_request_builder
from src.bedrock.response_parsers import get_response_parser
from src.common.extraction_config import load_extraction_profile
from src.common.settings import get_settings
from src.common.timing import log_timing
from src.schemas.examples import FewShotExample


class BedrockService:
    """Service for extracting structured data from PDFs using AWS Bedrock.

    This service is prompt- and example-agnostic: callers provide prompt
    strings, system_prompt strings, and optional few-shot examples.
    The service handles invocation and returns RawExtractionResult
    (parsed JSON + token usage).

    Supported Models:
        - Claude (anthropic.claude-*): Claude Sonnet 4, Claude 3.5 Sonnet, etc.
        - Nova (amazon.nova-*): Nova Premier, Nova Pro, Nova Lite
    """

    def __init__(
        self,
        client_manager: AWSClientManager | None = None,
        config: ExtractionConfig | None = None,
    ) -> None:
        """Initialize Bedrock service.

        Args:
            client_manager: Optional AWSClientManager. If None, creates singleton instance.
            config: Optional ExtractionConfig containing model settings and extraction
                parameters. If None, creates default config using settings.
        """
        self.client_manager = client_manager or AWSClientManager()
        self.settings = get_settings()
        self.logger = logging.getLogger(__name__)

        # Use provided config or load from extraction profile
        if config is None:
            profile = load_extraction_profile()
            config = profile.to_extraction_config()
        self.config = config

        # Create model-specific request builder and response parser
        self._request_builder = get_request_builder(self.config.model.model_id)
        self._response_parser = get_response_parser(self.config.model.model_id)

    @log_timing("Bedrock extraction")
    def extract_page(
        self,
        pdf_bytes: bytes,
        page_num: int,
        prompt: str,
        system_prompt: str,
        examples: list[FewShotExample] | None = None,
    ) -> RawExtractionResult:
        """Extract data from a single PDF page.

        Args:
            pdf_bytes: PDF content as bytes.
            page_num: Page number being processed (1-indexed).
            prompt: Extraction prompt (built by caller, includes textract
                context for hybrid mode).
            system_prompt: System prompt (built by caller).
            examples: Optional few-shot examples (loaded by caller).

        Returns:
            RawExtractionResult with parsed JSON and token usage.

        Raises:
            BedrockValidationError: If input validation fails.
            BedrockInvocationError: If Bedrock invocation fails.
            BedrockResponseError: If response parsing fails.
        """
        if not pdf_bytes:
            raise BedrockValidationError("pdf_bytes cannot be empty")
        if page_num < 1:
            raise BedrockValidationError("page_num must be >= 1")

        start_time = time.time()
        model_id = self.config.model.model_id

        self.logger.info(
            "Extracting from page",
            extra={
                "page_num": page_num,
                "model_id": model_id,
                "pdf_size_bytes": len(pdf_bytes),
            },
        )

        try:
            raw_response = self._invoke_bedrock(pdf_bytes, prompt, system_prompt, examples)
            result = self._parse_response(raw_response, page_num)

            processing_time_ms = (time.time() - start_time) * 1000
            self.logger.info(
                "Extraction completed",
                extra={
                    "page_num": page_num,
                    "processing_time_ms": processing_time_ms,
                },
            )
            return result

        except (BotoCoreError, ClientError) as e:
            self.logger.error(
                "Bedrock invocation failed",
                extra={"page_num": page_num, "error": str(e)},
                exc_info=True,
            )
            raise BedrockInvocationError(
                f"Failed to invoke Bedrock for page {page_num}: {e}"
            ) from e

    @log_timing("Bedrock multi-page extraction")
    def extract_pages(
        self,
        pages: list[PageInput],
        prompt: str,
        system_prompt: str,
        examples: list[FewShotExample] | None = None,
    ) -> dict[int, RawExtractionResult]:
        """Extract data from multiple PDF pages in a single LLM call.

        Args:
            pages: List of PageInput objects containing pdf_bytes and page_num.
            prompt: Multi-page extraction prompt (built by caller).
            system_prompt: System prompt (built by caller).
            examples: Optional few-shot examples (loaded by caller).

        Returns:
            Dict mapping page_num to RawExtractionResult for each page.
        """
        start_time = time.time()

        if not pages:
            raise BedrockValidationError("pages cannot be empty")

        page_nums = [p.page_num for p in pages]
        if any(pn < 1 for pn in page_nums):
            raise BedrockValidationError("All page_num values must be >= 1")

        model_id = self.config.model.model_id

        self.logger.info(
            "Multi-page extraction starting",
            extra={
                "page_nums": page_nums,
                "page_count": len(pages),
                "model_id": model_id,
            },
        )

        try:
            raw_response = self._invoke_bedrock_multi_page(pages, prompt, system_prompt, examples)
            results = self._response_parser.parse_multi_page_response(raw_response, page_nums)

            processing_time_ms = (time.time() - start_time) * 1000
            avg_time_per_page = processing_time_ms / len(pages)

            self.logger.info(
                "Multi-page extraction completed",
                extra={
                    "page_count": len(pages),
                    "processing_time_ms": processing_time_ms,
                    "avg_time_per_page_ms": avg_time_per_page,
                },
            )
            return results

        except (BotoCoreError, ClientError) as e:
            self.logger.error(
                "Bedrock multi-page invocation failed",
                extra={"page_nums": page_nums, "error": str(e)},
                exc_info=True,
            )
            raise BedrockInvocationError(
                f"Failed to invoke Bedrock for pages {page_nums}: {e}"
            ) from e

    @log_timing("Bedrock multi-page hybrid extraction")
    def extract_pages_hybrid(
        self,
        pages: list[PageInput],
        prompt: str,
        system_prompt: str,
        examples: list[FewShotExample] | None = None,
    ) -> dict[int, RawExtractionResult]:
        """Extract data from multiple pages using hybrid approach in a single call.

        Args:
            pages: List of PageInput objects with pdf_bytes and page_num.
            prompt: Multi-page hybrid prompt (built by caller, includes textract context).
            system_prompt: System prompt (built by caller).
            examples: Optional few-shot examples (loaded by caller).

        Returns:
            Dict mapping page_num to RawExtractionResult for each page.
        """
        start_time = time.time()

        if not pages:
            raise BedrockValidationError("pages cannot be empty")

        page_nums = [p.page_num for p in pages]
        if any(pn < 1 for pn in page_nums):
            raise BedrockValidationError("All page_num values must be >= 1")

        model_id = self.config.model.model_id

        self.logger.info(
            "Multi-page hybrid extraction starting",
            extra={
                "page_nums": page_nums,
                "page_count": len(pages),
                "model_id": model_id,
            },
        )

        try:
            raw_response = self._invoke_bedrock_multi_page(pages, prompt, system_prompt, examples)
            results = self._response_parser.parse_multi_page_response(raw_response, page_nums)

            processing_time_ms = (time.time() - start_time) * 1000

            self.logger.info(
                "Multi-page hybrid extraction completed",
                extra={
                    "page_count": len(pages),
                    "processing_time_ms": processing_time_ms,
                },
            )
            return results

        except (BotoCoreError, ClientError) as e:
            self.logger.error(
                "Bedrock multi-page hybrid invocation failed",
                extra={"page_nums": page_nums, "error": str(e)},
                exc_info=True,
            )
            raise BedrockInvocationError(
                f"Failed to invoke Bedrock hybrid for pages {page_nums}: {e}"
            ) from e

    def _invoke_bedrock(
        self,
        pdf_bytes: bytes,
        prompt: str,
        system_prompt: str,
        examples: list[FewShotExample] | None = None,
    ) -> dict[str, Any]:
        """Invoke Bedrock with PDF and prompt using model-specific request format."""
        pdf_base64 = base64.b64encode(pdf_bytes).decode("utf-8")

        # Build request using model-specific builder
        request_body = self._request_builder.build_single_page_request(
            pdf_base64=pdf_base64,
            prompt=prompt,
            system_prompt=system_prompt,
            examples=examples,
            enable_caching=self.config.prompt_caching,
        )

        # Invoke Bedrock
        bedrock_client = self._get_bedrock_client()
        try:
            response = bedrock_client.invoke_model(
                modelId=self.config.model.model_id,
                body=json.dumps(request_body),
                contentType="application/json",
                accept="application/json",
            )
            return json.loads(response["body"].read())
        except (BotoCoreError, ClientError) as e:
            raise BedrockInvocationError(f"Failed to invoke Bedrock: {e}") from e

    def _invoke_bedrock_multi_page(
        self,
        pages: list[PageInput],
        prompt: str,
        system_prompt: str,
        examples: list[FewShotExample] | None = None,
    ) -> dict[str, Any]:
        """Invoke Bedrock with multiple PDF pages in a single request."""
        # Convert pages to format expected by builder
        pages_data = [(p.pdf_bytes, p.page_num) for p in pages]

        # Build request using model-specific builder
        request_body = self._request_builder.build_multi_page_request(
            pages_data=pages_data,
            prompt=prompt,
            system_prompt=system_prompt,
            examples=examples,
            enable_caching=self.config.prompt_caching,
        )

        # Invoke Bedrock
        bedrock_client = self._get_bedrock_client()
        try:
            response = bedrock_client.invoke_model(
                modelId=self.config.model.model_id,
                body=json.dumps(request_body),
                contentType="application/json",
                accept="application/json",
            )
            return json.loads(response["body"].read())
        except (BotoCoreError, ClientError) as e:
            raise BedrockInvocationError(f"Failed to invoke Bedrock for multi-page: {e}") from e

    def _parse_response(
        self,
        raw_response: dict[str, Any],
        page_num: int,
    ) -> RawExtractionResult:
        """Parse Bedrock response into RawExtractionResult."""
        try:
            return self._response_parser.parse_single_page_response(raw_response, page_num)
        except Exception as e:
            self.logger.error("Failed to parse Bedrock response", exc_info=True)
            raise BedrockResponseError(f"Failed to parse Bedrock response: {e}") from e

    def _get_bedrock_client(self) -> Any:
        """Get Bedrock runtime client from client manager."""
        endpoint_url = self.settings.bedrock_endpoint_url
        if endpoint_url:
            return self.client_manager.get_client("bedrock-runtime", endpoint_url=endpoint_url)
        return self.client_manager.get_client("bedrock-runtime")
