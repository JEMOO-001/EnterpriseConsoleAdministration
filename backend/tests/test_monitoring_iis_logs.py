"""Validated native IIS evidence, privacy boundaries and honest snapshot coverage."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.agent import IisW3cParser
from app.agent.models import AgentTelemetry, IisFileTelemetry, IisRecord, IisTelemetry, IssueCode, issues
from app.monitoring.hosts.host_models import HostMetricResult
from app.monitoring.logs import iis_logs
from app.monitoring.logs.iis_logs import IisLogProjector
from app.monitoring.logs.log_models import LogQuery

NOW = datetime(2026, 10, 9, 12, 0, tzinfo=UTC)
SOURCE = "host-one"
TARGET = "iis:host-one"
RESOURCE = "resource-00000001"


@pytest.fixture(autouse=True)
def frozen_clock(monkeypatch):
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz is not None else NOW.replace(tzinfo=None)

    monkeypatch.setattr(iis_logs, "datetime", Clock)


def query(**changes):
    return LogQuery.model_validate(
        {"from_time": NOW - timedelta(hours=1), "to_time": NOW, "level": "DEBUG", **changes}
    )


def record(*, resource=RESOURCE, seconds=1, status=200, substatus=0, win32=0, duration=0, timestamp=None):
    symptoms = []
    if status is not None and status >= 500:
        symptoms.append("http_server_error")
    if status in {401, 403}:
        symptoms.append("http_access_denied")
    if status == 404:
        symptoms.append("http_not_found")
    if status == 408:
        symptoms.append("http_timeout")
    if win32 is not None and win32 != 0:
        symptoms.append("win32_error")
    return IisRecord.model_validate(
        {
            "resource_id": resource,
            "timestamp": timestamp or NOW - timedelta(seconds=seconds),
            "status": status,
            "substatus": substatus,
            "win32_status": win32,
            "duration_ms": duration,
            "symptoms": symptoms,
        }
    )


def file(*records, resource=RESOURCE, completeness="complete", issue_codes=()):
    return IisFileTelemetry(
        resource_id=resource,
        completeness=completeness,
        issues=issues(*issue_codes),
        bytes_read=len(records) * 64,
        rows_seen=len(records),
        records=records,
    )


def report(*files, **changes):
    return HostMetricResult(
        source_ref=SOURCE,
        checked_at=NOW,
        sampled_at=NOW,
        availability="available",
        complete=all(item.completeness == "complete" for item in files),
        telemetry=AgentTelemetry(checked_at=NOW, iis=IisTelemetry(checked_at=NOW, files=files)),
        **changes,
    )


def project(native, **filters):
    return IisLogProjector.project(native, query(**filters), TARGET)


@pytest.mark.parametrize(
    ("status", "win32", "level", "pattern"),
    [
        (503, 64, "SEVERE", "iis_http_server_error"),
        (599, 0, "SEVERE", "iis_http_server_error"),
        (401, 0, "WARNING", "iis_http_access_denied"),
        (403, 5, "WARNING", "iis_http_access_denied"),
        (404, 0, "WARNING", "iis_http_not_found"),
        (408, 0, "WARNING", "iis_http_timeout"),
        (429, 0, "WARNING", "iis_http_client_error"),
        (302, 0, "INFO", "iis_http_redirect"),
        (204, 0, "INFO", "iis_http_success"),
        (100, 0, "INFO", "iis_http_informational"),
        (None, 0, "WARNING", "iis_http_status_unknown"),
        (200, 64, "WARNING", "iis_win32_error"),
    ],
)
def test_native_status_projection_is_fixed_symptom_evidence(status, win32, level, pattern):
    result = project(
        report(
            file(
                record(status=status, win32=win32, substatus=2, duration=1500),
                completeness="partial" if status is None else "complete",
            )
        )
    )
    event = result.logs[0]
    assert (event.level, event.pattern, event.code) == (level, pattern, status)
    assert "HTTP substatus 2." in event.message and f"Win32 status {win32}." in event.message
    assert event.elapsed_value == 1500 and event.elapsed_unit == "ms"
    assert not event.pattern_inferred
    assert event.source == f"iis:{SOURCE}:{RESOURCE}"
    assert event.machine_ref is event.request_ref is event.service_ref is None
    assert not result.complete and all(item.health == "unknown" for item in result.observations)


def test_missing_fields_never_become_zero_or_success_and_zero_native_values_survive():
    missing = record(status=None, substatus=None, win32=None, duration=None)
    zero = record(seconds=2)
    result = project(
        report(file(missing, zero, completeness="partial", issue_codes=(IssueCode.MISSING_VALUE,)))
    )
    unknown, observed_zero = result.logs
    assert unknown.level == "WARNING" and unknown.code is None and unknown.elapsed_value is None
    assert "HTTP status is unknown." in unknown.message
    assert "HTTP substatus is unknown." in unknown.message and "Win32 status is unknown." in unknown.message
    assert observed_zero.level == "INFO" and observed_zero.code == 200 and observed_zero.elapsed_value == 0
    assert "HTTP substatus 0." in observed_zero.message and "Win32 status 0." in observed_zero.message
    assert "null" in result.model_dump_json() and "Some W3C numeric values" in " ".join(result.limitations)


def test_real_w3c_parser_drops_urls_paths_subjects_and_arbitrary_host_error_text():
    raw = (
        "#Fields: date time time-taken sc-status sc-substatus sc-win32-status cs-uri-stem cs-username c-ip\n"
        "2026-10-09 11:59:59 0 503 2 64 /private-route alice-private 10.9.8.7\n"
    )
    native = IisW3cParser().parse(raw.encode(), RESOURCE)
    result = project(report(native, message="C:\\private\\secrets.log denied password=private-secret"))
    assert len(result.logs) == 1 and result.logs[0].code == 503
    payload = result.model_dump_json()
    for private in (
        "private-route",
        "alice-private",
        "10.9.8.7",
        "secrets.log",
        "private-secret",
        "cs-username",
        "#Fields",
    ):
        assert private not in payload
    assert project(report(native), text="alice-private").logs == []
    assert len(project(report(native), text="HTTP SERVER ERROR").logs) == 1


def test_partial_and_unavailable_files_are_distinct_from_empty_historical_results():
    partial = file(
        record(status=403),
        completeness="partial",
        issue_codes=(IssueCode.INPUT_LIMIT, IssueCode.FILE_CHANGED),
    )
    unavailable = file(
        resource="resource-00000002", completeness="unavailable", issue_codes=(IssueCode.FILE_REJECTED,)
    )
    native = report(unavailable, partial)
    result = project(native)
    assert len(result.logs) == 1 and result.scanned == 1 and not result.complete
    assert [item.availability for item in result.observations] == ["limited", "limited", "unavailable"]
    assert all(item.health == "unknown" for item in result.observations)
    wording = " ".join(result.limitations)
    assert "file changed during reading" in wording and "input bound was reached" in wording
    assert "trusted file boundary" in wording
    empty = project(native, text="unmatched projected phrase")
    assert empty.logs == [] and empty.scanned == 1 and not empty.complete
    assert empty.observations[0].availability == "limited"
    assert "requested historical window" in " ".join(empty.limitations)
    all_unavailable = project(report(unavailable))
    assert all_unavailable.scanned == 0 and all_unavailable.logs == []
    assert all_unavailable.observations[0].availability == "unavailable"
    assert all_unavailable.observations[0].failure == "IIS_FILES_UNAVAILABLE"


def test_even_complete_native_file_with_no_matching_events_is_limited_snapshot_coverage():
    result = project(report(file(record())), level="SEVERE")
    assert result.logs == [] and result.scanned == 1 and not result.complete
    assert result.observations[0].availability == "limited" and result.observations[0].health == "unknown"
    assert "1 configured files, 64 bytes read, 1 rows seen and 1 retained records" in " ".join(
        result.limitations
    )


@pytest.mark.parametrize(
    ("availability", "failure", "expected"),
    [("setup_required", "NOT_CONFIGURED", "not_configured"), ("unavailable", "TIMEOUT", "unavailable")],
)
def test_unavailable_host_never_projects_attached_payload_or_upstream_failure_message(
    availability, failure, expected
):
    native = report(file(record(status=500))).model_copy(
        update={"availability": availability, "failure": failure, "message": "private-upstream-host-error"}
    )
    result = project(native)
    assert not result.logs and result.scanned == 0 and not result.complete
    assert result.observations[0].availability == expected and result.observations[0].failure == failure
    assert "private-upstream-host-error" not in result.model_dump_json()


@pytest.mark.parametrize(
    "telemetry",
    [None, AgentTelemetry(checked_at=NOW), AgentTelemetry(checked_at=NOW, iis=IisTelemetry(checked_at=NOW))],
)
def test_absent_agent_or_iis_sources_do_not_claim_no_incidents(telemetry):
    native = HostMetricResult(
        source_ref=SOURCE, checked_at=NOW, availability="available", telemetry=telemetry
    )
    result = project(native)
    assert not result.logs and not result.complete and result.scanned == 0
    assert result.observations[0].availability == ("unavailable" if telemetry is None else "not_configured")
    assert result.observations[0].health == "unknown"


def test_timezone_window_endpoints_level_and_safe_text_filters_apply_to_native_events():
    plus_three = timezone(timedelta(hours=3))
    native = report(
        file(
            record(seconds=0, status=500),
            record(seconds=3600, status=404),
            record(seconds=3601, status=500),
            record(seconds=-1, status=500),
            record(seconds=30, status=200),
        )
    )
    result = project(
        native,
        from_time=(NOW - timedelta(hours=1)).astimezone(plus_three),
        to_time=NOW.astimezone(plus_three),
        level="WARNING",
    )
    assert [event.code for event in result.logs] == [500, 404]
    assert [event.time for event in result.logs] == [NOW, NOW - timedelta(hours=1)]
    assert all(event.time.tzinfo is UTC for event in result.logs)
    assert len(project(native, level="SEVERE", text="HTTP status 500").logs) == 1
    assert project(native, text="resource-00000001").logs == []


def test_identical_canonical_records_collapse_and_distinct_numeric_events_survive_repeat_queries():
    a = record(duration=9)
    b = record(duration=10)
    second_file = file(record(resource="resource-00000002", duration=9), resource="resource-00000002")
    first_file = file(a, a, b)
    result = project(report(second_file, first_file))
    reordered = project(report(first_file, second_file))
    assert (
        result.model_dump() == reordered.model_dump() == project(report(second_file, first_file)).model_dump()
    )
    assert result.scanned == 4 and len(result.logs) == len({event.key for event in result.logs}) == 3
    assert sorted(event.elapsed_value for event in result.logs) == [9, 9, 10]
    assert "1 identical retained records were omitted" in " ".join(result.limitations)
    assert "request multiplicity is unknown" in " ".join(result.limitations)


def test_600_record_scan_bound_remains_honest_when_filter_matches_nothing():
    files = []
    for index in range(1, 5):
        resource = f"resource-{index:08x}"
        files.append(
            file(
                *(record(resource=resource, seconds=second, duration=index) for second in range(200)),
                resource=resource,
            )
        )
    result = project(report(*reversed(files)))
    assert result.scanned == len(result.logs) == 600 and not result.complete
    assert all("resource-00000004" not in event.source for event in result.logs)
    assert result.logs == sorted(result.logs, key=lambda event: (-event.time.timestamp(), event.key))
    assert "800 retained records" in " ".join(result.limitations)
    assert "not a global newest-event selection" in " ".join(result.limitations)
    filtered = project(report(*files), text="no matching wording")
    assert filtered.scanned == 600 and filtered.logs == [] and not filtered.complete
    assert "600-record projection bound" in " ".join(filtered.limitations)


@pytest.mark.parametrize("field", ["machine", "service", "user", "request_id", "component"])
def test_unsupported_filters_fail_before_inspecting_the_report(field):
    search = query(**{field: "REST" if field == "component" else "private-selector"})
    with pytest.raises(ValueError, match="support only level"):
        IisLogProjector.project(None, search, TARGET)


@pytest.mark.parametrize(
    "changes",
    [
        {"to_time": NOW + timedelta(microseconds=1)},
        {
            "from_time": NOW - timedelta(days=90, microseconds=1),
            "to_time": NOW - timedelta(days=89, hours=23),
        },
    ],
)
def test_future_and_older_than_90_day_windows_fail_before_inspecting_report(changes):
    with pytest.raises(ValueError, match="past window within the last 90 days"):
        IisLogProjector.project(None, query(**changes), TARGET)


def test_exact_90_day_and_24_hour_limits_are_accepted_and_naive_times_are_rejected():
    search = query(from_time=NOW - timedelta(days=90), to_time=NOW - timedelta(days=89))
    IisLogProjector.validate_query(search)
    with pytest.raises(ValidationError, match="at most 24 hours"):
        query(from_time=NOW - timedelta(hours=24, microseconds=1))
    with pytest.raises(ValidationError, match="require a timezone"):
        query(from_time=NOW.replace(tzinfo=None) - timedelta(hours=1))


@pytest.mark.parametrize(
    "target",
    ["https://private-host", "C:\\private\\file.log", "../private", "user@example.test", "x" * 49, ""],
)
def test_targets_cannot_turn_into_raw_paths_urls_or_subject_labels(target):
    with pytest.raises(ValueError, match="private IIS target selector"):
        IisLogProjector.project(report(file(record())), query(), target)


def test_native_model_boundary_rejects_arbitrary_fields_paths_and_invalid_status_values():
    payload = record().model_dump()
    for change in (
        {"resource_id": "C:\\private\\file.log"},
        {"url": "https://private-host"},
        {"status": 600},
        {"duration_ms": True},
    ):
        with pytest.raises(ValidationError):
            IisRecord.model_validate({**payload, **change})
