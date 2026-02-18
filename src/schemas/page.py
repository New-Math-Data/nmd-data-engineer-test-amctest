"""Page-level extraction result models.

These models represent intermediate extraction results from a single page
before aggregation into the final ExtractionEnvelope.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from pydantic import Field
from pydantic import field_validator
from src.schemas.records import ADRecord
from src.schemas.records import ComponentRecord
from src.schemas.records import InspectionRecord
from src.schemas.records import OtherRecord
from src.schemas.records import SBRecord
from src.schemas.records import TokenUsage


class PageExtractionResult(BaseModel):
    """Result of extracting records from a single PDF page.

    Replaces both bedrock.models.ExtractionResult and
    extractor.models.PageResult with a unified model that supports
    all five record types.

    Attributes:
        page_num: Page number (1-indexed).
        ads: AD records extracted from this page.
        sbs: SB records extracted from this page.
        inspections: Inspection records extracted from this page.
        components: Component records extracted from this page.
        others: Other records extracted from this page.
        incomplete_entries: Entry identifiers that may span page boundaries.
        raw_response: Raw LLM response for debugging.
        processing_time_ms: Wall-clock processing time.
        textract_blocks_count: Number of Textract blocks used.
        token_usage: LLM token consumption.
    """

    page_num: int = Field(ge=1, description="Page number (1-indexed)")

    # Record arrays
    ads: list[ADRecord] = Field(default_factory=list, description="Extracted ADs")
    sbs: list[SBRecord] = Field(default_factory=list, description="Extracted SBs")
    inspections: list[InspectionRecord] = Field(
        default_factory=list, description="Extracted Inspections"
    )
    components: list[ComponentRecord] = Field(
        default_factory=list, description="Extracted Components"
    )
    others: list[OtherRecord] = Field(default_factory=list, description="Extracted Others")

    # Page-level metadata
    incomplete_entries: list[str] = Field(
        default_factory=list, description="Potentially incomplete entry identifiers"
    )

    @field_validator("incomplete_entries", mode="before")
    @classmethod
    def coerce_incomplete_entries(cls, v: list) -> list[str]:
        """Coerce dict entries to strings (LLM sometimes returns objects)."""
        return [str(item) if not isinstance(item, str) else item for item in v]

    raw_response: dict[str, Any] = Field(default_factory=dict, description="Raw LLM response")
    processing_time_ms: float | None = Field(
        default=None, description="Processing time in milliseconds"
    )
    textract_blocks_count: int = Field(default=0, description="Number of Textract blocks processed")
    token_usage: TokenUsage | None = Field(default=None, description="Token usage from LLM")

    @property
    def total_records(self) -> int:
        """Total number of records extracted from this page."""
        return (
            len(self.ads)
            + len(self.sbs)
            + len(self.inspections)
            + len(self.components)
            + len(self.others)
        )
