"""Tests for Textract service."""

from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.textract import TextractOperationType
from src.textract import TextractService
from src.textract.exceptions import InvalidS3UriError
from src.textract.exceptions import TextractProcessingError
from src.textract.models import S3Location
from src.textract.models import TextractResponse


class TestS3Location:
    """Tests for S3Location model."""

    def test_from_uri_valid(self) -> None:
        """Test parsing a valid S3 URI."""
        uri = "s3://my-bucket/path/to/file.pdf"
        location = S3Location.from_uri(uri)

        assert location.bucket == "my-bucket"
        assert location.key == "path/to/file.pdf"
        assert location.uri == uri

    def test_from_uri_nested_path(self) -> None:
        """Test parsing S3 URI with nested path."""
        uri = "s3://bucket/deep/nested/path/file.pdf"
        location = S3Location.from_uri(uri)

        assert location.bucket == "bucket"
        assert location.key == "deep/nested/path/file.pdf"

    def test_from_uri_invalid_scheme(self) -> None:
        """Test that invalid URI scheme raises error."""
        with pytest.raises(InvalidS3UriError, match="must start with 's3://'"):
            S3Location.from_uri("http://bucket/key")

    def test_from_uri_missing_bucket(self) -> None:
        """Test that missing bucket raises error."""
        with pytest.raises(InvalidS3UriError, match="Invalid S3 URI format"):
            S3Location.from_uri("s3:///key")

    def test_from_uri_missing_key(self) -> None:
        """Test that missing key raises error."""
        with pytest.raises(InvalidS3UriError, match="Invalid S3 URI format"):
            S3Location.from_uri("s3://bucket/")

    def test_uri_property(self) -> None:
        """Test the uri property."""
        location = S3Location(bucket="test-bucket", key="test/key.pdf")
        assert location.uri == "s3://test-bucket/test/key.pdf"


class TestTextractService:
    """Tests for TextractService."""

    def test_init_default(self) -> None:
        """Test service initialization with default client manager."""
        service = TextractService()
        assert service.client_manager is not None

    def test_init_with_client_manager(self, aws_client_manager: Any) -> None:
        """Test service initialization with provided client manager."""
        service = TextractService(client_manager=aws_client_manager)
        assert service.client_manager == aws_client_manager

    @patch("src.textract.service.Path")
    def test_process_local_pdf_file_not_found(self, mock_path: MagicMock) -> None:
        """Test that FileNotFoundError is raised for missing local file."""
        mock_path_instance = MagicMock()
        mock_path_instance.exists.return_value = False
        mock_path.return_value = mock_path_instance

        service = TextractService()

        with pytest.raises(FileNotFoundError, match="Local file not found"):
            service.process_local_pdf(
                local_path="/nonexistent/file.pdf",
                output_s3_uri="s3://bucket/output",
            )

    def test_extract_text_from_blocks(self, mock_textract_response: dict[str, Any]) -> None:
        """Test text extraction from Textract blocks."""
        service = TextractService()
        blocks = mock_textract_response["Blocks"]

        text = service._extract_text_from_blocks(blocks)

        # Should extract only LINE blocks
        assert "This is a test document." in text
        assert "It contains multiple lines of text." in text
        # Should NOT include WORD or PAGE blocks
        assert text.count("This") == 1  # Only from LINE block, not WORD block

    def test_extract_text_from_blocks_empty(self) -> None:
        """Test text extraction from empty blocks."""
        service = TextractService()
        text = service._extract_text_from_blocks([])
        assert text == ""

    def test_get_s3_client(self, aws_client_manager: Any) -> None:
        """Test getting S3 client from client manager."""
        service = TextractService(client_manager=aws_client_manager)

        with patch.object(aws_client_manager, "get_client") as mock_get_client:
            mock_get_client.return_value = MagicMock()
            client = service._get_s3_client()

            mock_get_client.assert_called_once_with("s3")
            assert client is not None

    def test_get_textract_client(self, aws_client_manager: Any) -> None:
        """Test getting Textract client from client manager."""
        service = TextractService(client_manager=aws_client_manager)

        with patch.object(aws_client_manager, "get_client") as mock_get_client:
            mock_get_client.return_value = MagicMock()
            client = service._get_textract_client()

            mock_get_client.assert_called_once_with("textract")
            assert client is not None

    def test_validate_textract_response_empty_raw(self) -> None:
        """Test empty raw_response raises TextractProcessingError."""
        service = TextractService()
        response = TextractResponse(status="SUCCEEDED", extracted_text="ok")

        with pytest.raises(TextractProcessingError, match="empty raw_response"):
            service._validate_textract_response(response)

    def test_validate_textract_response_missing_blocks(self) -> None:
        """Test missing Blocks raises TextractProcessingError."""
        service = TextractService()
        response = TextractResponse(
            status="SUCCEEDED",
            extracted_text="ok",
            raw_response={"DocumentMetadata": {"Pages": 1}},
        )

        with pytest.raises(TextractProcessingError, match="no Blocks"):
            service._validate_textract_response(response)

    def test_validate_textract_response_empty_text(self) -> None:
        """Test empty extracted_text raises TextractProcessingError."""
        service = TextractService()
        response = TextractResponse(
            status="SUCCEEDED",
            extracted_text="   ",
            raw_response={"Blocks": [{"BlockType": "LINE", "Text": "x"}]},
        )

        with pytest.raises(TextractProcessingError, match="empty extracted_text"):
            service._validate_textract_response(response)


