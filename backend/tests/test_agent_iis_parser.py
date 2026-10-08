from datetime import datetime, timezone

import pytest

from app.agent import IisReadLimits, IisW3cParser
from app.agent.models import IssueCode

RESOURCE = "resource-00000001"
HEADER = "#Fields: date time time-taken sc-status sc-substatus sc-win32-status"


def parse(text, **limits):
    return IisW3cParser(IisReadLimits(**limits)).parse(text.encode("utf-8"), RESOURCE)


def test_fields_order_rotation_bom_utc_units_and_private_projection():
    data = "\ufeff#Software: private-machine\n#Fields: c-ip cs-username date time cs-uri-stem cs-uri-query sc-status time-taken sc-win32-status sc-substatus\n10.0.0.1 secret-user 2026-10-08 12:00:00 /private-url token=secret 503 1500 64 2\n#Fields: time sc-substatus date sc-win32-status time-taken sc-status\n12:01:00 0 2026-10-08 0 12 200\n"
    result = parse(data)
    assert result.completeness == "complete"
    assert result.records[0].timestamp == datetime(2026, 10, 8, 12, 1, tzinfo=timezone.utc)
    assert result.records[0].duration_ms == 12
    assert result.records[1].duration_ms == 1500
    assert result.records[1].substatus == 2
    assert result.records[1].symptoms == ("http_server_error", "win32_error")
    response = result.model_dump_json()
    for private in (
        "private-machine",
        "10.0.0.1",
        "secret-user",
        "private-url",
        "token=secret",
        "#Fields",
        "cs-uri",
    ):
        assert private not in response


@pytest.mark.parametrize("value", ["-", "-1", "+1", "NaN", "Infinity", "1.2", "١", "9" * 100, "4294967296"])
def test_invalid_numeric_value_is_null_and_incomplete(value):
    result = parse(f"{HEADER}\n2026-10-08 12:00:00 {value} 200 0 0\n")
    assert result.records[0].duration_ms is None
    assert result.records[0].status == 200
    assert result.completeness == "partial"
    assert IssueCode.MISSING_VALUE in {issue.code for issue in result.issues}


@pytest.mark.parametrize(
    ("status", "substatus", "win32"),
    [("0", "0", "0"), ("600", "0", "0"), ("200", "1000", "0"), ("200", "0", "-1")],
)
def test_status_ranges_are_validated(status, substatus, win32):
    result = parse(f"{HEADER}\n2026-10-08 12:00:00 0 {status} {substatus} {win32}\n")
    assert result.completeness == "partial"
    assert any(
        value is None
        for value in (result.records[0].status, result.records[0].substatus, result.records[0].win32_status)
    )
    assert result.records[0].duration_ms == 0


def test_changed_missing_and_duplicate_headers_do_not_reuse_previous_order():
    result = parse(
        f"{HEADER}\n2026-10-08 12:00:00 1 200 0 0\n#Fields: date time sc-status\n2026-10-08 12:01:00 404\n#Fields: date date time sc-status\n2026-10-08 2026-10-08 12:02:00 500\n"
    )
    assert len(result.records) == 2
    assert result.records[0].status == 404
    assert result.records[0].duration_ms is None
    assert result.records[0].substatus is None
    assert result.completeness == "partial"
    assert IssueCode.MISSING_FIELDS in {issue.code for issue in result.issues}


@pytest.mark.parametrize(
    "line",
    [
        "2026-02-30 12:00:00 1 200 0 0",
        "2026-10-08 25:00:00 1 200 0 0",
        "2026-10-08 12:00:00 1 200",
        "private raw payload",
        "2026-10-08 12:00:00Z 1 200 0 0",
    ],
)
def test_malformed_rows_are_omitted_without_echo(line):
    result = parse(f"{HEADER}\n{line}\n")
    assert result.records == ()
    assert result.completeness == "partial"
    assert line not in result.model_dump_json()


def test_latest_record_bound_uses_timestamps_within_only_scanned_rows():
    result = parse(
        f"{HEADER}\n2026-10-08 12:03:00 3 200 0 0\n2026-10-08 12:01:00 1 200 0 0\n2026-10-08 12:02:00 2 200 0 0\n2026-10-08 12:04:00 4 200 0 0\n",
        max_records=2,
        max_rows=3,
    )
    assert [record.duration_ms for record in result.records] == [3, 2]
    assert result.rows_seen == 3
    assert {issue.code for issue in result.issues} == {IssueCode.RECORD_LIMIT, IssueCode.INPUT_LIMIT}


def test_bytes_comments_lines_and_long_header_bounds_are_disclosed():
    text = f"{HEADER}\n2026-10-08 12:00:00 1 200 0 0\n2026-10-08 12:01:00 2 200 0 0\n"
    first_end = text.index("2026-10-08 12:01") + 10
    result = parse(text, max_bytes=first_end)
    assert result.bytes_read == first_end
    assert len(result.records) == 1
    assert result.completeness == "partial"
    comments = parse("# private\n# private\n" + text, max_lines=2)
    assert comments.records == ()
    assert IssueCode.INPUT_LIMIT in {issue.code for issue in comments.issues}
    header = parse(text, max_line_bytes=10)
    assert header.records == ()
    assert header.completeness == "partial"


def test_invalid_encoding_and_file_change_are_safe_partial_evidence():
    result = IisW3cParser().parse(
        (HEADER + " cs-username\n2026-10-08 12:00:00 1 403 0 0 ").encode() + b"\xff-private\n",
        RESOURCE,
        file_changed=True,
    )
    assert result.records[0].status == 403
    assert result.records[0].symptoms == ("http_access_denied",)
    assert {issue.code for issue in result.issues} == {IssueCode.INVALID_ENCODING, IssueCode.FILE_CHANGED}
    assert "private" not in result.model_dump_json()


def test_empty_file_does_not_claim_a_known_valid_schema():
    result = parse("")
    assert result.records == ()
    assert result.completeness == "partial"
    assert result.issues[0].code == IssueCode.MISSING_FIELDS
