"""Strict fixed lifecycle projection; native timestamps are reported evidence, not continuity proof."""

from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from app.performance.service_lifecycle_models import (
    LIFECYCLE_INTERPRETATION,
    ServiceLifecycleReport,
    project_service_lifecycle,
)

EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
MAX_MILLISECONDS = 253402300799999
PRIVATE = "PRIVATE_SERVICE_LIFECYCLE_PATH_TOKEN_MESSAGE_SENTINEL"


def test_projection_preserves_native_order_duplicates_zero_and_millisecond_precision_without_private_fields():
    body = {
        "lifecycleinfos": [
            {"type": "started", "timestamp": 1001, "message": PRIVATE},
            {"type": "created", "timestamp": 0, "user": PRIVATE},
            {"type": "started", "timestamp": 1001, "machine": PRIVATE},
            {"type": "edited", "timestamp": 1},
            {"type": "stopped", "timestamp": MAX_MILLISECONDS},
        ],
        "lastmodified": 2001,
        "private": PRIVATE,
    }
    events, modified = project_service_lifecycle(body)
    assert [event.type for event in events] == ["started", "created", "started", "edited", "stopped"]
    assert events[0].reported_at == EPOCH + timedelta(milliseconds=1001)
    assert events[1].reported_at == EPOCH
    assert events[3].reported_at == EPOCH + timedelta(milliseconds=1)
    assert events[-1].reported_at == datetime(9999, 12, 31, 23, 59, 59, 999000, tzinfo=UTC)
    assert modified == EPOCH + timedelta(milliseconds=2001)
    report = ServiceLifecycleReport(
        probe="service-one",
        source="server-one",
        checked_at=EPOCH,
        events=events,
        last_modified_at=modified,
        interpretation=list(LIFECYCLE_INTERPRETATION),
    )
    assert report.timestamp_basis == "native_unix_milliseconds"
    assert report.history_coverage == report.physical_continuity == "not_established"
    assert len(report.interpretation) == 4
    assert all(set(event.model_dump()) == {"type", "reported_at"} for event in report.events)
    assert PRIVATE not in report.model_dump_json()


def test_empty_native_history_and_absent_lastmodified_stay_distinct_from_reported_zero():
    assert project_service_lifecycle({"lifecycleinfos": []}) == ([], None)
    assert project_service_lifecycle({"lifecycleinfos": [], "lastmodified": 0}) == ([], EPOCH)
    events, modified = project_service_lifecycle(
        {"lifecycleinfos": [{"type": "created", "timestamp": 1}], "lastmodified": 2}
    )
    assert modified > events[-1].reported_at


@pytest.mark.parametrize("count", [128, 129])
def test_native_event_count_has_an_exact_fixed_bound_without_silent_truncation(count):
    body = {"lifecycleinfos": [{"type": "edited", "timestamp": index} for index in range(count)]}
    if count == 128:
        events, modified = project_service_lifecycle(body)
        assert len(events) == count and modified is None
    else:
        with pytest.raises(ValueError):
            project_service_lifecycle(body)


@pytest.mark.parametrize("invalid", [True, False, -1, 1.0, "1", None, MAX_MILLISECONDS + 1])
@pytest.mark.parametrize("field", ["timestamp", "lastmodified"])
def test_only_bounded_integer_native_milliseconds_are_accepted(field, invalid):
    body = {"lifecycleinfos": [{"type": "created", "timestamp": 0}], "lastmodified": 0}
    if field == "timestamp":
        body["lifecycleinfos"][0][field] = invalid
    else:
        body[field] = invalid
    with pytest.raises(ValueError):
        project_service_lifecycle(body)


@pytest.mark.parametrize(
    "body",
    [
        None,
        [],
        {},
        {"lifecycleinfos": None},
        {"lifecycleinfos": {}},
        {"lifecycleinfos": [None]},
        {"lifecycleinfos": [[]]},
        {"lifecycleinfos": [{"type": "started"}]},
        {"lifecycleinfos": [{"timestamp": 1}]},
        {"lifecycleinfos": [{"type": "restart", "timestamp": 1}]},
        {"lifecycleinfos": [{"type": "created", "timestamp": 0}, {"type": PRIVATE, "timestamp": 1}]},
    ],
)
def test_malformed_or_unknown_event_refuses_the_complete_projection_without_partial_success(body):
    with pytest.raises(ValueError):
        project_service_lifecycle(body)


def test_public_report_cannot_include_raw_native_fields_or_claim_complete_history():
    fields = dict(
        probe="service-one",
        source="server-one",
        checked_at=EPOCH,
        events=[],
        last_modified_at=None,
        interpretation=list(LIFECYCLE_INTERPRETATION),
    )
    for patch in (
        {"path": PRIVATE},
        {"history_coverage": "complete"},
        {"physical_continuity": "established"},
    ):
        with pytest.raises(ValidationError):
            ServiceLifecycleReport(**(fields | patch))
