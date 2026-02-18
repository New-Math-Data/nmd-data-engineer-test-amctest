"""
End-to-end extraction regression tests.

These tests run the full extraction pipeline against known documents
and compare results to golden fixtures. They are slower and more expensive
(require LLM calls) than schema tests.

TODO: Implement when we have:
1. A stable test PDF document
2. Golden output captured from a successful extraction
3. Decision on how to handle LLM costs in CI (mock vs real calls)

See CLAUDE_PLAN.md Stage 1.1 for implementation details.
"""

import pytest

# Mark all tests in this module as integration tests
pytestmark = [
    pytest.mark.integration,
    pytest.mark.slow,
]


class TestExtractionE2E:
    """End-to-end extraction tests against golden fixtures."""

    @pytest.mark.skip(reason="E2E tests not yet implemented - see module docstring")
    def test_extraction_produces_expected_ad_count(self):
        """Full extraction should produce expected number of ADs."""
        # TODO: Implement
        # 1. Load test PDF from fixtures
        # 2. Run extraction pipeline
        # 3. Compare AD count to golden fixture
        pass

    @pytest.mark.skip(reason="E2E tests not yet implemented - see module docstring")
    def test_extraction_produces_expected_sb_count(self):
        """Full extraction should produce expected number of SBs."""
        # TODO: Implement
        pass

    @pytest.mark.skip(reason="E2E tests not yet implemented - see module docstring")
    def test_extraction_field_values_match_golden(self):
        """Extracted field values should match golden fixture."""
        # TODO: Implement
        # Note: May need fuzzy matching for non-deterministic fields
        pass

    @pytest.mark.skip(reason="E2E tests not yet implemented - see module docstring")
    def test_extraction_handles_hybrid_mode(self):
        """Hybrid extraction should use Textract context."""
        # TODO: Implement
        pass


class TestExtractionRoundTrip:
    """Test that extraction results can be serialized and deserialized."""

    @pytest.mark.skip(reason="E2E tests not yet implemented - see module docstring")
    def test_results_serialize_to_json(self):
        """Extraction results should serialize to valid JSON."""
        # TODO: Implement
        pass

    @pytest.mark.skip(reason="E2E tests not yet implemented - see module docstring")
    def test_results_deserialize_from_json(self):
        """Serialized results should deserialize back to models."""
        # TODO: Implement
        pass
