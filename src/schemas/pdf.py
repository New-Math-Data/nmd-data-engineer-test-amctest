"""PDF location models for linking extracted fields to source documents."""

from __future__ import annotations

from pydantic import BaseModel
from pydantic import Field


class BoundingBox(BaseModel):
    """Bounding box coordinates for a text element in PDF.

    Coordinates are normalized (0.0-1.0) relative to page dimensions.
    """

    left: float = Field(ge=0.0, le=1.0, description="Left coordinate")
    top: float = Field(ge=0.0, le=1.0, description="Top coordinate")
    width: float = Field(ge=0.0, le=1.0, description="Width")
    height: float = Field(ge=0.0, le=1.0, description="Height")


class PDFLocation(BaseModel):
    """PDF location metadata for a field.

    Links extracted field back to source location in PDF for auditability.
    """

    page: int = Field(ge=1, description="Page number (1-indexed)")
    bounding_box: BoundingBox = Field(description="Bounding box coordinates")
    textract_block_id: str = Field(description="Textract block ID")
    matched_text: str = Field(description="Actual text matched from Textract")

    @property
    def clickable_url(self) -> str:
        """Generate clickable PDF URL with page and coordinates."""
        return f"pdf://page{self.page}#x={self.bounding_box.left:.4f}&y={self.bounding_box.top:.4f}"
