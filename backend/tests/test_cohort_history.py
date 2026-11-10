"""The capture index contract cannot claim query measurements or complete coverage."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.performance.cohort_history_models import (
    CohortHistory,
    CohortHistoryItem,
    CohortHistoryRequest,
    completed_history_request,
)

HOUR = datetime(2026, 10, 18, 10, tzinfo=UTC)
NOW = HOUR + timedelta(hours=2)


def item(**changes):
    return CohortHistoryItem(
        **(
            dict(
                trace_id="a" * 32,
                probe="roads",
                source="gis",
                started_at=HOUR,
                finished_at=HOUR + timedelta(seconds=1),
                status="succeeded",
            )
            | changes
        )
    )


def report(**changes):
    return CohortHistory(
        **(
            dict(
                hour_start=HOUR,
                hour_end=HOUR + timedelta(hours=1),
                checked_at=NOW,
                retention_days=30,
                items=[item()],
                truncated=False,
                unverified_records=False,
            )
            | changes
        )
    )


def test_capture_index_keeps_operation_times_and_fixed_unknown_interpretation():
    value = report()
    assert value.time_basis == "console_capture_started_at"
    assert value.query_evidence == "not_evaluated"
    assert value.target_association == value.coverage == "not_established"
    assert set(value.items[0].model_dump()) == {
        "trace_id",
        "probe",
        "source",
        "started_at",
        "finished_at",
        "status",
    }
    assert value.model_dump_json().count("duration") == 0
    assert report(items=[]).items == []


@pytest.mark.parametrize(
    "value",
    [
        "2026-10-18T10:00:00",
        "2026-10-18T12:00:00+02:00",
        "2026-10-18T10:00:00.0000001Z",
        "2026-10-18T10:00:01Z",
        "2026-10-18T10:01:00Z",
        HOUR.replace(tzinfo=None),
        HOUR + timedelta(microseconds=1),
        0,
        True,
    ],
)
def test_request_rejects_non_utc_unaligned_and_coerced_inputs(value):
    with pytest.raises(ValidationError):
        CohortHistoryRequest(hour_start=value)


@pytest.mark.parametrize("construction", ["copy", "construct"])
def test_completed_request_revalidates_typed_models_and_retention(construction):
    query = CohortHistoryRequest(hour_start=HOUR)
    bad = (
        query.model_copy(update={"hour_start": HOUR + timedelta(seconds=1)})
        if construction == "copy"
        else CohortHistoryRequest.model_construct(hour_start=HOUR + timedelta(seconds=1))
    )
    with pytest.raises(ValidationError):
        completed_history_request(bad, NOW, 30)
    assert completed_history_request(query, HOUR + timedelta(hours=1), 30) == query
    assert completed_history_request(query, HOUR + timedelta(days=30), 30) == query
    for clock in (HOUR + timedelta(minutes=59), HOUR + timedelta(days=30, microseconds=1)):
        with pytest.raises(ValueError):
            completed_history_request(query, clock, 30)
    for days in (0, 31, True, "30"):
        with pytest.raises(ValueError):
            completed_history_request(query, NOW, days)
    with pytest.raises(ValueError):
        completed_history_request({"hour_start": HOUR}, NOW, 30)


@pytest.mark.parametrize(
    "changes",
    [
        {"status": "running"},
        {"finished_at": None},
        {"finished_at": HOUR - timedelta(microseconds=1)},
        {"status": "completed"},
        {"trace_id": "A" * 32},
        {"probe": "Roads"},
        {"source": "gis/roads"},
        {"query_duration_ms": 1},
    ],
)
def test_item_rejects_unknown_fields_and_incoherent_operation_times(changes):
    with pytest.raises(ValidationError):
        item(**changes)


@pytest.mark.parametrize("status", ["running", "succeeded", "failed", "cancelled", "interrupted"])
def test_each_operation_status_is_preserved_without_query_interpretation(status):
    value = item(status=status, finished_at=None if status == "running" else HOUR)
    assert value.status == status


@pytest.mark.parametrize(
    "changes",
    [
        {"hour_end": HOUR + timedelta(hours=2)},
        {"checked_at": HOUR + timedelta(minutes=59)},
        {"retention_days": True},
        {"retention_days": 31},
        {"truncated": 1},
        {"unverified_records": "false"},
        {"coverage": "complete"},
        {"target_association": "established"},
        {"query_evidence": "successful"},
        {"time_basis": "query_checked_at"},
        {"items": [item(), item()]},
        {"items": [item(started_at=HOUR - timedelta(microseconds=1))]},
        {"items": [item(started_at=HOUR + timedelta(hours=1), finished_at=NOW)]},
        {"items": [item(finished_at=NOW + timedelta(microseconds=1))]},
        {"items": [item(trace_id="b" * 32), item()]},
        {"items": [item().model_copy(update={"finished_at": None})]},
    ],
)
def test_report_revalidates_item_scope_order_clocks_and_fixed_interpretation(changes):
    with pytest.raises(ValidationError):
        report(**changes)
