"""Tests for AWS client manager."""

import threading
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from botocore.exceptions import NoCredentialsError
from src.aws.client import AWSClientManager
from src.common.settings import Settings


def test_client_manager_singleton() -> None:
    """Test that AWSClientManager implements singleton pattern."""
    AWSClientManager.reset_instance()

    manager1 = AWSClientManager()
    manager2 = AWSClientManager()

    assert manager1 is manager2

    AWSClientManager.reset_instance()


def test_client_manager_with_settings(test_settings: Settings) -> None:
    """Test creating client manager with explicit settings.

    Args:
        test_settings: Test Settings instance
    """
    AWSClientManager.reset_instance()

    manager = AWSClientManager(settings=test_settings)

    assert manager.settings.aws_region == "us-east-1"
    assert manager.settings.aws_profile is None

    AWSClientManager.reset_instance()


@pytest.mark.usefixtures("mock_s3")
def test_client_manager_lazy_initialization(aws_client_manager: AWSClientManager) -> None:
    """Test that clients are lazily initialized.

    Args:
        aws_client_manager: Client manager fixture
    """
    # Clients dict should be empty initially
    assert len(aws_client_manager._clients) == 0

    # Get a client
    s3_client = aws_client_manager.get_client("s3")

    # Now clients dict should have one entry
    assert len(aws_client_manager._clients) == 1
    assert s3_client is not None


@pytest.mark.usefixtures("mock_s3")
def test_client_manager_caching(aws_client_manager: AWSClientManager) -> None:
    """Test that clients are cached and reused.

    Args:
        aws_client_manager: Client manager fixture
    """
    # Get the same client twice
    s3_client1 = aws_client_manager.get_client("s3")
    s3_client2 = aws_client_manager.get_client("s3")

    # Should be the same instance
    assert s3_client1 is s3_client2
    assert len(aws_client_manager._clients) == 1


def test_client_manager_multiple_services(aws_client_manager: AWSClientManager) -> None:
    """Test getting clients for multiple services.

    Args:
        aws_client_manager: Client manager fixture
        aws_credentials: Mock AWS credentials
    """
    with patch("boto3.client") as mock_boto_client:
        mock_boto_client.return_value = MagicMock()

        s3_client = aws_client_manager.get_client("s3")
        dynamodb_client = aws_client_manager.get_client("dynamodb")
        lambda_client = aws_client_manager.get_client("lambda")

        assert len(aws_client_manager._clients) == 3
        assert s3_client is not None
        assert dynamodb_client is not None
        assert lambda_client is not None


@pytest.mark.usefixtures("mock_s3")
def test_client_manager_reset(aws_client_manager: AWSClientManager) -> None:
    """Test resetting the client cache.

    Args:
        aws_client_manager: Client manager fixture
    """
    # Create a client
    _ = aws_client_manager.get_client("s3")
    assert len(aws_client_manager._clients) == 1

    # Reset cache
    aws_client_manager.reset()
    assert len(aws_client_manager._clients) == 0

    # Get client again - should be a new instance
    s3_client = aws_client_manager.get_client("s3")
    assert len(aws_client_manager._clients) == 1
    assert s3_client is not None


def test_client_manager_with_profile(test_settings_with_profile: Settings) -> None:
    """Test client manager with AWS profile.

    Args:
        test_settings_with_profile: Settings with profile set
        aws_credentials: Mock AWS credentials
    """
    AWSClientManager.reset_instance()

    manager = AWSClientManager(settings=test_settings_with_profile)

    # Mock boto3.Session to verify profile is used
    with patch("boto3.Session") as mock_session:
        mock_session_instance = MagicMock()
        mock_session.return_value = mock_session_instance
        mock_session_instance.client.return_value = MagicMock()

        manager.get_client("s3")

        # Verify Session was created with profile
        mock_session.assert_called_once_with(profile_name="test-profile")
        mock_session_instance.client.assert_called_once()

    AWSClientManager.reset_instance()


def test_client_manager_without_profile(test_settings: Settings) -> None:
    """Test client manager without AWS profile uses boto3.client directly.

    Args:
        test_settings: Settings without profile
        aws_credentials: Mock AWS credentials
    """
    AWSClientManager.reset_instance()

    manager = AWSClientManager(settings=test_settings)

    with patch("boto3.client") as mock_boto_client:
        mock_boto_client.return_value = MagicMock()

        manager.get_client("s3")

        # Verify boto3.client was called directly
        mock_boto_client.assert_called_once()
        call_args = mock_boto_client.call_args
        assert call_args[1]["service_name"] == "s3"
        assert call_args[1]["region_name"] == "us-east-1"

    AWSClientManager.reset_instance()


