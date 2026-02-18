"""Tests for shared Lambda utilities."""

from __future__ import annotations

import pytest
from src.lambdas.shared.utils import parse_s3_uri


class TestParseS3Uri:
    """Tests for parse_s3_uri helper."""

    def test_parse_valid_uri(self) -> None:
        bucket, key = parse_s3_uri("s3://my-bucket/path/to/file.json")
        assert bucket == "my-bucket"
        assert key == "path/to/file.json"

    def test_parse_uri_with_nested_path(self) -> None:
        bucket, key = parse_s3_uri("s3://bucket/a/b/c/d/file.pdf")
        assert bucket == "bucket"
        assert key == "a/b/c/d/file.pdf"

    def test_parse_uri_no_key(self) -> None:
        bucket, key = parse_s3_uri("s3://my-bucket/")
        assert bucket == "my-bucket"
        assert key == ""

    def test_parse_invalid_uri_raises(self) -> None:
        with pytest.raises(ValueError, match="Invalid S3 URI"):
            parse_s3_uri("https://my-bucket/file.json")

    def test_parse_uri_no_prefix_raises(self) -> None:
        with pytest.raises(ValueError, match="Invalid S3 URI"):
            parse_s3_uri("bucket/file.json")
