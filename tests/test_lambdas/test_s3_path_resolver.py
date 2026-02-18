"""Tests for s3_path_resolver lambda handler."""

import pytest
from src.lambdas.s3_path_resolver.handler import JobPaths
from src.lambdas.s3_path_resolver.handler import _is_valid_ulid  # noqa
from src.lambdas.s3_path_resolver.handler import handler
from src.lambdas.s3_path_resolver.handler import parse_input_key

# TODO: uncomment this when ULID validation is activated
# class TestIsValidUlid:
#     """Tests for ULID validation function."""

#     def test_valid_ulid_uppercase(self) -> None:
#         assert _is_valid_ulid("01ARZ3NDEKTSV4RRFFQ69G5FAV") is True

#     def test_valid_ulid_lowercase(self) -> None:
#         assert _is_valid_ulid("01arz3ndektsv4rrffq69g5fav") is True

#     def test_valid_ulid_mixed_case(self) -> None:
#         assert _is_valid_ulid("01ARz3nDEKTsv4RRFFQ69g5FaV") is True

#     def test_valid_ulid_all_zeros(self) -> None:
#         assert _is_valid_ulid("00000000000000000000000000") is True

#     def test_valid_ulid_max_value(self) -> None:
#         # Max valid ULID: 7ZZZZZZZZZZZZZZZZZZZZZZZZZ
#         assert _is_valid_ulid("7ZZZZZZZZZZZZZZZZZZZZZZZZZ") is True

#     def test_invalid_ulid_too_short(self) -> None:
#         assert _is_valid_ulid("01ARZ3NDEKTSV4RRFFQ69G5FA") is False

#     def test_invalid_ulid_too_long(self) -> None:
#         assert _is_valid_ulid("01ARZ3NDEKTSV4RRFFQ69G5FAVX") is False

#     def test_invalid_ulid_contains_i(self) -> None:
#         # 'I' is not in Crockford's Base32
#         assert _is_valid_ulid("01ARZ3NDEKTSV4RRFFQI9G5FAV") is False

#     def test_invalid_ulid_contains_l(self) -> None:
#         # 'L' is not in Crockford's Base32
#         assert _is_valid_ulid("01ARZ3NDEKTSV4RRFFQL9G5FAV") is False

#     def test_invalid_ulid_contains_o(self) -> None:
#         # 'O' is not in Crockford's Base32
#         assert _is_valid_ulid("01ARZ3NDEKTSV4RRFFQO9G5FAV") is False

#     def test_invalid_ulid_contains_u(self) -> None:
#         # 'U' is not in Crockford's Base32
#         assert _is_valid_ulid("01ARZ3NDEKTSV4RRFFQU9G5FAV") is False

#     def test_invalid_ulid_first_char_8(self) -> None:
#         # First char must be 0-7 (timestamp overflow protection)
#         assert _is_valid_ulid("81ARZ3NDEKTSV4RRFFQ69G5FAV") is False

#     def test_invalid_ulid_first_char_9(self) -> None:
#         assert _is_valid_ulid("91ARZ3NDEKTSV4RRFFQ69G5FAV") is False

#     def test_invalid_ulid_first_char_a(self) -> None:
#         assert _is_valid_ulid("A1ARZ3NDEKTSV4RRFFQ69G5FAV") is False

#     def test_invalid_ulid_empty_string(self) -> None:
#         assert _is_valid_ulid("") is False

#     def test_invalid_ulid_special_chars(self) -> None:
#         assert _is_valid_ulid("01ARZ3NDEK-SV4RRFFQ69G5FAV") is False