class TestTextractServiceIntegration:
    """Integration tests for TextractService with mocked AWS services."""

    def test_process_s3_pdf_with_detect_text(
        self,
        aws_client_manager: Any,
        textract_s3_buckets: dict[str, str],
        sample_pdf_bytes: bytes,
        mock_textract_response: dict[str, Any],
    ) -> None:
        """Test processing S3 PDF with detect_document_text operation."""
        service = TextractService(client_manager=aws_client_manager)

        # Upload test PDF to S3
        s3_client = service._get_s3_client()
        input_bucket = textract_s3_buckets["input"]
        output_bucket = textract_s3_buckets["output"]

        s3_client.put_object(
            Bucket=input_bucket,
            Key="test.pdf",
            Body=sample_pdf_bytes,
        )

        # Mock Textract response
        with patch.object(service, "_get_textract_client") as mock_get_textract:
            mock_textract_client = MagicMock()
            mock_textract_client.detect_document_text.return_value = mock_textract_response
            mock_get_textract.return_value = mock_textract_client

            # Process the PDF
            response = service.process_s3_pdf(
                input_s3_uri=f"s3://{input_bucket}/test.pdf",
                output_s3_uri=f"s3://{output_bucket}/results/test1",
                operation_type=TextractOperationType.DETECT_TEXT,
            )

            # Verify response
            assert response.status == "SUCCEEDED"
            assert "This is a test document." in response.extracted_text
            assert response.blocks_count == 4

            # Verify results saved to S3
            raw_response = s3_client.get_object(Bucket=output_bucket, Key="results/test1/raw.json")
            assert raw_response is not None

            text_response = s3_client.get_object(
                Bucket=output_bucket, Key="results/test1/extracted.txt"
            )
            assert text_response is not None

    def test_process_s3_pdf_raises_on_empty_blocks(
        self,
        aws_client_manager: Any,
        textract_s3_buckets: dict[str, str],
        sample_pdf_bytes: bytes,
    ) -> None:
        """Test empty Textract blocks fail validation."""
        service = TextractService(client_manager=aws_client_manager)

        s3_client = service._get_s3_client()
        input_bucket = textract_s3_buckets["input"]
        output_bucket = textract_s3_buckets["output"]

        s3_client.put_object(
            Bucket=input_bucket,
            Key="test.pdf",
            Body=sample_pdf_bytes,
        )

        empty_response = {
            "DocumentMetadata": {"Pages": 1},
            "JobStatus": "SUCCEEDED",
            "Blocks": [],
        }

        with patch.object(service, "_get_textract_client") as mock_get_textract:
            mock_textract_client = MagicMock()
            mock_textract_client.detect_document_text.return_value = empty_response
            mock_get_textract.return_value = mock_textract_client

            with pytest.raises(TextractProcessingError, match="no Blocks"):
                service.process_s3_pdf(
                    input_s3_uri=f"s3://{input_bucket}/test.pdf",
                    output_s3_uri=f"s3://{output_bucket}/results/test-empty",
                    operation_type=TextractOperationType.DETECT_TEXT,
                )
