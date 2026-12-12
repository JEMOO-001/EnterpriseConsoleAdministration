"""Bounded completed-hour inputs and typed half-open contextual projections."""

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.inventory.models import Observation
from app.monitoring.context import completed_context_request, hour_logs
from app.monitoring.context_models import UsageLogContextRequest
from app.monitoring.logs.log_models import DiagnosticLog, LogSourceResult
from app.monitoring.logs.log_projection import group_logs
from app.monitoring.models import LogInspection

NOW = datetime(2026, 10, 10, 12, 30, tzinfo=UTC)
HOUR = NOW.replace(hour=11, minute=0)


def request(**changes):
    return UsageLogContextRequest(
        **{
            "source": "gis",
            "report_ref": "report-" + "a" * 16,
            "resource_ref": "resource-" + "b" * 16,
            "hour_start": HOUR,
            **changes,
        }
    )


def event(number, at):
    return DiagnosticLog(
        key=f"gis:{number}",
        target="gis",
        time=at,
        level="WARNING",
        code=1,
        source="serveradmin/logs/query",
        machine_ref=None,
        request_ref=None,
        pattern="context-warning",
        message="A safe synthetic warning.",
        pattern_inferred=False,
        elapsed_value=0,
        elapsed_unit="ms",
    )


def inspection(logs, *, complete=True, limits=None):
    return LogInspection(
        checked_at=NOW,
        from_time=HOUR,
        to_time=HOUR + timedelta(hours=1),
        scope="Synthetic actor-private source",
        result=LogSourceResult(
            target="gis",
            complete=complete,
            scanned=600,
            logs=logs,
            limitations=limits or [],
            observations=[
                Observation(source="serveradmin/logs/query", checked_at=NOW, message="Synthetic bounded page")
            ],
        ),
        patterns=group_logs(logs),
        interpretation=[],
    )


@pytest.mark.parametrize("source", ["Portal", "Console", "IIS:" + "a" * 40, "https://other.test", "Gis"])
def test_context_accepts_only_typed_server_aliases(source):
    with pytest.raises(ValidationError):
        request(source=source)


@pytest.mark.parametrize(
    "hour", [NOW.replace(minute=0), HOUR - timedelta(days=90), datetime(2026, 10, 10, 11)]
)
def test_future_old_and_naive_context_hours_are_refused(hour):
    with pytest.raises((ValidationError, ValueError)):
        completed_context_request(request(hour_start=hour), NOW)


def test_completed_context_normalizes_aligned_offset_hour_and_rejects_copied_bypass():
    chosen = completed_context_request(request(hour_start=HOUR.astimezone(timezone(timedelta(hours=2)))), NOW)
    assert isinstance(chosen, UsageLogContextRequest) and chosen.hour_start == HOUR
    assert chosen.hour_start.tzinfo == UTC
    with pytest.raises(ValueError):
        completed_context_request(chosen.model_copy(update={"source": "Console"}), NOW)
    with pytest.raises(ValueError):
        completed_context_request(chosen.model_copy(update={"hour_start": HOUR.replace(second=1)}), NOW)


def test_half_open_context_retains_start_and_last_millisecond_preserving_scan_and_omissions():
    end = HOUR + timedelta(hours=1)
    original = inspection(
        [
            event(1, HOUR),
            event(2, HOUR + timedelta(milliseconds=1)),
            event(3, end - timedelta(milliseconds=1)),
            event(4, end),
        ],
        complete=False,
        limits=["Synthetic three-page bound already reached."],
    )
    projected = hour_logs(original, request())
    assert [log.key for log in projected.result.logs] == ["gis:1", "gis:2", "gis:3"]
    assert projected.result.scanned == 600 and not projected.result.complete
    assert projected.result.limitations[0] == original.result.limitations[0]
    assert len(projected.result.limitations) == 2 and len(original.result.logs) == 4
    assert len(projected.patterns) == 1 and projected.patterns[0].count == 3
    assert projected.patterns[0].last_at == end - timedelta(milliseconds=1)
    assert projected.result.observations == original.result.observations
    assert all(log.elapsed_value == 0 and log.elapsed_unit == "ms" for log in projected.result.logs)


def test_boundary_only_and_genuine_empty_contexts_keep_distinct_coverage():
    boundary = hour_logs(inspection([event(1, HOUR + timedelta(hours=1))]), request())
    empty = hour_logs(inspection([]), request())
    assert not boundary.result.logs and not boundary.patterns and not boundary.result.complete
    assert boundary.result.scanned == 600 and boundary.result.limitations
    assert not empty.result.logs and not empty.patterns and empty.result.complete
    assert not empty.result.limitations
