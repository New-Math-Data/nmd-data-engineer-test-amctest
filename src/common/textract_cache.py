"""DynamoDB helpers for Textract cache lookups."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel
from pydantic import Field

__all__ = [
    "TextractCacheEntry",
    "normalize_features",
    "get_cache_entry",
    "put_cache_entry",
]


class TextractCacheEntry(BaseModel):
    """Cache entry stored in DynamoDB."""

    pdf_hash: str = Field(description="SHA-256 of PDF bytes")
    cache_version: int = Field(description="Cache version for invalidation")
    textract_features: list[str] = Field(description="Textract features used")
    s3_prefix: str = Field(description="S3 prefix of cached textract_results")
    created_at: str = Field(description="ISO timestamp when cached")
    source_pdf_s3_uri: str | None = Field(default=None, description="Original PDF S3 URI")


def normalize_features(features: list[str]) -> list[str]:
    """Normalize feature list for consistent comparison/storage."""
    normalized = {feature.strip().upper() for feature in features if feature.strip()}
    return sorted(normalized)


def get_cache_entry(
    dynamodb_client: Any, table_name: str, pdf_hash: str
) -> TextractCacheEntry | None:
    """Fetch a cache entry by pdf_hash."""
    response = dynamodb_client.get_item(
        TableName=table_name,
        Key={"pdf_hash": {"S": pdf_hash}},
        ConsistentRead=True,
    )
    item = response.get("Item")
    if not item:
        return None
    features_attr = item.get("textract_features", {})
    features = list(features_attr.get("SS", [])) if isinstance(features_attr, dict) else []
    return TextractCacheEntry(
        pdf_hash=item["pdf_hash"]["S"],
        cache_version=int(item["cache_version"]["N"]),
        textract_features=features,
        s3_prefix=item["s3_prefix"]["S"],
        created_at=item["created_at"]["S"],
        source_pdf_s3_uri=item.get("source_pdf_s3_uri", {}).get("S"),
    )


def put_cache_entry(dynamodb_client: Any, table_name: str, entry: TextractCacheEntry) -> None:
    """Write a cache entry to DynamoDB."""
    item: dict[str, dict[str, Any]] = {
        "pdf_hash": {"S": entry.pdf_hash},
        "cache_version": {"N": str(entry.cache_version)},
        "s3_prefix": {"S": entry.s3_prefix},
        "created_at": {"S": entry.created_at},
    }
    if entry.textract_features:
        item["textract_features"] = {"SS": entry.textract_features}
    if entry.source_pdf_s3_uri:
        item["source_pdf_s3_uri"] = {"S": entry.source_pdf_s3_uri}
    dynamodb_client.put_item(TableName=table_name, Item=item)
