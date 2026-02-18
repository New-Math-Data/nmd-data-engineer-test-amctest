"""Extraction profile configuration loader.

Provides a unified configuration approach for extraction settings,
loaded from YAML profiles selected via environment variable.

Usage:
    from src.common.extraction_config import load_extraction_profile

    profile = load_extraction_profile()
    print(f"Using model: {profile.model_id}")
    print(f"Batch size: {profile.batch_size}")

    # Convert to ExtractionConfig for BedrockService
    config = profile.to_extraction_config()
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING
from typing import Literal

import yaml
from pydantic import BaseModel
from pydantic import Field

if TYPE_CHECKING:
    from src.bedrock.models import ExtractionConfig

# Extraction approach type - enforces valid values at the type level
ExtractionApproach = Literal["llm", "hybrid"]


class ExtractionProfile(BaseModel):
    """Configuration profile for extraction tasks.

    This is the source of truth for document processing configuration.
    Model and extraction behavior settings are defined here.

    Note: Textract features are configured via Settings (TEXTRACT_FEATURES env var),
    not in profiles, to keep Textract configuration in one place.

    Attributes:
        name: Human-readable profile name
        model_id: Bedrock model ID
        max_tokens: Max tokens for single-page extraction
        max_tokens_multi_page: Max tokens for multi-page batch extraction
        temperature: Sampling temperature (0.0 for deterministic)
        approach: Extraction approach ("llm" or "hybrid")
        batch_size: Pages per LLM call
        few_shot: Whether to use few-shot examples
        prompt_caching: Whether to enable prompt caching
        examples: List of example names for few-shot learning
    """

    name: str = Field(description="Human-readable profile name")

    # Model settings
    model_id: str = Field(description="Bedrock model ID")
    max_tokens: int = Field(default=16000, ge=1, description="Max tokens for single-page")
    max_tokens_multi_page: int = Field(default=32000, ge=1, description="Max tokens for multi-page")
    temperature: float = Field(default=0.0, ge=0.0, le=1.0, description="Sampling temperature")

    # Extraction behavior
    approach: ExtractionApproach = Field(description="Extraction approach: 'llm' or 'hybrid'")
    batch_size: int = Field(default=5, ge=1, le=10, description="Pages per LLM call")
    few_shot: bool = Field(default=False, description="Use few-shot examples")
    prompt_caching: bool = Field(default=True, description="Enable prompt caching")
    examples: list[str] = Field(default_factory=list, description="Few-shot example names")

    # NOTE: textract_features is configured via Settings (TEXTRACT_FEATURES env var),
    # not in profiles. This keeps Textract configuration in one place.

    @property
    def is_hybrid(self) -> bool:
        """Check if this profile uses hybrid extraction."""
        return self.approach == "hybrid"

    @property
    def model(self) -> str:
        """Alias for model_id for backward compatibility."""
        return self.model_id

    def to_extraction_config(self) -> ExtractionConfig:
        """Convert profile to ExtractionConfig for BedrockService.

        Returns:
            ExtractionConfig with model and extraction settings from this profile.
        """
        from src.bedrock.models import ExtractionConfig
        from src.bedrock.models import ModelConfig

        return ExtractionConfig(
            model=ModelConfig(
                model_id=self.model_id,
                max_tokens=self.max_tokens,
                max_tokens_multi_page=self.max_tokens_multi_page,
                temperature=self.temperature,
            ),
            few_shot=self.few_shot,
            prompt_caching=self.prompt_caching,
            example_names=self.examples if self.few_shot else None,
        )


def get_profiles_path() -> Path:
    """Get the path to the extraction profiles YAML file.

    Checks in order:
    1. EXTRACTION_PROFILES_PATH environment variable
    2. config/extraction_profiles.yaml relative to project root
    3. /app/config/extraction_profiles.yaml (Docker container path)

    Returns:
        Path to the profiles YAML file

    Raises:
        FileNotFoundError: If no profiles file is found
    """
    # Option 1: Environment variable override
    if env_path := os.environ.get("EXTRACTION_PROFILES_PATH"):
        path = Path(env_path)
        if path.exists():
            return path

    # Option 2: Relative to project root (for local development)
    project_root = Path(__file__).parent.parent.parent
    local_path = project_root / "config" / "extraction_profiles.yaml"
    if local_path.exists():
        return local_path

    # Option 3: Docker container path
    container_path = Path("/app/config/extraction_profiles.yaml")
    if container_path.exists():
        return container_path

    raise FileNotFoundError(
        "Could not find extraction_profiles.yaml. "
        "Set EXTRACTION_PROFILES_PATH or ensure config/extraction_profiles.yaml exists."
    )


def load_extraction_profile(profile_name: str | None = None) -> ExtractionProfile:
    """Load an extraction profile from the YAML configuration.

    Args:
        profile_name: Profile name to load. If None, reads from
                      EXTRACTION_PROFILE environment variable (default: "default")

    Returns:
        ExtractionProfile instance with the loaded configuration

    Raises:
        FileNotFoundError: If profiles file not found
        KeyError: If specified profile doesn't exist
        ValueError: If profile data is invalid
    """
    profile_name = profile_name or os.environ.get("EXTRACTION_PROFILE", "default")

    profiles_path = get_profiles_path()

    with profiles_path.open() as f:
        config = yaml.safe_load(f)

    profiles = config.get("profiles", {})

    if profile_name not in profiles:
        available = list(profiles.keys())
        raise KeyError(f"Profile '{profile_name}' not found. Available profiles: {available}")

    profile_data = profiles[profile_name]
    return ExtractionProfile(**profile_data)


def list_profiles() -> list[str]:
    """List all available profile names.

    Returns:
        List of profile names
    """
    profiles_path = get_profiles_path()

    with profiles_path.open() as f:
        config = yaml.safe_load(f)

    return list(config.get("profiles", {}).keys())
