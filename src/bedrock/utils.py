"""Bedrock utility functions."""


def get_model_family(model_id: str) -> str:
    """Determine the model family from a Bedrock model ID.

    Args:
        model_id: Full Bedrock model ID (e.g., "anthropic.claude-sonnet-4-20250514-v1:0")

    Returns:
        Model family identifier: "claude" or "nova"

    Raises:
        ValueError: If model family cannot be determined
    """
    claude_prefixes = (
        "anthropic.claude",
        "us.anthropic.claude",
        "eu.anthropic.claude",
        "apac.anthropic.claude",
        "global.anthropic.claude",
    )
    if any(model_id.startswith(prefix) for prefix in claude_prefixes):
        return "claude"

    nova_prefixes = ("amazon.nova", "us.amazon.nova")
    if any(model_id.startswith(prefix) for prefix in nova_prefixes):
        return "nova"

    raise ValueError(
        f"Unknown model family for model_id: {model_id}. "
        "Expected Claude or Nova model ID with optional region prefix (us, eu, apac, global)"
    )
