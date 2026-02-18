"""Tests for classifier prompts."""

from src.classifier.prompts import CLASSIFIER_VERSION
from src.classifier.prompts import FEW_SHOT_USER_PROMPT
from src.classifier.prompts import SYSTEM_PROMPT
from src.classifier.prompts import USER_PROMPT


class TestSystemPrompt:
    """Verify system prompt contains required classification instructions."""

    def test_contains_adsi_indicators(self) -> None:
        assert "ADSI" in SYSTEM_PROMPT
        assert "Airworthiness Directive" in SYSTEM_PROMPT
        assert "Service Bulletin" in SYSTEM_PROMPT

    def test_contains_adsi_specific_signals(self) -> None:
        """Verify ADSI-specific column names and values from field specs."""
        assert "Compliance Status" in SYSTEM_PROMPT
        assert "Method of Compliance" in SYSTEM_PROMPT
        assert "FAA" in SYSTEM_PROMPT
        assert "EASA" in SYSTEM_PROMPT

    def test_contains_status_indicators(self) -> None:
        assert "Status Report" in SYSTEM_PROMPT
        assert "Inspection" in SYSTEM_PROMPT
        assert "Component" in SYSTEM_PROMPT

    def test_contains_status_specific_signals(self) -> None:
        """Verify Status-specific column names from field specs."""
        assert "Part Number" in SYSTEM_PROMPT
        assert "Serial Number" in SYSTEM_PROMPT
        assert "Task Code" in SYSTEM_PROMPT
        assert "ATA Chapter" in SYSTEM_PROMPT

    def test_contains_vendor_names(self) -> None:
        assert "Camp" in SYSTEM_PROMPT
        assert "Veryon" in SYSTEM_PROMPT
        assert "Traxxall" in SYSTEM_PROMPT

    def test_contains_output_format(self) -> None:
        assert '"report_family"' in SYSTEM_PROMPT
        assert '"confidence"' in SYSTEM_PROMPT
        assert '"reasoning"' in SYSTEM_PROMPT

    def test_contains_unknown_option(self) -> None:
        assert "unknown" in SYSTEM_PROMPT

    def test_no_hallucination_instruction(self) -> None:
        assert "hallucinate" in SYSTEM_PROMPT.lower()


class TestUserPrompt:
    """Verify user prompt is concise and directive."""

    def test_asks_for_classification(self) -> None:
        assert "classify" in USER_PROMPT.lower()

    def test_mentions_both_families(self) -> None:
        assert "ADSI" in USER_PROMPT
        assert "Status" in USER_PROMPT

    def test_requests_json_output(self) -> None:
        assert "JSON" in USER_PROMPT


class TestFewShotPrompt:
    """Verify few-shot user prompt is short and directive."""

    def test_is_concise(self) -> None:
        assert len(FEW_SHOT_USER_PROMPT) < 50

    def test_asks_for_classification(self) -> None:
        assert "classify" in FEW_SHOT_USER_PROMPT.lower()


class TestVersion:
    """Verify prompt version is set."""

    def test_version_is_string(self) -> None:
        assert isinstance(CLASSIFIER_VERSION, str)
        assert len(CLASSIFIER_VERSION) > 0
