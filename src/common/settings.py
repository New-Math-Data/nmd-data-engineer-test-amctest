"""Runtime environment configuration using pydantic-settings.

For document processing settings (model, batch_size, etc.),
see config/extraction_profiles.yaml

This module handles environment-specific configuration:
- AWS credentials and region
- Endpoint overrides for local development (LocalStack)
- Logging settings
- Profile selection

In Lambda, these values come from environment variables set by Terraform
(see terraform/modules/lambda/main.tf). Defaults here are for local
development via .env; Terraform is the source of truth for deployed config.

Not all Lambda handlers use Settings — simpler handlers read os.environ
directly. Only process_document and run_textract use this via
AWSClientManager / BaseTask.
"""

from __future__ import annotations

from functools import lru_cache

from pydantic import AliasChoices
from pydantic import Field
from pydantic_settings import BaseSettings
from pydantic_settings import SettingsConfigDict


class Settings(BaseSettings):
    """Runtime environment settings loaded from environment variables.

    These settings control WHERE and HOW the application runs, not
    what it does (that's in extraction_profiles.yaml).

    Example:
        >>> from src.common.config import get_settings
        >>> settings = get_settings()
        >>> print(settings.aws_region)
        'us-west-2'
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        populate_by_name=True,  # Allow both field names and aliases
    )

    # =========================================================================
    # AWS Runtime Configuration
    # =========================================================================
    aws_profile: str | None = Field(
        default=None,
        validation_alias="AWS_PROFILE",
        description="AWS profile name (local dev only, Lambda uses IAM roles)",
    )
    aws_region: str = Field(
        default="us-west-2",
        validation_alias=AliasChoices("AWS_REGION", "AWS_DEFAULT_REGION"),
        description="AWS region for services",
    )

    # =========================================================================
    # Endpoint Overrides (for LocalStack in local development)
    # =========================================================================
    s3_endpoint_url: str | None = Field(
        default=None,
        validation_alias="S3_ENDPOINT_URL",
        description="S3 endpoint URL (for LocalStack)",
    )
    textract_endpoint_url: str | None = Field(
        default=None,
        validation_alias="TEXTRACT_ENDPOINT_URL",
        description="Textract endpoint URL (for LocalStack - limited support)",
    )
    bedrock_endpoint_url: str | None = Field(
        default=None,
        validation_alias="BEDROCK_ENDPOINT_URL",
        description="Bedrock endpoint URL (not supported in LocalStack)",
    )

    # =========================================================================
    # Profile Selection
    # =========================================================================
    extraction_profile: str = Field(
        default="default",
        validation_alias="EXTRACTION_PROFILE",
        description="Profile name from config/extraction_profiles.yaml",
    )

    # =========================================================================
    # Logging Configuration
    # =========================================================================
    app_log_level: str = Field(
        default="INFO",
        validation_alias="APP_LOG_LEVEL",
        description="Log level: DEBUG, INFO, WARNING, ERROR, CRITICAL",
    )
    app_log_format: str = Field(
        default="json",
        validation_alias="APP_LOG_FORMAT",
        description="Log format: 'json' (cloud) or 'text' (local)",
    )
    app_logger_prefix: str = Field(
        default="src",
        validation_alias="APP_LOGGER_PREFIX",
        description="Logger name prefix for application logs",
    )

    # =========================================================================
    # Textract Configuration (for per-page processing / validation harness)
    # =========================================================================
    textract_input_bucket: str = Field(
        default="test-input",
        validation_alias="TEXTRACT_INPUT_BUCKET",
        description="S3 bucket for temporary Textract uploads",
    )
    textract_output_bucket: str = Field(
        default="test-output",
        validation_alias="TEXTRACT_OUTPUT_BUCKET",
        description="S3 bucket for Textract output",
    )
    textract_operation_type: str = Field(
        default="analyze_document",
        validation_alias="TEXTRACT_OPERATION_TYPE",
        description="Textract operation: detect_text, analyze_document, analyze_async",
    )
    textract_features: str = Field(
        default="TABLES,FORMS,LAYOUT",
        validation_alias="TEXTRACT_FEATURES",
        description="Comma-separated Textract features",
    )

    # =========================================================================
    # Progress Tracking (SQS)
    # =========================================================================
    progress_queue_url: str | None = Field(
        default=None,
        validation_alias="PROGRESS_QUEUE_URL",
        description="SQS FIFO queue URL for job progress events (None disables)",
    )

    # =========================================================================
    # Validation / Audit Configuration
    # =========================================================================
    validation_confidence_threshold: float = Field(
        default=0.6,
        ge=0.0,
        le=1.0,
        validation_alias="VALIDATION_CONFIDENCE_THRESHOLD",
        description="LLM confidence below this flags a discrepancy (0.0-1.0)",
    )

    # =========================================================================
    # Textract Cache Configuration
    # =========================================================================
    textract_cache_version: int = Field(
        default=1,
        validation_alias="TEXTRACT_CACHE_VERSION",
        description="Cache version for Textract results (bump to invalidate)",
    )
    textract_cache_table_name: str | None = Field(
        default=None,
        validation_alias="TEXTRACT_CACHE_TABLE_NAME",
        description="DynamoDB table name for Textract cache index (None disables cross-job caching)",
    )


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Get cached settings instance.

    Returns:
        Settings: The application settings instance
    """
    return Settings()  # type: ignore[call-arg]
