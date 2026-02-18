"""Textract service for processing PDF documents."""

import json
import logging
import time
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Any

from src.aws.client import AWSClientManager
from src.common.timing import log_timing
from src.textract.exceptions import S3OperationError
from src.textract.exceptions import TextractProcessingError
from src.textract.models import S3Location
from src.textract.models import TextractOperationType
from src.textract.models import TextractResponse

# Type-only imports for boto3-stubs (not imported at runtime)
if TYPE_CHECKING:
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_textract import TextractClient

logger = logging.getLogger(__name__)


class TextractService:
    """Service for processing documents with AWS Textract.

    This service provides methods to process PDF documents using AWS Textract,
    supporting both local files and files already in S3. It handles uploading,
    processing, and saving results in multiple formats.

    The service supports three operation types:
    - detect_document_text: Fast, synchronous text detection
    - analyze_document: Synchronous analysis with tables/forms
    - start_document_analysis: Asynchronous analysis for large documents (recommended for 300 pages)

    Example:
        >>> from src.textract.service import TextractService
        >>> service = TextractService()
        >>> # Process local PDF
        >>> response = service.process_local_pdf(
        ...     local_path="/path/to/document.pdf", output_s3_uri="s3://my-bucket/results/doc1"
        ... )
        >>> # Process S3 PDF
        >>> response = service.process_s3_pdf(
        ...     input_s3_uri="s3://input-bucket/document.pdf",
        ...     output_s3_uri="s3://output-bucket/results/doc1",
        ... )

    Attributes:
        client_manager: AWS client manager instance
    """

    def __init__(self, client_manager: AWSClientManager | None = None) -> None:
        """Initialize the Textract service.

        Args:
            client_manager: Optional AWS client manager. If not provided, uses singleton instance.
        """
        self.client_manager = client_manager or AWSClientManager()
        logger.info("Initialized TextractService")

    @log_timing("Textract local PDF processing")
    def process_local_pdf(
        self,
        local_path: str,
        output_s3_uri: str,
        operation_type: TextractOperationType = TextractOperationType.ANALYZE_ASYNC,
        features: list[str] | None = None,
        temp_s3_bucket: str | None = None,
    ) -> TextractResponse:
        """Process a local PDF file with Textract.

        Uploads the local PDF to S3, processes it with Textract, and saves results
        to the specified output location.

        Args:
            local_path: Path to local PDF file
            output_s3_uri: S3 URI where results should be saved (e.g., s3://bucket/prefix)
            operation_type: Type of Textract operation (default: async analysis)
            features: Optional list of features for analysis (e.g., ['TABLES', 'FORMS'])
            temp_s3_bucket: Optional S3 bucket for temporary upload. If not provided,
                           extracts bucket from output_s3_uri

        Returns:
            TextractResponse: Processing results with extracted text and metadata

        Raises:
            FileNotFoundError: If local file doesn't exist
            S3OperationError: If S3 upload fails
            TextractProcessingError: If Textract processing fails

        Example:
            >>> service = TextractService()
            >>> response = service.process_local_pdf(
            ...     local_path="/path/to/doc.pdf",
            ...     output_s3_uri="s3://my-bucket/results/doc1",
            ...     features=["TABLES", "FORMS"],
            ... )
            >>> print(f"Extracted {len(response.extracted_text)} characters")
        """
        logger.info(f"Processing local PDF: {local_path}")

        # Validate local file exists
        local_file = Path(local_path)
        if not local_file.exists():
            raise FileNotFoundError(f"Local file not found: {local_path}")

        # Determine temp S3 location for upload
        if temp_s3_bucket is None:
            output_location = S3Location.from_uri(output_s3_uri)
            temp_s3_bucket = output_location.bucket

        temp_key = f"temp/uploads/{local_file.name}"
        temp_s3_uri = f"s3://{temp_s3_bucket}/{temp_key}"

        logger.info(f"Uploading to temporary S3 location: {temp_s3_uri}")

        # Upload file to S3
        try:
            s3_client = self._get_s3_client()
            with local_file.open("rb") as f:
                s3_client.put_object(Bucket=temp_s3_bucket, Key=temp_key, Body=f)
            logger.info(f"Successfully uploaded to {temp_s3_uri}")
        except Exception as e:
            raise S3OperationError(f"Failed to upload file to S3: {str(e)}") from e

        # Process the uploaded file
        return self.process_s3_pdf(
            input_s3_uri=temp_s3_uri,
            output_s3_uri=output_s3_uri,
            operation_type=operation_type,
            features=features,
        )

    @log_timing("Textract S3 PDF processing")
    def process_s3_pdf(
        self,
        input_s3_uri: str,
        output_s3_uri: str,
        operation_type: TextractOperationType = TextractOperationType.ANALYZE_ASYNC,
        features: list[str] | None = None,
    ) -> TextractResponse:
        """Process a PDF file already in S3 with Textract.

        Args:
            input_s3_uri: S3 URI of input PDF (e.g., s3://bucket/path/doc.pdf)
            output_s3_uri: S3 URI where results should be saved (e.g., s3://bucket/results)
            operation_type: Type of Textract operation (default: async analysis)
            features: Optional list of features for analysis (e.g., ['TABLES', 'FORMS'])

        Returns:
            TextractResponse: Processing results with extracted text and metadata

        Raises:
            InvalidS3UriError: If S3 URIs are malformed
            TextractProcessingError: If Textract processing fails
            S3OperationError: If saving results to S3 fails

        Example:
            >>> service = TextractService()
            >>> response = service.process_s3_pdf(
            ...     input_s3_uri="s3://input-bucket/doc.pdf",
            ...     output_s3_uri="s3://output-bucket/results/doc1",
            ...     operation_type=TextractOperationType.ANALYZE_DOCUMENT,
            ...     features=["TABLES"],
            ... )
        """
        logger.info(f"Processing S3 PDF: {input_s3_uri}")

        # Parse S3 locations
        input_location = S3Location.from_uri(input_s3_uri)
        output_location = S3Location.from_uri(output_s3_uri)

        # Process based on operation type
        if operation_type == TextractOperationType.DETECT_TEXT:
            response = self._detect_document_text(input_location)
        elif operation_type == TextractOperationType.ANALYZE_DOCUMENT:
            response = self._analyze_document(input_location, features)
        elif operation_type == TextractOperationType.ANALYZE_ASYNC:
            response = self._analyze_document_async(input_location, features)
        else:
            raise TextractProcessingError(f"Unsupported operation type: {operation_type}")

        self._validate_textract_response(response)

        # Save results to S3
        self._save_results_to_s3(response, output_location)

        logger.info(f"Processing complete. Results saved to {output_s3_uri}")
        return response

    def _validate_textract_response(self, response: TextractResponse) -> None:
        """Validate Textract response is non-empty and usable."""
        if not response.raw_response:
            raise TextractProcessingError("Textract returned empty raw_response")

        blocks = response.raw_response.get("Blocks")
        if not isinstance(blocks, list) or not blocks:
            raise TextractProcessingError("Textract returned no Blocks in raw_response")

        if not response.extracted_text or not response.extracted_text.strip():
            raise TextractProcessingError("Textract returned empty extracted_text")

    def _detect_document_text(self, input_location: S3Location) -> TextractResponse:
        """Perform synchronous text detection.

        Args:
            input_location: S3 location of input document

        Returns:
            TextractResponse: Processing results
        """
        logger.info(f"Running detect_document_text on {input_location.uri}")

        try:
            textract_client = self._get_textract_client()
            response = textract_client.detect_document_text(
                Document={"S3Object": {"Bucket": input_location.bucket, "Name": input_location.key}}
            )

            extracted_text = self._extract_text_from_blocks(response.get("Blocks", []))  # type: ignore[arg-type]
            blocks_count = len(response.get("Blocks", []))

            return TextractResponse(
                status="SUCCEEDED",
                extracted_text=extracted_text,
                raw_response=response,  # type: ignore[arg-type]
                blocks_count=blocks_count,
            )
        except Exception as e:
            raise TextractProcessingError(f"Text detection failed: {str(e)}") from e

    def _analyze_document(
        self, input_location: S3Location, features: list[str] | None
    ) -> TextractResponse:
        """Perform synchronous document analysis.

        Args:
            input_location: S3 location of input document
            features: Optional analysis features

        Returns:
            TextractResponse: Processing results
        """
        logger.info(f"Running analyze_document on {input_location.uri}")

        try:
            textract_client = self._get_textract_client()

            # Set default features if not provided
            if features is None:
                features = ["TABLES", "FORMS"]

            response = textract_client.analyze_document(
                Document={
                    "S3Object": {"Bucket": input_location.bucket, "Name": input_location.key}
                },
                FeatureTypes=features,  # type: ignore[arg-type]
            )

            extracted_text = self._extract_text_from_blocks(response.get("Blocks", []))  # type: ignore[arg-type]
            blocks_count = len(response.get("Blocks", []))

            return TextractResponse(
                status="SUCCEEDED",
                extracted_text=extracted_text,
                raw_response=response,  # type: ignore[arg-type]
                blocks_count=blocks_count,
            )
        except Exception as e:
            raise TextractProcessingError(f"Document analysis failed: {str(e)}") from e

    def _analyze_document_async(
        self, input_location: S3Location, features: list[str] | None
    ) -> TextractResponse:
        """Perform asynchronous document analysis with polling.

        Recommended for large documents (300+ pages). Starts an async job and polls
        until completion.

        Args:
            input_location: S3 location of input document
            features: Optional analysis features

        Returns:
            TextractResponse: Processing results
        """
        logger.info(f"Starting async document analysis on {input_location.uri}")

        try:
            textract_client = self._get_textract_client()

            # Set default features if not provided
            if features is None:
                features = ["TABLES", "FORMS"]

            # Start async job
            start_response = textract_client.start_document_analysis(
                DocumentLocation={
                    "S3Object": {"Bucket": input_location.bucket, "Name": input_location.key}
                },
                FeatureTypes=features,  # type: ignore[arg-type]
            )

            job_id = start_response["JobId"]
            logger.info(f"Started Textract job: {job_id}")

            # Poll for completion
            max_attempts = 120  # 10 minutes with 5-second intervals
            attempt = 0

            while attempt < max_attempts:
                attempt += 1
                time.sleep(5)  # Wait 5 seconds between polls

                status_response = textract_client.get_document_analysis(JobId=job_id)
                status = status_response["JobStatus"]

                logger.debug(f"Job {job_id} status: {status} (attempt {attempt}/{max_attempts})")

                if status == "SUCCEEDED":
                    logger.info(f"Job {job_id} completed successfully")

                    # Get all results (handle pagination)
                    all_blocks = status_response.get("Blocks", [])
                    next_token = status_response.get("NextToken")

                    while next_token:
                        next_response = textract_client.get_document_analysis(
                            JobId=job_id, NextToken=next_token
                        )
                        all_blocks.extend(next_response.get("Blocks", []))
                        next_token = next_response.get("NextToken")

                    extracted_text = self._extract_text_from_blocks(all_blocks)  # type: ignore[arg-type]

                    return TextractResponse(
                        job_id=job_id,
                        status="SUCCEEDED",
                        extracted_text=extracted_text,
                        raw_response=status_response,  # type: ignore[arg-type]
                        blocks_count=len(all_blocks),
                    )

                elif status == "FAILED":
                    error_msg = status_response.get("StatusMessage", "Unknown error")
                    raise TextractProcessingError(f"Job {job_id} failed: {error_msg}")

                elif status in ["IN_PROGRESS", "PENDING"]:
                    continue  # Keep polling

            raise TextractProcessingError(f"Job {job_id} timed out after {max_attempts} attempts")

        except Exception as e:
            if isinstance(e, TextractProcessingError):
                raise
            raise TextractProcessingError(f"Async document analysis failed: {str(e)}") from e

    def _extract_text_from_blocks(self, blocks: list[dict[str, Any]]) -> str:
        """Extract plain text from Textract blocks.

        Args:
            blocks: List of Textract block objects

        Returns:
            str: Extracted plain text with line breaks preserved
        """
        lines = []
        for block in blocks:
            if block.get("BlockType") == "LINE":
                text = block.get("Text", "")
                if text:
                    lines.append(text)

        return "\n".join(lines)

    def _save_results_to_s3(self, response: TextractResponse, output_location: S3Location) -> None:
        """Save Textract results to S3 in multiple formats.

        Saves both raw JSON response and extracted text to S3.

        Args:
            response: Textract response to save
            output_location: S3 location for output (used as prefix)

        Raises:
            S3OperationError: If S3 operations fail
        """
        try:
            s3_client = self._get_s3_client()

            # Save raw JSON response
            raw_key = f"{output_location.key}/raw.json"
            raw_json = json.dumps(response.raw_response, indent=2)
            s3_client.put_object(
                Bucket=output_location.bucket,
                Key=raw_key,
                Body=raw_json.encode("utf-8"),
                ContentType="application/json",
            )
            logger.info(f"Saved raw JSON to s3://{output_location.bucket}/{raw_key}")

            # Save extracted text
            text_key = f"{output_location.key}/extracted.txt"
            s3_client.put_object(
                Bucket=output_location.bucket,
                Key=text_key,
                Body=response.extracted_text.encode("utf-8"),
                ContentType="text/plain",
            )
            logger.info(f"Saved extracted text to s3://{output_location.bucket}/{text_key}")

            # Update response with output location
            response.output_s3_location = output_location

        except Exception as e:
            raise S3OperationError(f"Failed to save results to S3: {str(e)}") from e

    def _get_textract_client(self) -> "TextractClient":
        """Get Textract client from client manager.

        Returns:
            BaseClient: Boto3 Textract client
        """
        return self.client_manager.get_client("textract")

    def _get_s3_client(self) -> "S3Client":
        """Get S3 client from client manager.

        Returns:
            BaseClient: Boto3 S3 client
        """
        return self.client_manager.get_client("s3")
