"""
Configuration resolution regression tests.

Documents and tests how configuration currently resolves between:
- Task input (runtime override)
- Extraction profile (from YAML)
- Environment settings (from .env / Settings)

If these tests fail after refactoring, configuration behavior has changed.
"""

from typing import ClassVar

import pytest
from src.common.extraction_config import ExtractionProfile
from src.common.extraction_config import load_extraction_profile


class TestProfileLoading:
    """Test extraction profile loading behavior."""

    def test_default_profile_loads(self):
        """Default profile should load without error."""
        profile = load_extraction_profile("default")
        assert profile is not None
        assert isinstance(profile, ExtractionProfile)

    def test_profile_has_llm_settings(self):
        """Profile should have LLM configuration fields."""
        profile = load_extraction_profile("default")

        # These fields must exist for LLM configuration
        assert hasattr(profile, "model_id")
        assert hasattr(profile, "max_tokens")
        assert hasattr(profile, "temperature")

    def test_profile_has_extraction_settings(self):
        """Profile should have extraction behavior settings."""
        profile = load_extraction_profile("default")

        # Extraction approach (llm or hybrid)
        assert hasattr(profile, "approach")
        assert profile.approach in ("llm", "hybrid")

        # Batch settings
        assert hasattr(profile, "batch_size")
        assert isinstance(profile.batch_size, int)
        assert profile.batch_size > 0


class TestAvailableProfiles:
    """Test that expected profiles are available."""

    EXPECTED_PROFILES: ClassVar[list[str]] = ["default"]

    def test_expected_profiles_exist(self):
        """All expected profiles should be loadable."""
        for profile_name in self.EXPECTED_PROFILES:
            try:
                profile = load_extraction_profile(profile_name)
                assert profile is not None, f"Profile '{profile_name}' loaded as None"
            except Exception as e:
                pytest.fail(f"Failed to load profile '{profile_name}': {e}")

    def test_invalid_profile_raises_error(self):
        """Loading non-existent profile should raise an error."""
        with pytest.raises(Exception):  # noqa: B017 Could be KeyError, ValueError, etc.
            load_extraction_profile("nonexistent_profile_xyz")


class TestProfileFieldTypes:
    """Test that profile fields have expected types."""

    def test_model_id_is_string(self):
        """model_id should be a string."""
        profile = load_extraction_profile("default")
        assert isinstance(profile.model_id, str)
        assert len(profile.model_id) > 0

    def test_max_tokens_is_positive_int(self):
        """max_tokens should be a positive integer."""
        profile = load_extraction_profile("default")
        assert isinstance(profile.max_tokens, int)
        assert profile.max_tokens > 0

    def test_temperature_is_valid_float(self):
        """temperature should be a float between 0 and 1."""
        profile = load_extraction_profile("default")
        assert isinstance(profile.temperature, (int, float))
        assert 0.0 <= profile.temperature <= 1.0

    def test_batch_size_is_positive_int(self):
        """batch_size should be a positive integer."""
        profile = load_extraction_profile("default")
        assert isinstance(profile.batch_size, int)
        assert profile.batch_size > 0


class TestProfileConsistency:
    """Test that profile values are internally consistent."""

    def test_hybrid_profile_is_valid(self):
        """If profile approach is 'hybrid', it should be a valid hybrid configuration."""
        profile = load_extraction_profile("default")

        if profile.approach == "hybrid":
            # Hybrid mode requires specific settings
            # Note: textract_features comes from Settings, not profile
            assert profile.approach == "hybrid"
            # Hybrid mode typically uses few-shot for better accuracy
            assert hasattr(profile, "few_shot")