def test_client_manager_error_handling(aws_client_manager: AWSClientManager) -> None:
    """Test error handling when client creation fails.

    Args:
        aws_client_manager: Client manager fixture
    """
    with patch("boto3.client", side_effect=NoCredentialsError()), pytest.raises(NoCredentialsError):
        aws_client_manager.get_client("s3")


def test_client_manager_with_custom_endpoint(aws_client_manager: AWSClientManager) -> None:
    """Test client manager with custom endpoint URL (e.g., LocalStack).

    Args:
        aws_client_manager: Client manager fixture
        aws_credentials: Mock AWS credentials
    """
    with patch("boto3.client") as mock_boto_client:
        mock_boto_client.return_value = MagicMock()

        # Get client with custom endpoint
        aws_client_manager.get_client("s3", endpoint_url="http://localhost:4566")

        # Verify endpoint_url was passed
        call_args = mock_boto_client.call_args
        assert call_args[1]["endpoint_url"] == "http://localhost:4566"


def test_client_manager_cache_key_with_endpoint(aws_client_manager: AWSClientManager) -> None:
    """Test that different endpoints create different cache entries.

    Args:
        aws_client_manager: Client manager fixture
        aws_credentials: Mock AWS credentials
    """
    with patch("boto3.client") as mock_boto_client:
        mock_boto_client.return_value = MagicMock()

        # Get S3 client without endpoint
        _ = aws_client_manager.get_client("s3")

        # Get S3 client with endpoint
        _ = aws_client_manager.get_client("s3", endpoint_url="http://localhost:4566")

        # Should have 2 cache entries
        assert len(aws_client_manager._clients) == 2


@pytest.mark.usefixtures("mock_s3")
def test_client_manager_thread_safety(aws_client_manager: AWSClientManager) -> None:
    """Test that client manager is thread-safe.

    Args:
        aws_client_manager: Client manager fixture
    """
    clients = []

    def get_client() -> None:
        client = aws_client_manager.get_client("s3")
        clients.append(client)

    # Create multiple threads that get clients simultaneously
    threads = [threading.Thread(target=get_client) for _ in range(10)]

    for thread in threads:
        thread.start()

    for thread in threads:
        thread.join()

    # All threads should get the same client instance
    assert len(clients) == 10
    assert all(client is clients[0] for client in clients)

    # Only one client should be cached
    assert len(aws_client_manager._clients) == 1


def test_reset_instance_clears_singleton() -> None:
    """Test that reset_instance properly clears the singleton."""
    AWSClientManager.reset_instance()

    manager1 = AWSClientManager()
    manager1_id = id(manager1)

    AWSClientManager.reset_instance()

    manager2 = AWSClientManager()
    manager2_id = id(manager2)

    # Should be different instances
    assert manager1_id != manager2_id

    AWSClientManager.reset_instance()


def test_get_client_with_real_s3_operations(s3_client: Any) -> None:
    """Test actual S3 operations using moto-mocked client.

    Args:
        s3_client: Mocked S3 client from conftest fixture
    """
    # Create a bucket
    bucket_name = "test-bucket"
    s3_client.create_bucket(Bucket=bucket_name)

    # List buckets
    response = s3_client.list_buckets()
    assert len(response["Buckets"]) == 1
    assert response["Buckets"][0]["Name"] == bucket_name


@pytest.mark.usefixtures("mock_s3")
def test_client_manager_integration_with_moto(aws_client_manager: AWSClientManager) -> None:
    """Integration test using AWSClientManager with moto.

    Args:
        aws_client_manager: Client manager fixture
    """
    # Get S3 client from manager
    s3 = aws_client_manager.get_client("s3")

    # Perform S3 operations
    bucket_name = "integration-test-bucket"
    s3.create_bucket(Bucket=bucket_name)

    # Verify bucket was created
    response = s3.list_buckets()
    bucket_names = [bucket.get("Name", "") for bucket in response["Buckets"]]
    assert bucket_name in bucket_names


