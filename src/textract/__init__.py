"""Textract service for PDF document processing."""

from src.textract.exceptions import InvalidS3UriError
from src.textract.exceptions import S3OperationError
from src.textract.exceptions import TextractError
from src.textract.exceptions import TextractProcessingError
from src.textract.models import ParsedEntry
from src.textract.models import ParsedPage
from src.textract.models import ParsedTextractResult
from src.textract.models import S3Location
from src.textract.models import TextractOperationType
from src.textract.models import TextractRequest
from src.textract.models import TextractResponse
from src.textract.parser import parse_textract_blocks
from src.textract.service import TextractService
from src.textract.utils import index_blocks_by_page

__all__ = [
    # Service
    "TextractService",
    # Models
    "TextractOperationType",
    "TextractRequest",
    "TextractResponse",
    "S3Location",
    # Parser
    "ParsedEntry",
    "ParsedPage",
    "ParsedTextractResult",
    "parse_textract_blocks",
    # Exceptions
    "TextractError",
    "InvalidS3UriError",
    "TextractProcessingError",
    "S3OperationError",
    # Utils
    "index_blocks_by_page",
]
