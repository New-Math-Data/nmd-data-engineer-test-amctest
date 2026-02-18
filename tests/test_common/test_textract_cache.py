"""Tests for textract cache helpers."""

from __future__ import annotations

from typing import Any

import boto3
from moto import mock_aws
from src.common.textract_cache import TextractCacheEntry
from src.common.textract_cache import get_cache_entry
from src.common.textract_cache import normalize_features
from src.common.textract_cache import put_cache_entry


def _create_table(dynamodb_client: Any, table_name: str) -> None:
    dynamodb_client.create_table(
        TableName=table_name,
        KeySchema=[{"AttributeName": "pdf_hash", "KeyType": "HASH"}],
        AttributeDefinitions=[{"AttributeName": "pdf_hash", "AttributeType": "S"}],
        BillingMode="PAY_PER_REQUEST",
    )


def test_normalize_features_sorts_and_uppercases() -> None:
    features = [" tables", "FORMS", "layout", "tables"]
    assert normalize_features(features) == ["FORMS", "LAYOUT", "TABLES"]


def test_put_and_get_cache_entry_roundtrip() -> None:
    table_name = "textract-cache-index"
    with mock_aws():
        dynamodb = boto3.client("dynamodb", region_name="us-east-1")
        _create_table(dynamodb, table_name)

        entry = TextractCacheEntry(
            pdf_hash="hash123",
            cache_version=2,
            textract_features=["TABLES", "FORMS"],
            s3_prefix="s3://bucket/client/job/cached-results/textract_results",
            created_at="2026-02-05T12:00:00+00:00",
            source_pdf_s3_uri="s3://bucket/client/job/input/report.pdf",
        )

        put_cache_entry(dynamodb, table_name, entry)
        fetched = get_cache_entry(dynamodb, table_name, "hash123")

        assert fetched is not None
        assert fetched.pdf_hash == entry.pdf_hash
        assert fetched.cache_version == entry.cache_version
        assert sorted(fetched.textract_features) == sorted(entry.textract_features)
        assert fetched.s3_prefix == entry.s3_prefix
        assert fetched.created_at == entry.created_at
        assert fetched.source_pdf_s3_uri == entry.source_pdf_s3_uri
