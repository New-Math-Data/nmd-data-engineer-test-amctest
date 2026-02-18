"""Few-shot example data model.

This model is used by both the extractor (loading) and bedrock (request building)
layers, so it lives in schemas to avoid upward dependencies.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from pydantic import Field


class FewShotExample(BaseModel):
    """A single few-shot example with annotated image and expected output.

    Attributes:
        name: Name of the example (directory name)
        image_base64: Base64-encoded image data
        image_media_type: MIME type of the image (image/png or image/jpeg)
        expected_output: Expected ExtractionResult JSON for this example
    """

    name: str = Field(description="Name of the example")
    image_base64: str = Field(description="Base64-encoded image data")
    image_media_type: str = Field(description="MIME type (image/png or image/jpeg)")
    expected_output: dict[str, Any] = Field(description="Expected JSON output")
