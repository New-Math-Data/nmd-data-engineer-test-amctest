"""Exceptions for Textract service operations."""

from src.common.exceptions import BluetailError


class TextractError(BluetailError):
    """Base exception for all Textract-related errors.

    Example:
        >>> raise TextractError("Failed to process document")
    """

    pass


class InvalidS3UriError(TextractError):
    """Raised when an S3 URI is malformed or invalid.

    Example:
        >>> raise InvalidS3UriError("Invalid S3 URI format: missing bucket")
    """

    pass


class TextractProcessingError(TextractError):
    """Raised when Textract processing fails.

    Example:
        >>> raise TextractProcessingError("Document analysis failed: unsupported format")
    """

    pass


class S3OperationError(TextractError):
    """Raised when S3 operations fail.

    Example:
        >>> raise S3OperationError("Failed to upload file to S3: access denied")
    """

    pass
