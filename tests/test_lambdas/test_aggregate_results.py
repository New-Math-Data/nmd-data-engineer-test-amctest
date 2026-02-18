"""Tests for aggregate_results Lambda function."""

from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock
from unittest.mock import patch

import pytest
from src.lambdas.aggregate_results.handler import handler
from src.schemas.extraction import SCHEMA_VERSION
from tests.utils.s3_helpers import make_s3_body


class TestAggregateResultsHandler:
    """Tests for aggregate_results Lambda handler."""

    def _make_batch_output(
        self,
        batch_id: str,
        pages_processed: list[int],
        ads: list[dict] | None = None,
        sbs: list[dict] | None = None,
        inspections: list[dict] | None = None,
        components: list[dict] | None = None,
        others: list[dict] | None = None,
    ) -> bytes:
        """Create batch output JSON bytes with all 5 record types."""
        return json.dumps(
            {
                "batch_id": batch_id,
                "ads": ads or [],
                "sbs": sbs or [],
                "inspections": inspections or [],
                "components": components or [],
                "others": others or [],
                "page_coverage": {
                    "pages_requested": pages_processed,
                    "pages_processed": pages_processed,
                    "total_pages_in_batch": len(pages_processed),
                },
            }
        ).encode()

    def _make_event(
        self,
        batch_output_uris: list[str],
        output_s3_uri: str = "s3://bucket/output/final.json",
        total_pages: int = 50,
        report_family: str = "adsi",
    ) -> dict[str, Any]:
        """Build a handler event."""
        return {
            "batch_output_uris": batch_output_uris,
            "output_s3_uri": output_s3_uri,
            "total_pages": total_pages,
            "report_family": report_family,
        }

    def _get_s3_output(self, mock_s3: MagicMock) -> dict[str, Any]:
        """Extract the JSON body written to S3."""
        put_call = mock_s3.put_object.call_args
        return json.loads(put_call.kwargs["Body"])

    # ---- ExtractionEnvelope structure tests ----

    def test_output_has_extraction_envelope_shape(self) -> None:
        """Test final S3 output conforms to ExtractionEnvelope structure."""
        batch = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            ads=[{"ad_number": "AD-001", "source_page_number": 1}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch)
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            handler(
                self._make_event(
                    ["s3://bucket/batches/b1.json"],
                    total_pages=25,
                    report_family="adsi",
                ),
                None,
            )

        output = self._get_s3_output(mock_s3)

        # Envelope fields
        assert output["schema_version"] == SCHEMA_VERSION
        assert output["report_family"] == "adsi"

        # All 5 record arrays present
        assert isinstance(output["ads"], list)
        assert isinstance(output["sbs"], list)
        assert isinstance(output["inspections"], list)
        assert isinstance(output["components"], list)
        assert isinstance(output["others"], list)

        # Metadata
        assert output["metadata"]["total_pages"] == 25
        assert output["metadata"]["total_ads"] == 1
        assert output["metadata"]["total_sbs"] == 0
        assert output["metadata"]["total_inspections"] == 0
        assert output["metadata"]["total_components"] == 0
        assert output["metadata"]["total_others"] == 0

    # ---- ADSI aggregation tests ----

    def test_aggregate_two_adsi_batches(self) -> None:
        """Test aggregating two ADSI batch outputs."""
        batch1 = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            ads=[{"ad_number": "2022-01-01", "source_page_number": 5}],
        )
        batch2 = self._make_batch_output(
            "batch_0026_0050",
            pages_processed=list(range(26, 51)),
            ads=[{"ad_number": "2022-02-02", "source_page_number": 30}],
            sbs=[{"sb_number": "SB-001", "source_page_number": 40}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.side_effect = [
            make_s3_body(batch1),
            make_s3_body(batch2),
        ]
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            result = handler(
                self._make_event(
                    [
                        "s3://bucket/batches/batch_0001_0025.json",
                        "s3://bucket/batches/batch_0026_0050.json",
                    ],
                    total_pages=50,
                ),
                None,
            )

        assert result["status"] == "success"
        assert result["total_ads"] == 2
        assert result["total_sbs"] == 1
        assert result["total_inspections"] == 0
        assert result["total_components"] == 0
        assert result["total_others"] == 0
        assert result["pages_processed"] == 50
        assert result["coverage_validated"] is True

    def test_adsi_report_has_empty_status_arrays(self) -> None:
        """Test ADSI report produces empty inspections/components/others arrays."""
        batch = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            ads=[{"ad_number": "AD-001", "source_page_number": 1}],
            sbs=[{"sb_number": "SB-001", "source_page_number": 5}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch)
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            handler(
                self._make_event(
                    ["s3://bucket/batches/b1.json"],
                    total_pages=25,
                    report_family="adsi",
                ),
                None,
            )

        output = self._get_s3_output(mock_s3)
        assert len(output["ads"]) == 1
        assert len(output["sbs"]) == 1
        assert output["inspections"] == []
        assert output["components"] == []
        assert output["others"] == []

    # ---- Status report aggregation tests ----

    def test_aggregate_status_report_batches(self) -> None:
        """Test aggregating status report outputs with inspections/components/others."""
        batch1 = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            inspections=[{"inspection_name": "Annual", "source_page_number": 3}],
            components=[{"component_name": "Engine", "source_page_number": 10}],
        )
        batch2 = self._make_batch_output(
            "batch_0026_0050",
            pages_processed=list(range(26, 51)),
            inspections=[{"inspection_name": "Phase 2", "source_page_number": 30}],
            others=[{"description": "Note item", "source_page_number": 45}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.side_effect = [
            make_s3_body(batch1),
            make_s3_body(batch2),
        ]
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            result = handler(
                self._make_event(
                    [
                        "s3://bucket/batches/b1.json",
                        "s3://bucket/batches/b2.json",
                    ],
                    total_pages=50,
                    report_family="status",
                ),
                None,
            )

        assert result["status"] == "success"
        assert result["total_ads"] == 0
        assert result["total_sbs"] == 0
        assert result["total_inspections"] == 2
        assert result["total_components"] == 1
        assert result["total_others"] == 1
        assert result["pages_processed"] == 50

        output = self._get_s3_output(mock_s3)
        assert output["report_family"] == "status"
        assert output["schema_version"] == SCHEMA_VERSION

    def test_status_report_has_empty_adsi_arrays(self) -> None:
        """Test status report produces empty ads/sbs arrays."""
        batch = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            inspections=[{"inspection_name": "Annual", "source_page_number": 1}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch)
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            handler(
                self._make_event(
                    ["s3://bucket/batches/b1.json"],
                    total_pages=25,
                    report_family="status",
                ),
                None,
            )

        output = self._get_s3_output(mock_s3)
        assert output["ads"] == []
        assert output["sbs"] == []
        assert len(output["inspections"]) == 1

    # ---- Sorting and stripping tests ----

    def test_results_sorted_by_source_page_number(self) -> None:
        """Test all record types are sorted by source_page_number."""
        # Batch 2 has lower page numbers but comes second
        batch1 = self._make_batch_output(
            "batch_0026_0050",
            pages_processed=list(range(26, 51)),
            ads=[{"ad_number": "AD-LATER", "source_page_number": 30}],
        )
        batch2 = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            ads=[{"ad_number": "AD-EARLIER", "source_page_number": 5}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.side_effect = [
            make_s3_body(batch1),
            make_s3_body(batch2),
        ]
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            handler(
                self._make_event(
                    [
                        "s3://bucket/batches/batch_0026_0050.json",
                        "s3://bucket/batches/batch_0001_0025.json",
                    ],
                    total_pages=50,
                ),
                None,
            )

        output = self._get_s3_output(mock_s3)

        # AD-EARLIER should come first (page 5 < page 30)
        assert output["ads"][0]["ad_number"] == "AD-EARLIER"
        assert output["ads"][1]["ad_number"] == "AD-LATER"

    def test_status_records_sorted_by_source_page_number(self) -> None:
        """Test inspections/components/others are sorted by source_page_number."""
        batch1 = self._make_batch_output(
            "batch_0026_0050",
            pages_processed=list(range(26, 51)),
            inspections=[{"inspection_name": "Later", "source_page_number": 40}],
            components=[{"component_name": "Later", "source_page_number": 35}],
        )
        batch2 = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            inspections=[{"inspection_name": "Earlier", "source_page_number": 5}],
            components=[{"component_name": "Earlier", "source_page_number": 2}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.side_effect = [
            make_s3_body(batch1),
            make_s3_body(batch2),
        ]
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            handler(
                self._make_event(
                    [
                        "s3://bucket/batches/b1.json",
                        "s3://bucket/batches/b2.json",
                    ],
                    total_pages=50,
                    report_family="status",
                ),
                None,
            )

        output = self._get_s3_output(mock_s3)
        assert output["inspections"][0]["inspection_name"] == "Earlier"
        assert output["inspections"][1]["inspection_name"] == "Later"
        assert output["components"][0]["component_name"] == "Earlier"
        assert output["components"][1]["component_name"] == "Later"

    def test_source_page_number_stripped_from_all_record_types(self) -> None:
        """Test source_page_number is removed from all 5 record types in final output."""
        batch = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            ads=[{"ad_number": "AD-001", "source_page_number": 5}],
            sbs=[{"sb_number": "SB-001", "source_page_number": 10}],
            inspections=[{"inspection_name": "Annual", "source_page_number": 3}],
            components=[{"component_name": "Engine", "source_page_number": 15}],
            others=[{"description": "Note", "source_page_number": 20}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch)
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            handler(
                self._make_event(
                    ["s3://bucket/batches/b1.json"],
                    total_pages=25,
                ),
                None,
            )

        output = self._get_s3_output(mock_s3)
        assert "source_page_number" not in output["ads"][0]
        assert "source_page_number" not in output["sbs"][0]
        assert "source_page_number" not in output["inspections"][0]
        assert "source_page_number" not in output["components"][0]
        assert "source_page_number" not in output["others"][0]

    # ---- Coverage validation tests ----

    def test_coverage_validation_fails_on_missing_pages(self) -> None:
        """Test coverage validation raises error when pages are missing."""
        batch = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch)

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match="Coverage validation failed"):
                handler(
                    self._make_event(
                        ["s3://bucket/batches/b1.json"],
                        total_pages=50,  # Missing pages 26-50
                    ),
                    None,
                )

    def test_coverage_uses_metadata_not_records(self) -> None:
        """Test coverage validation uses page_coverage metadata, not record presence."""
        batch = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch)
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            result = handler(
                self._make_event(
                    ["s3://bucket/batches/b1.json"],
                    total_pages=25,
                ),
                None,
            )

        assert result["status"] == "success"
        assert result["coverage_validated"] is True
        assert result["pages_processed"] == 25

    def test_coverage_fails_when_batch_has_incomplete_processing(self) -> None:
        """Test aggregation fails when a batch reports incomplete pages_processed."""
        batch1 = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
        )

        # Batch 2: page 30 failed to process
        batch2_data = json.dumps(
            {
                "batch_id": "batch_0026_0050",
                "ads": [],
                "sbs": [],
                "inspections": [],
                "components": [],
                "others": [],
                "page_coverage": {
                    "pages_requested": list(range(26, 51)),
                    "pages_processed": [p for p in range(26, 51) if p != 30],
                    "total_pages_in_batch": 25,
                },
            }
        ).encode()

        mock_s3 = MagicMock()
        mock_s3.get_object.side_effect = [
            make_s3_body(batch1),
            make_s3_body(batch2_data),
        ]

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match="Coverage validation failed"):
                handler(
                    self._make_event(
                        [
                            "s3://bucket/batches/b1.json",
                            "s3://bucket/batches/b2.json",
                        ],
                        total_pages=50,
                    ),
                    None,
                )

    def test_coverage_detects_specific_missing_page(self) -> None:
        """Test that the error message indicates which page is missing."""
        batch_data = json.dumps(
            {
                "batch_id": "batch_0001_0010",
                "ads": [],
                "sbs": [],
                "inspections": [],
                "components": [],
                "others": [],
                "page_coverage": {
                    "pages_requested": list(range(1, 11)),
                    "pages_processed": [1, 2, 3, 4, 6, 7, 8, 9, 10],  # Page 5 missing
                    "total_pages_in_batch": 10,
                },
            }
        ).encode()

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch_data)

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match="1 pages missing"):
                handler(
                    self._make_event(
                        ["s3://bucket/batches/b1.json"],
                        total_pages=10,
                    ),
                    None,
                )

    # ---- Error handling tests ----

    def test_batch_not_found_raises_error(self) -> None:
        """Test missing batch file raises descriptive error."""
        mock_s3 = MagicMock()
        NoSuchKeyError = type("NoSuchKey", (Exception,), {})
        mock_s3.exceptions.NoSuchKey = NoSuchKeyError
        mock_s3.get_object.side_effect = NoSuchKeyError({}, "NoSuchKey")

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match="Batch output not found"):
                handler(
                    self._make_event(
                        ["s3://bucket/batches/missing.json"],
                        total_pages=25,
                    ),
                    None,
                )

    def test_records_missing_source_page_number_raises_error(self) -> None:
        """Test that records without source_page_number cause aggregation to fail."""
        batch_data = json.dumps(
            {
                "batch_id": "batch_0001_0025",
                "ads": [
                    {"ad_number": "AD-001"},  # Missing source_page_number!
                ],
                "sbs": [],
                "inspections": [],
                "components": [],
                "others": [],
                "page_coverage": {
                    "pages_requested": list(range(1, 26)),
                    "pages_processed": list(range(1, 26)),
                    "total_pages_in_batch": 25,
                },
            }
        ).encode()

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch_data)

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match="source_page_number"):
                handler(
                    self._make_event(
                        ["s3://bucket/batches/b1.json"],
                        total_pages=25,
                    ),
                    None,
                )

    def test_status_records_missing_source_page_raises_error(self) -> None:
        """Test status record types without source_page_number also fail."""
        batch_data = json.dumps(
            {
                "batch_id": "batch_0001_0025",
                "ads": [],
                "sbs": [],
                "inspections": [
                    {"inspection_name": "Annual"},  # Missing source_page_number!
                ],
                "components": [],
                "others": [],
                "page_coverage": {
                    "pages_requested": list(range(1, 26)),
                    "pages_processed": list(range(1, 26)),
                    "total_pages_in_batch": 25,
                },
            }
        ).encode()

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch_data)

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match="inspections missing: 1"):
                handler(
                    self._make_event(
                        ["s3://bucket/batches/b1.json"],
                        total_pages=25,
                        report_family="status",
                    ),
                    None,
                )

    def test_mixed_records_with_and_without_source_page_raises(self) -> None:
        """Test that even partial missing source_page_number raises error."""
        batch_data = json.dumps(
            {
                "batch_id": "batch_0001_0025",
                "ads": [
                    {"ad_number": "AD-001", "source_page_number": 1},
                    {"ad_number": "AD-002"},  # Missing it!
                ],
                "sbs": [
                    {"sb_number": "SB-001"},  # Missing it!
                ],
                "inspections": [],
                "components": [],
                "others": [],
                "page_coverage": {
                    "pages_requested": list(range(1, 26)),
                    "pages_processed": list(range(1, 26)),
                    "total_pages_in_batch": 25,
                },
            }
        ).encode()

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch_data)

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):  # noqa: SIM117
            with pytest.raises(ValueError, match=r"ads missing: 1.*sbs missing: 1"):
                handler(
                    self._make_event(
                        ["s3://bucket/batches/b1.json"],
                        total_pages=25,
                    ),
                    None,
                )

    # ---- Metadata tests ----

    def test_output_includes_full_metadata(self) -> None:
        """Test final output includes complete aggregation metadata."""
        batch = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
            ads=[{"ad_number": "AD-001", "source_page_number": 1}],
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch)
        mock_s3.put_object.return_value = {}

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            handler(
                self._make_event(
                    ["s3://bucket/batches/b1.json"],
                    total_pages=25,
                ),
                None,
            )

        output = self._get_s3_output(mock_s3)
        metadata = output["metadata"]
        assert metadata["total_pages"] == 25
        assert metadata["pages_processed"] == 25
        assert metadata["total_ads"] == 1
        assert metadata["total_sbs"] == 0
        assert metadata["total_inspections"] == 0
        assert metadata["total_components"] == 0
        assert metadata["total_others"] == 0
        assert metadata["batches_aggregated"] == 1
        assert metadata["batch_ids"] == ["batch_0001_0025"]
        assert metadata["coverage_validated"] is True

    def test_report_family_defaults_to_adsi(self) -> None:
        """Test report_family defaults to adsi when not in event."""
        batch = self._make_batch_output(
            "batch_0001_0025",
            pages_processed=list(range(1, 26)),
        )

        mock_s3 = MagicMock()
        mock_s3.get_object.return_value = make_s3_body(batch)
        mock_s3.put_object.return_value = {}

        # Event without report_family
        event = {
            "batch_output_uris": ["s3://bucket/batches/b1.json"],
            "output_s3_uri": "s3://bucket/output/final.json",
            "total_pages": 25,
        }

        with patch("src.lambdas.aggregate_results.handler.boto3.client", return_value=mock_s3):
            handler(event, None)

        output = self._get_s3_output(mock_s3)
        assert output["report_family"] == "adsi"