class TestJobPaths:
    """Tests for JobPaths dataclass."""

    def test_valid_job_paths(self) -> None:
        paths = JobPaths(
            bucket="test-bucket",
            client_id="client-123",
            job_id="01ARZ3NDEKTSV4RRFFQ69G5FAV",
        )
        assert paths.input_prefix == "s3://test-bucket/client-123/01ARZ3NDEKTSV4RRFFQ69G5FAV/input"
        assert (
            paths.cached_results_prefix
            == "s3://test-bucket/client-123/01ARZ3NDEKTSV4RRFFQ69G5FAV/cached-results"
        )
        assert (
            paths.output_prefix == "s3://test-bucket/client-123/01ARZ3NDEKTSV4RRFFQ69G5FAV/output"
        )

    def test_empty_bucket_raises(self) -> None:
        with pytest.raises(ValueError, match="bucket must be non-empty"):
            JobPaths(bucket="", client_id="client", job_id="01ARZ3NDEKTSV4RRFFQ69G5FAV")

    def test_empty_client_id_raises(self) -> None:
        with pytest.raises(ValueError, match="client_id must be non-empty"):
            JobPaths(bucket="bucket", client_id="", job_id="01ARZ3NDEKTSV4RRFFQ69G5FAV")

    def test_empty_job_id_raises(self) -> None:
        with pytest.raises(ValueError, match="job_id must be non-empty"):
            JobPaths(bucket="bucket", client_id="client", job_id="")

    # TODO: uncomment this when ULID validation is activated
    # def test_invalid_ulid_job_id_raises(self) -> None:
    #     with pytest.raises(ValueError, match="job_id must be a valid ULID"):
    #         JobPaths(bucket="bucket", client_id="client", job_id="not-a-ulid")

    # def test_invalid_ulid_with_excluded_chars_raises(self) -> None:
    #     with pytest.raises(ValueError, match="job_id must be a valid ULID"):
    #         JobPaths(bucket="bucket", client_id="client", job_id="01ARZ3NDEKTSV4RRFFQI9G5FAV")


class TestParseInputKey:
    """Tests for parse_input_key function."""

    def test_valid_input_key(self) -> None:
        paths, relative = parse_input_key(
            "test-bucket",
            "client-123/01ARZ3NDEKTSV4RRFFQ69G5FAV/input/reports/document.pdf",
        )
        assert paths.bucket == "test-bucket"
        assert paths.client_id == "client-123"
        assert paths.job_id == "01ARZ3NDEKTSV4RRFFQ69G5FAV"
        assert relative == "reports/document.pdf"

    def test_input_key_without_input_raises(self) -> None:
        with pytest.raises(ValueError, match="must contain 'input'"):
            parse_input_key("bucket", "client/job/output/file.pdf")

    def test_input_key_too_short_raises(self) -> None:
        with pytest.raises(ValueError, match="must include client_id/job_id"):
            parse_input_key("bucket", "input/file.pdf")

    # TODO: uncomment this when ULID validation is activated
    # def test_invalid_ulid_in_path_raises(self) -> None:
    #     with pytest.raises(ValueError, match="job_id must be a valid ULID"):
    #         parse_input_key("bucket", "client-123/invalid-job-id/input/file.pdf")


class TestHandler:
    """Tests for handler function."""

    def test_handler_valid_event(self) -> None:
        event = {
            "bucket": "test-bucket",
            "key": "client-123/01ARZ3NDEKTSV4RRFFQ69G5FAV/input/document.pdf",
        }
        result = handler(event, None)
        assert result["bucket"] == "test-bucket"
        assert result["bluetail_job_id"] == "01ARZ3NDEKTSV4RRFFQ69G5FAV"
        assert result["client_id"] == "client-123"
        assert result["relative_path"] == "document.pdf"
        assert "01ARZ3NDEKTSV4RRFFQ69G5FAV/output" in result["output_s3_prefix"]
        assert "01ARZ3NDEKTSV4RRFFQ69G5FAV/cached-results" in result["cached_results_prefix"]

    def test_handler_missing_bucket_raises(self) -> None:
        event = {"key": "client/01ARZ3NDEKTSV4RRFFQ69G5FAV/input/file.pdf"}
        with pytest.raises(ValueError, match="Missing bucket"):
            handler(event, None)

    # TODO: uncomment this when ULID validation is activated
    # def test_handler_invalid_ulid_raises(self) -> None:
    #     event = {
    #         "bucket": "test-bucket",
    #         "key": "client-123/bad-job-id/input/document.pdf",
    #     }
    #     with pytest.raises(ValueError, match="job_id must be a valid ULID"):
    #         handler(event, None)
