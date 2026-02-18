"""Pydantic models for pipeline task inputs and outputs."""

from __future__ import annotations

from pydantic import BaseModel
from pydantic import Field
from pydantic import model_validator
from src.common.extraction_config import ExtractionApproach
from src.schemas.enums import ReportFamily


class ProcessDocumentInput(BaseModel):
    """Input for ProcessDocumentTask.

    Configuration values (approach, batch_size) are optional here because
    the extraction profile is the authoritative source. Task input can
    override profile settings, but if not provided, profile values are used.

    Attributes:
        pdf_s3_uri: S3 URI of the PDF to process
        output_s3_uri: Exact S3 URI for output file (parallel mode)
        page_numbers: Explicit list of page numbers to process (parallel mode)
        batch_id: Batch identifier for logging and output metadata (parallel mode)
        approach: Optional override for extraction approach (default: use profile)
        model_id: Optional Bedrock model ID override
        batch_size: Optional override for pages per LLM call (default: use profile)
        textract_cache_s3_uri: Optional S3 URI for pre-computed Textract results
    """

    pdf_s3_uri: str = Field(description="S3 URI of the PDF to process")

    # Output location - must be provided
    output_s3_uri: str | None = Field(
        default=None,
        description="Exact S3 URI for output file (parallel mode)",
    )

    # Page specification - parallel mode
    page_numbers: list[int] | None = Field(
        default=None,
        description="Explicit list of page numbers to process (parallel mode)",
    )

    # Batch identification for parallel mode
    batch_id: str | None = Field(
        default=None,
        description="Batch identifier for logging and output metadata",
    )

    # Extraction configuration
    approach: ExtractionApproach | None = Field(
        default=None,
        description="Extraction approach override: 'llm' or 'hybrid'. If None, uses profile.",
    )
    model_id: str | None = Field(default=None, description="Bedrock model ID override")
    batch_size: int | None = Field(
        default=None,
        ge=1,
        le=10,
        description="Pages per LLM call (1-10). If None, uses profile.",
    )
    textract_cache_s3_uri: str | None = Field(
        default=None,
        description="S3 URI for pre-computed Textract results (hybrid mode)",
    )

    # Document classification (runtime -- determined by classifier step)
    report_family: ReportFamily = Field(
        default=ReportFamily.ADSI,
        description="Report family (determined by classifier step). Default ADSI for backward compat.",
    )

    @model_validator(mode="after")
    def validate_output_and_mode_consistency(self):
        """Ensure parallel mode parameters are consistent."""
        if not self.output_s3_uri:
            raise ValueError("output_s3_uri is required for parallel processing")

        if not self.page_numbers:
            raise ValueError(
                "Parallel mode requires page_numbers: output_s3_uri is set but page_numbers is missing."
            )

        if not self.batch_id:
            raise ValueError(
                "Parallel mode requires batch_id: page_numbers is set but batch_id is missing. "
                "batch_id is needed for tracing and debugging batch failures."
            )

        return self


class ProcessDocumentOutput(BaseModel):
    """Output from ProcessDocumentTask.

    Attributes:
        status: Task status ("success" or "failed")
        pages_processed: Number of pages processed
        total_ads: Total ADs extracted
        total_sbs: Total SBs extracted
        output_s3_uri: S3 URI of the results file
        error: Error message if failed
    """

    status: str = Field(description="Task status")
    pages_processed: int = Field(default=0, description="Number of pages processed")
    total_ads: int = Field(default=0, description="Total ADs extracted")
    total_sbs: int = Field(default=0, description="Total SBs extracted")
    total_inspections: int = Field(default=0, description="Total Inspection records extracted")
    total_components: int = Field(default=0, description="Total Component records extracted")
    total_others: int = Field(default=0, description="Total Other records extracted")
    output_s3_uri: str | None = Field(default=None, description="S3 URI of results")
    error: str | None = Field(default=None, description="Error message if failed")