def test_monkeypatch_example(
    aws_client_manager: AWSClientManager, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Example test demonstrating monkeypatching for testing.

    Args:
        aws_client_manager: Client manager fixture
        monkeypatch: Pytest monkeypatch fixture
    """
    # Create a mock client
    mock_client = MagicMock()
    mock_client.list_buckets.return_value = {"Buckets": [{"Name": "mocked-bucket"}]}

    # Monkeypatch boto3.client to return our mock
    def mock_boto_client(*_args: Any, **_kwargs: Any) -> MagicMock:
        return mock_client

    monkeypatch.setattr("boto3.client", mock_boto_client)

    # Get client and verify it's our mock
    s3 = aws_client_manager.get_client("s3")
    response = s3.list_buckets()

    assert response["Buckets"][0].get("Name", "") == "mocked-bucket"


def test_settings_mismatch_warning() -> None:
    """Test that warning is raised when different settings is passed to existing singleton."""
    AWSClientManager.reset_instance()

    # First initialization
    settings1 = Settings(aws_region="us-east-1", aws_profile=None, _env_file=None)  # type: ignore
    _ = AWSClientManager(settings=settings1)

    # Second call with different settings should warn
    settings2 = Settings(aws_region="us-west-2", aws_profile="different-profile", _env_file=None)  # type: ignore

    with pytest.warns(UserWarning, match="AWSClientManager is a singleton"):
        _ = AWSClientManager(settings=settings2)

    AWSClientManager.reset_instance()


def test_settings_none_no_warning() -> None:
    """Test that no warning is raised when None settings is passed to existing singleton."""
    AWSClientManager.reset_instance()

    settings = Settings(aws_region="us-east-1", aws_profile=None, _env_file=None)  # type: ignore
    _ = AWSClientManager(settings=settings)

    # Second call with None should not warn (common pattern)
    manager2 = AWSClientManager()
    assert manager2 is not None

    AWSClientManager.reset_instance()


def test_cache_key_with_botocore_config(
    aws_client_manager: AWSClientManager,
) -> None:
    """Test that different botocore Config objects create different cache entries."""
    from botocore.config import Config

    with patch("boto3.client") as mock_boto_client:
        mock_boto_client.return_value = MagicMock()

        # Get client with default config
        _ = aws_client_manager.get_client("s3")

        # Get client with custom config
        custom_config = Config(read_timeout=300, connect_timeout=60)
        _ = aws_client_manager.get_client("s3", config=custom_config)

        # Get client with different custom config
        another_config = Config(read_timeout=600, connect_timeout=120)
        _ = aws_client_manager.get_client("s3", config=another_config)

        # Should have 3 cache entries (default + two custom configs)
        assert len(aws_client_manager._clients) == 3


def test_cache_key_same_botocore_config(aws_client_manager: AWSClientManager) -> None:
    """Test that identical botocore Config objects use same cache entry."""
    from botocore.config import Config

    with patch("boto3.client") as mock_boto_client:
        mock_boto_client.return_value = MagicMock()

        # Get client with custom config
        config1 = Config(read_timeout=300, connect_timeout=60, retries={"max_attempts": 2})
        client1 = aws_client_manager.get_client("s3", config=config1)

        # Get client with equivalent config (same values)
        config2 = Config(read_timeout=300, connect_timeout=60, retries={"max_attempts": 2})
        client2 = aws_client_manager.get_client("s3", config=config2)

        # Should be the same cached client
        assert client1 is client2
        assert len(aws_client_manager._clients) == 1


def test_endpoint_url_from_settings() -> None:
    """Test that endpoint URLs from Settings are automatically applied."""
    AWSClientManager.reset_instance()

    # Create settings with S3 endpoint URL
    settings = Settings(
        aws_region="us-east-1",
        aws_profile=None,
        s3_endpoint_url="http://localhost:4566",
        _env_file=None,  # type: ignore
    )
    manager = AWSClientManager(settings=settings)

    with patch("src.aws.client.boto3.client") as mock_boto_client:
        mock_boto_client.return_value = MagicMock()

        # Get S3 client - should automatically use endpoint from settings
        manager.get_client("s3")

        # Verify endpoint_url was passed
        call_args = mock_boto_client.call_args
        assert call_args[1]["endpoint_url"] == "http://localhost:4566"

    AWSClientManager.reset_instance()
