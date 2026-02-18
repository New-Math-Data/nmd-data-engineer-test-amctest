"""Boto3 client manager with lazy initialization and caching."""

from __future__ import annotations

import threading
import warnings
from typing import TYPE_CHECKING
from typing import Any
from typing import overload

import boto3
from botocore.client import BaseClient
from botocore.config import Config
from src.common.settings import Settings
from src.common.settings import get_settings

# Type-only imports for boto3-stubs (not imported at runtime)
if TYPE_CHECKING:
    from typing import Literal

    from mypy_boto3_bedrock_runtime import BedrockRuntimeClient
    from mypy_boto3_dynamodb import DynamoDBClient
    from mypy_boto3_s3 import S3Client
    from mypy_boto3_sqs import SQSClient
    from mypy_boto3_textract import TextractClient


# Mapping of service names to Settings endpoint URL attributes
_ENDPOINT_URL_MAP = {
    "s3": "s3_endpoint_url",
    "textract": "textract_endpoint_url",
    "bedrock-runtime": "bedrock_endpoint_url",
}


class AWSClientManager:
    """Thread-safe manager for boto3 clients with lazy initialization and caching.

    This class implements a singleton pattern for managing boto3 clients. Clients are
    lazily initialized on first access and cached for reuse. The implementation is
    thread-safe using locks.

    Endpoint URLs from Settings are automatically applied for LocalStack support.

    Example:
        >>> aws = AWSClientManager()
        >>> s3_client = aws.get_client("s3")
        >>> textract_client = aws.get_client("textract")
        >>> aws.reset()  # Clear cache if needed
    """

    _instance: AWSClientManager | None = None
    _lock: threading.Lock = threading.Lock()

    def __init__(self, settings: Settings | None = None) -> None:
        """Initialize the client manager.

        Args:
            settings: Optional Settings instance. If not provided, uses get_settings().

        Note:
            Due to singleton pattern, __init__ may be called multiple times but only
            the first initialization takes effect.
        """
        # Only initialize if not already initialized (singleton)
        if not hasattr(self, "_initialized"):
            self._clients: dict[str, BaseClient] = {}
            self._client_lock = threading.Lock()
            self._settings = settings or get_settings()
            self._initialized = True
        elif settings is not None:
            # Warn if different settings passed to existing singleton
            warnings.warn(
                "AWSClientManager is a singleton. The provided settings will be ignored. "
                "Use reset_instance() first if you need to reinitialize.",
                UserWarning,
                stacklevel=2,
            )

    def __new__(cls, settings: Settings | None = None) -> AWSClientManager:  # noqa
        """Create or return the singleton instance."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    instance = super().__new__(cls)
                    cls._instance = instance
        return cls._instance

    @property
    def settings(self) -> Settings:
        """Get the Settings instance."""
        return self._settings

    # Type-safe overloads for common services
    @overload
    def get_client(
        self, service_name: Literal["bedrock-runtime"], **kwargs: Any
    ) -> BedrockRuntimeClient: ...

    @overload
    def get_client(self, service_name: Literal["dynamodb"], **kwargs: Any) -> DynamoDBClient: ...

    @overload
    def get_client(self, service_name: Literal["s3"], **kwargs: Any) -> S3Client: ...

    @overload
    def get_client(self, service_name: Literal["sqs"], **kwargs: Any) -> SQSClient: ...

    @overload
    def get_client(self, service_name: Literal["textract"], **kwargs: Any) -> TextractClient: ...

    @overload
    def get_client(self, service_name: str, **kwargs: Any) -> BaseClient: ...

    def get_client(self, service_name: str, **kwargs: Any) -> BaseClient:
        """Get or create a boto3 client for the specified service.

        Clients are cached and reused. The first call for a service creates the client,
        subsequent calls return the cached instance. Thread-safe.

        Endpoint URLs from Settings are automatically applied if configured
        (for LocalStack support).

        Args:
            service_name: AWS service name (e.g., 's3', 'textract', 'bedrock-runtime')
            **kwargs: Additional keyword arguments passed to boto3.client()

        Returns:
            The typed boto3 client for the specified service

        Raises:
            AWSClientError: If client creation fails
        """
        # Apply endpoint URL from settings if not explicitly provided
        if "endpoint_url" not in kwargs:
            endpoint_attr = _ENDPOINT_URL_MAP.get(service_name)
            if endpoint_attr:
                endpoint_url = getattr(self._settings, endpoint_attr, None)
                if endpoint_url:
                    kwargs["endpoint_url"] = endpoint_url

        # Create a cache key that includes service name and relevant kwargs
        cache_key = self._get_cache_key(service_name, kwargs)

        # Check if client already exists in cache
        if cache_key in self._clients:
            return self._clients[cache_key]

        # Create new client with thread safety
        with self._client_lock:
            # Double-check after acquiring lock
            if cache_key in self._clients:
                return self._clients[cache_key]

            # Build client creation parameters
            client_params: dict[str, Any] = {
                "service_name": service_name,
                "region_name": self._settings.aws_region,
                **kwargs,
            }

            # Add extended timeout for bedrock-runtime (vision models can take >60s)
            if service_name == "bedrock-runtime" and "config" not in kwargs:
                client_params["config"] = Config(
                    read_timeout=180,  # 3 minutes for vision model processing
                    retries={"max_attempts": 0},  # Let application handle retries
                )

            # Add profile if specified (local development only)
            client: BaseClient
            if self._settings.aws_profile:
                session = boto3.Session(profile_name=self._settings.aws_profile)
                client = session.client(**client_params)
            else:
                client = boto3.client(**client_params)

            self._clients[cache_key] = client
            return client

    def reset(self) -> None:
        """Clear all cached clients.

        Useful for testing or when you need to recreate clients with different
        configuration. Thread-safe.
        """
        with self._client_lock:
            self._clients.clear()

    @classmethod
    def reset_instance(cls) -> None:
        """Reset the singleton instance.

        This is primarily useful for testing to ensure a clean state between tests.
        Thread-safe.
        """
        with cls._lock:
            cls._instance = None

    def _get_cache_key(self, service_name: str, kwargs: dict[str, Any]) -> str:
        """Generate a cache key for a client based on service name and parameters."""
        # Include endpoint_url in cache key if provided (useful for LocalStack/Moto)
        endpoint = kwargs.get("endpoint_url", "")

        # Include botocore Config in cache key if provided
        config_key = ""
        if "config" in kwargs and kwargs["config"] is not None:
            config = kwargs["config"]
            config_parts = []
            if hasattr(config, "read_timeout") and config.read_timeout is not None:
                config_parts.append(f"rt={config.read_timeout}")
            if hasattr(config, "connect_timeout") and config.connect_timeout is not None:
                config_parts.append(f"ct={config.connect_timeout}")
            if hasattr(config, "retries") and config.retries is not None:
                config_parts.append(f"retries={config.retries}")
            if hasattr(config, "max_pool_connections") and config.max_pool_connections is not None:
                config_parts.append(f"mpc={config.max_pool_connections}")
            if hasattr(config, "region_name") and config.region_name is not None:
                config_parts.append(f"region={config.region_name}")
            config_key = ",".join(config_parts)

        return f"{service_name}:{endpoint}:{config_key}"
