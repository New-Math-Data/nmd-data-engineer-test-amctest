"""Tests for src/schemas/extraction.py envelope and metrics models."""

from __future__ import annotations

import pytest
from pydantic import ValidationError
from src.schemas.enums import ReportFamily
from src.schemas.extraction import SCHEMA_VERSION
from src.schemas.extraction import ExtractionEnvelope
from src.schemas.extraction import ExtractionMetrics
from src.schemas.records import ADRecord
from src.schemas.records import ComponentRecord
from src.schemas.records import InspectionRecord
from src.schemas.records import OtherRecord
from src.schemas.records import SBRecord


class TestExtractionMetrics:
    """Tests for ExtractionMetrics model."""

    def test_minimal(self) -> None:
        m = ExtractionMetrics(total_pages=10, pages_processed=10)
        assert m.total_ads == 0
        assert m.total_inspections == 0
        assert m.batch_ids == []

    def test_full(self) -> None:
        m = ExtractionMetrics(
            total_pages=100,
            pages_processed=100,
            total_ads=50,
            total_sbs=25,
            total_inspections=0,
            total_components=0,
            total_others=0,
            batches_aggregated=4,
            batch_ids=["batch_0001", "batch_0002", "batch_0003", "batch_0004"],
            coverage_validated=True,
        )
        assert m.total_ads == 50
        assert len(m.batch_ids) == 4

    def test_negative_pages_raises(self) -> None:
        with pytest.raises(ValidationError):
            ExtractionMetrics(total_pages=-1, pages_processed=0)


class TestExtractionEnvelope:
    """Tests for ExtractionEnvelope model."""

    def test_adsi_envelope(
        self,
        sample_ad_record: ADRecord,
        sample_sb_record: SBRecord,
    ) -> None:
        """ADSI report populates ads/sbs, leaves status arrays empty."""
        envelope = ExtractionEnvelope(
            report_family=ReportFamily.ADSI,
            ads=[sample_ad_record],
            sbs=[sample_sb_record],
            metadata=ExtractionMetrics(
                total_pages=10,
                pages_processed=10,
                total_ads=1,
                total_sbs=1,
            ),
        )
        assert envelope.schema_version == SCHEMA_VERSION
        assert envelope.report_family == ReportFamily.ADSI
        assert len(envelope.ads) == 1
        assert len(envelope.sbs) == 1
        assert envelope.inspections == []
        assert envelope.components == []
        assert envelope.others == []

    def test_status_envelope(
        self,
        sample_inspection_record: InspectionRecord,
        sample_component_record: ComponentRecord,
        sample_other_record: OtherRecord,
    ) -> None:
        """Status report populates inspections/components/others, leaves ADSI arrays empty."""
        envelope = ExtractionEnvelope(
            report_family=ReportFamily.STATUS,
            inspections=[sample_inspection_record],
            components=[sample_component_record],
            others=[sample_other_record],
            metadata=ExtractionMetrics(
                total_pages=50,
                pages_processed=50,
                total_inspections=1,
                total_components=1,
                total_others=1,
            ),
        )
        assert envelope.report_family == ReportFamily.STATUS
        assert envelope.ads == []
        assert envelope.sbs == []
        assert len(envelope.inspections) == 1
        assert len(envelope.components) == 1
        assert len(envelope.others) == 1

    def test_schema_version_default(self) -> None:
        envelope = ExtractionEnvelope(
            report_family=ReportFamily.ADSI,
            metadata=ExtractionMetrics(total_pages=1, pages_processed=1),
        )
        assert envelope.schema_version == SCHEMA_VERSION

    def test_serialization_roundtrip(self, sample_ad_record: ADRecord) -> None:
        """Ensure JSON serialization and deserialization are lossless."""
        envelope = ExtractionEnvelope(
            report_family=ReportFamily.ADSI,
            ads=[sample_ad_record],
            metadata=ExtractionMetrics(
                total_pages=5,
                pages_processed=5,
                total_ads=1,
            ),
        )
        json_str = envelope.model_dump_json()
        restored = ExtractionEnvelope.model_validate_json(json_str)
        assert restored.ads[0].ad_number == sample_ad_record.ad_number
        assert restored.schema_version == envelope.schema_version
        assert restored.report_family == envelope.report_family

    def test_missing_report_family_raises(self) -> None:
        with pytest.raises(ValidationError):
            ExtractionEnvelope(  # type: ignore[call-arg]
                metadata=ExtractionMetrics(total_pages=1, pages_processed=1),
            )

    def test_missing_metadata_raises(self) -> None:
        with pytest.raises(ValidationError):
            ExtractionEnvelope(report_family=ReportFamily.ADSI)  # type: ignore[call-arg]
