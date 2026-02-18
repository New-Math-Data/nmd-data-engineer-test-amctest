"""Shared pytest fixtures for testing."""

from collections.abc import Generator
from typing import Any

import boto3
import pytest
from moto import mock_aws
from src.aws.client import AWSClientManager
from src.common.settings import Settings
from src.common.settings import get_settings


@pytest.fixture(autouse=True)
def reset_settings_cache() -> Generator[None, None, None]:
    """Reset the Settings cache before each test."""
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def mock_aws_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set AWS environment variables for tests requiring AWS config."""
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "test-access-key")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "test-secret-key")
    monkeypatch.setenv("AWS_SESSION_TOKEN", "test-session-token")


@pytest.fixture
def mock_bedrock_settings(
    mock_aws_settings: None,  # noqa: ARG001 - fixture dependency, not used directly
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Set AWS and Bedrock environment variables for tests requiring Bedrock."""
    monkeypatch.setenv("BEDROCK_MODEL_ID", "anthropic.claude-sonnet-4-20250514-v1:0")


@pytest.fixture
def test_settings(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Create a test Settings instance.

    Returns:
        Settings: Test settings with us-east-1 region
    """
    # Clear env vars that would override our test values
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    get_settings.cache_clear()
    return Settings(_env_file=None, aws_profile=None, aws_region="us-east-1")  # type: ignore


@pytest.fixture
def test_settings_with_profile(monkeypatch: pytest.MonkeyPatch) -> Settings:
    """Create a test Settings instance with a profile.

    Returns:
        Settings: Test settings with profile and us-west-2 region
    """
    # Clear env vars that would override our test values
    monkeypatch.delenv("AWS_PROFILE", raising=False)
    monkeypatch.delenv("AWS_REGION", raising=False)
    monkeypatch.setenv("AWS_PROFILE", "test-profile")
    monkeypatch.setenv("AWS_REGION", "us-west-2")
    get_settings.cache_clear()
    return Settings(_env_file=None, aws_profile="test-profile", aws_region="us-west-2")  # type: ignore


@pytest.fixture
def aws_client_manager(test_settings: Settings) -> Generator[AWSClientManager, None, None]:
    """Create a fresh AWSClientManager instance for each test.

    This fixture ensures proper isolation between tests by resetting the
    singleton instance before and after each test.

    Args:
        test_settings: Test settings fixture

    Yields:
        AWSClientManager: Fresh client manager instance
    """
    # Reset singleton before test
    AWSClientManager.reset_instance()

    # Create new instance
    manager = AWSClientManager(settings=test_settings)

    yield manager

    # Clean up after test
    manager.reset()
    AWSClientManager.reset_instance()


@pytest.fixture
def mock_s3() -> Generator[None, None, None]:
    """Mock S3 service using moto.

    Args:
        aws_credentials: AWS credentials fixture to prevent real API calls

    Yields:
        None: S3 is mocked for the duration of the test

    Example:
        >>> def test_s3_operations(mock_s3):
        ...     s3 = boto3.client("s3", region_name="us-east-1")
        ...     s3.create_bucket(Bucket="test-bucket")
        ...     # ... test operations
    """
    with mock_aws():
        yield


@pytest.fixture
def mock_textract() -> Generator[None, None, None]:
    """Mock Textract service using moto.

    Args:
        aws_credentials: AWS credentials fixture to prevent real API calls

    Yields:
        None: Textract is mocked for the duration of the test
    """
    with mock_aws():
        yield


@pytest.fixture
def s3_client(mock_s3: Any) -> Any:  # noqa: ARG001
    """Create a mocked S3 client for testing.

    Args:
        mock_s3: S3 mock fixture
        aws_credentials: AWS credentials fixture

    Returns:
        S3 client instance with moto mocking enabled
    """
    return boto3.client("s3", region_name="us-east-1")


@pytest.fixture
def textract_client(mock_textract: Any) -> Any:  # noqa: ARG001
    """Create a mocked Textract client for testing.

    Args:
        mock_textract: Textract mock fixture
        aws_credentials: AWS credentials fixture

    Returns:
        Textract client instance with moto mocking enabled
    """
    return boto3.client("textract", region_name="us-east-1")


@pytest.fixture
def sample_pdf_bytes() -> bytes:
    """Create sample PDF bytes for testing.

    Returns:
        bytes: Minimal valid PDF content
    """
    # Minimal valid PDF structure
    return b"""%PDF-1.4
1 0 obj
<< /Type /Catalog /Pages 2 0 R >>
endobj
2 0 obj
<< /Type /Pages /Kids [3 0 R] /Count 1 >>
endobj
3 0 obj
<< /Type /Page /Parent 2 0 R /Resources << /Font << /F1 << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> >> >> /MediaBox [0 0 612 792] /Contents 4 0 R >>
endobj
4 0 obj
<< /Length 44 >>
stream
BT
/F1 12 Tf
100 700 Td
(Test PDF) Tj
ET
endstream
endobj
xref
0 5
0000000000 65535 f
0000000009 00000 n
0000000058 00000 n
0000000115 00000 n
0000000317 00000 n
trailer
<< /Size 5 /Root 1 0 R >>
startxref
410
%%EOF"""


@pytest.fixture
def mock_textract_response() -> dict[str, Any]:
    """Create a mock Textract response for testing.

    Returns:
        Dict[str, Any]: Mock Textract API response with blocks
    """
    return {
        "DocumentMetadata": {"Pages": 1},
        "JobStatus": "SUCCEEDED",
        "Blocks": [
            {
                "BlockType": "PAGE",
                "Id": "page-1",
                "Confidence": 99.9,
            },
            {
                "BlockType": "LINE",
                "Id": "line-1",
                "Text": "This is a test document.",
                "Confidence": 99.5,
            },
            {
                "BlockType": "LINE",
                "Id": "line-2",
                "Text": "It contains multiple lines of text.",
                "Confidence": 99.3,
            },
            {
                "BlockType": "WORD",
                "Id": "word-1",
                "Text": "This",
                "Confidence": 99.8,
            },
        ],
    }


@pytest.fixture
def textract_s3_buckets(s3_client: Any) -> dict[str, str]:
    """Create test S3 buckets for Textract operations.

    Args:
        s3_client: Mocked S3 client fixture

    Returns:
        Dict[str, str]: Dictionary with 'input' and 'output' bucket names
    """
    buckets = {
        "input": "test-textract-input",
        "output": "test-textract-output",
    }

    for bucket_name in buckets.values():
        s3_client.create_bucket(Bucket=bucket_name)

    return buckets
