"""Pydantic models for Textract service operations."""

from enum import Enum
from typing import Any

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field


class TextractOperationType(str, Enum):
    """Supported Textract operation types.

    Attributes:
        DETECT_TEXT: Simple text detection (synchronous, fast)
        ANALYZE_DOCUMENT: Advanced analysis with tables/forms (synchronous)
        ANALYZE_ASYNC: Asynchronous document analysis for large documents
    """

    DETECT_TEXT = "detect_document_text"
    ANALYZE_DOCUMENT = "analyze_document"
    ANALYZE_ASYNC = "start_document_analysis"


class S3Location(BaseModel):
    """S3 location representation.

    Attributes:
        bucket: S3 bucket name
        key: S3 object key (path within bucket)
    """

    bucket: str = Field(..., description="S3 bucket name")
    key: str = Field(..., description="S3 object key")

    @property
    def uri(self) -> str:
        """Get the full S3 URI.

        Returns:
            str: S3 URI in format s3://bucket/key
        """
        return f"s3://{self.bucket}/{self.key}"

    @classmethod
    def from_uri(cls, s3_uri: str) -> "S3Location":
        """Parse an S3 URI into bucket and key components.

        Args:
            s3_uri: S3 URI in format s3://bucket/key

        Returns:
            S3Location: Parsed S3 location

        Raises:
            ValueError: If URI format is invalid

        Example:
            >>> loc = S3Location.from_uri("s3://my-bucket/path/to/file.pdf")
            >>> print(loc.bucket, loc.key)
            my-bucket path/to/file.pdf
        """
        from src.textract.exceptions import InvalidS3UriError

        if not s3_uri.startswith("s3://"):
            raise InvalidS3UriError(f"S3 URI must start with 's3://': {s3_uri}")

        uri_without_scheme = s3_uri[5:]  # Remove 's3://'
        parts = uri_without_scheme.split("/", 1)

        if len(parts) < 2 or not parts[0] or not parts[1]:
            raise InvalidS3UriError(f"Invalid S3 URI format (expected s3://bucket/key): {s3_uri}")

        return cls(bucket=parts[0], key=parts[1])


class TextractRequest(BaseModel):
    """Request parameters for Textract processing.

    Attributes:
        operation_type: Type of Textract operation to perform
        features: Optional analysis features (e.g., TABLES, FORMS, QUERIES)
        output_s3_uri: S3 URI where results should be saved
        input_s3_location: Optional S3 location of input document
    """

    operation_type: TextractOperationType = Field(
        default=TextractOperationType.ANALYZE_ASYNC,
        description="Type of Textract operation",
    )
    features: list[str] | None = Field(
        default=None,
        description="Analysis features for analyze operations (TABLES, FORMS, etc.)",
    )
    output_s3_uri: str = Field(..., description="S3 URI for output results")
    input_s3_location: S3Location | None = Field(
        default=None,
        description="S3 location of input document (if already in S3)",
    )


class TextractResponse(BaseModel):
    """Standardized response from Textract processing.

    Attributes:
        job_id: Textract job ID (for async operations)
        status: Processing status
        extracted_text: Parsed plain text from document
        raw_response: Complete raw response from Textract API
        output_s3_location: S3 location where results were saved
        page_count: Number of pages processed
        blocks_count: Number of text blocks detected
    """

    job_id: str | None = Field(default=None, description="Textract job ID for async operations")
    status: str = Field(..., description="Processing status")
    extracted_text: str = Field(default="", description="Extracted plain text")
    raw_response: dict[str, Any] = Field(default_factory=dict, description="Raw Textract response")
    output_s3_location: S3Location | None = Field(
        default=None, description="S3 location of saved results"
    )
    page_count: int | None = Field(default=None, description="Number of pages processed")
    blocks_count: int | None = Field(default=None, description="Number of blocks detected")

    model_config = ConfigDict(arbitrary_types_allowed=True)


# ===== Parser Models =====


class ParsedEntry(BaseModel):
    """Single AD/SB entry with raw table rows.

    Attributes:
        entry_index: Entry index within page (0-based)
        entry_type: Entry type - "ad", "sb", or "unknown"
        raw_rows: Raw table rows for this entry (list of cell values per row)
    """

    entry_index: int = Field(description="Entry index within page (0-based)")
    entry_type: str = Field(description="Entry type: 'ad', 'sb', or 'unknown'")
    raw_rows: list[list[str]] = Field(description="Raw table rows for this entry")


class ParsedPage(BaseModel):
    """Parsed entries for a single page.

    Attributes:
        page_num: Page number (1-indexed)
        entries: List of parsed entries found on this page
    """

    page_num: int = Field(description="Page number (1-indexed)")
    entries: list[ParsedEntry] = Field(default_factory=list, description="Parsed entries on page")


class ParsedTextractResult(BaseModel):
    """Complete parsed Textract result.

    Attributes:
        pages: List of pages with their parsed entries
    """

    pages: list[ParsedPage] = Field(default_factory=list, description="Pages with parsed entries")
