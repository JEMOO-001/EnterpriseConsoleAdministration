"""Declared comparison boundaries exclude whole slots, never relabel native lifecycle."""

import asyncio
import json
from datetime import timedelta, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy import select, update

from app.monitoring.usage import comparison as domain
from app.monitoring.usage.comparison import RetainedComparisonHour, completed_request
from app.monitoring.usage.comparison_storage import UsageComparisonRepository, UsageComparisonStorage
from app.operations.records import Actor
from app.storage.schema import usage_history_buckets, usage_history_series
from tests.operations_support import ManualClock, console
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_usage_comparison import AT, SOURCE, comparison, retained, seed, selection

pytestmark = pytest.mark.usefixtures("portal")


def test_absent_boundary_preserves_existing_comparison_and_offsets_preserve_exact_microseconds():
    unbounded = comparison()
    assert unbounded.baseline_since is None and unbounded.boundary_basis == "not_supplied"
    assert unbounded.baseline.sample_count == 5 and unbounded.baseline.median_seconds == 3
    boundary = AT - timedelta(weeks=5) + timedelta(minutes=30, microseconds=1)
    offset = boundary.astimezone(timezone(timedelta(hours=3)))
    for value in (boundary, offset, offset.isoformat()):
        query = selection(baseline_since=value)
        assert query.baseline_since == boundary
        assert query.baseline_since.utcoffset() == timedelta(0)
        result = comparison(query=query)
        assert result.baseline_since == boundary and result.boundary_basis == "operator_declared"
        assert result.continuity == "unknown"
        body = json.loads(result.model_dump_json())
        assert body["baseline_since"] == boundary.isoformat().replace("+00:00", "Z")


@pytest.mark.parametrize(
    "invalid",
    [
        0,
        True,
        "0",
        AT.replace(tzinfo=None),
        AT.isoformat().removesuffix("+00:00"),
        AT + timedelta(microseconds=1),
        "2026-02-30T12:00:00Z",
        "2026-10-09T12:00:00.0000001Z",
        "x" * 41,
    ],
)
def test_boundary_requires_a_supported_aware_timestamp_not_after_the_selected_hour(invalid):
    with pytest.raises(ValidationError):
        selection(baseline_since=invalid)


def test_exact_boundary_is_inclusive_and_keeps_twelve_slots_and_five_sample_requirement():
    result = comparison(values=tuple(range(1, 13)), query=selection(baseline_since=AT - timedelta(weeks=5)))
    assert result.selected.eligible and result.selected.value_seconds == 10
    assert len(result.prior_hours) == 12
    assert result.baseline.sample_count == 5 and result.baseline.median_seconds == 3
    assert result.comparison_availability == "available"
    assert result.prior_hours[4].eligible and result.prior_hours[4].value_seconds == 5
    assert result.baseline.excluded_count == 7
    assert all(
        hour.reason == "before_declared_boundary"
        and not hour.eligible
        and hour.value_seconds is None
        and hour.observed_at is None
        for hour in result.prior_hours[5:]
    )


def test_a_microsecond_inside_a_prior_hour_excludes_the_entire_straddling_hour():
    start = AT - timedelta(weeks=5)
    for boundary in (start + timedelta(microseconds=1), start + timedelta(hours=1)):
        result = comparison(values=tuple(range(1, 13)), query=selection(baseline_since=boundary))
        assert result.selected.value_seconds == 10
        assert result.prior_hours[4].reason == "before_declared_boundary"
        assert result.prior_hours[4].value_seconds is None
        assert result.baseline.sample_count == 4
        assert result.baseline.median_seconds is None
        assert result.comparison_availability == "insufficient_history"
        assert result.absolute_difference_seconds is None and result.percent_difference is None
    before = comparison(query=selection(baseline_since=start - timedelta(microseconds=1)))
    assert before.baseline.sample_count == 5 and before.prior_hours[4].eligible


def test_excluded_slots_never_project_payload_or_capture_metadata_and_need_not_exist(monkeypatch):
    private_payload = "PRIVATE_EXCLUDED_NATIVE_PAYLOAD"
    private_capture = "PRIVATE_EXCLUDED_CAPTURE_METADATA"
    parse, capture = domain._bucket, domain._capture

    def guarded_parse(value):
        assert value != private_payload, "An excluded payload reached retained-value projection."
        return parse(value)

    def guarded_capture(value, *args):
        assert value != private_capture, "Excluded capture metadata reached projection."
        return capture(value, *args)

    monkeypatch.setattr(domain, "_bucket", guarded_parse)
    monkeypatch.setattr(domain, "_capture", guarded_capture)
    query = selection(baseline_since=AT - timedelta(weeks=5))
    result = comparison(
        query=query,
        candidates=[
            retained(AT, 10),
            RetainedComparisonHour(
                AT - timedelta(weeks=7) + timedelta(hours=1), private_capture, private_payload
            ),
        ],
    )
    assert result.prior_hours[6].reason == "before_declared_boundary"
    assert result.prior_hours[0].reason == "not_retained"
    assert result.selected.value_seconds == 10
    assert private_payload not in result.model_dump_json() and private_capture not in result.model_dump_json()
    empty = comparison(candidates=[], query=selection(baseline_since=AT))
    assert empty.selected.reason == "not_retained"
    assert all(hour.reason == "before_declared_boundary" for hour in empty.prior_hours)
    assert empty.baseline.sample_count == 0


def test_copied_boundary_is_revalidated_and_response_basis_cannot_claim_unprovided_evidence():
    copied = selection().model_copy(update={"baseline_since": AT + timedelta(microseconds=1)})
    with pytest.raises(ValueError):
        completed_request(copied, AT + timedelta(hours=2))
    invalid_text = selection().model_copy(update={"baseline_since": "0"})
    with pytest.raises(ValueError):
        completed_request(invalid_text, AT + timedelta(hours=2))
    result = comparison()
    with pytest.raises(ValidationError):
        type(result).model_validate({**result.model_dump(), "boundary_basis": "operator_declared"})


def test_repository_omits_excluded_bucket_rows_and_storage_keeps_retained_evidence_unchanged():
    async def run():
        clock = ManualClock(AT + timedelta(hours=2))
        async with console() as app:
            database = app.state.operations.database
            owner = Actor.of(app.state.operations.portal_url, "alice")
            await seed(database, owner, AT, clock=clock)
            boundary = AT - timedelta(weeks=5)
            query = selection(baseline_since=boundary)
            async with database.transaction() as session:
                average = (
                    await session.execute(
                        select(usage_history_series.c.id).where(
                            usage_history_series.c.actor_key == owner.key,
                            usage_history_series.c.metric == "RequestAvgResponseTime",
                        )
                    )
                ).scalar_one()
                await session.execute(
                    update(usage_history_buckets)
                    .where(
                        usage_history_buckets.c.series_id == average,
                        usage_history_buckets.c.resolution == "hourly",
                        usage_history_buckets.c.end_at < boundary + timedelta(hours=1),
                    )
                    .values(payload="PRIVATE_OLDER_BUCKET_MUST_NOT_BE_READ")
                )
                before = (
                    await session.execute(select(usage_history_buckets).order_by(usage_history_buckets.c.id))
                ).all()
                unit, candidates = await UsageComparisonRepository().read(
                    session, owner, query, SOURCE, clock.now()
                )
                assert unit == "seconds" and len(candidates) == 6
                assert {candidate.end_at for candidate in candidates} == {
                    AT - timedelta(weeks=week) + timedelta(hours=1) for week in range(6)
                }
                assert all(
                    candidate.payload != "PRIVATE_OLDER_BUCKET_MUST_NOT_BE_READ" for candidate in candidates
                )
            result = await UsageComparisonStorage(database, history_source_ref=SOURCE, clock=clock).compare(
                owner, query, source_checked_at=clock.now(), confirm=lambda: None
            )
            assert result.baseline.sample_count == 5
            assert result.baseline.median_seconds == pytest.approx(3.3)
            assert result.selected.value_seconds == pytest.approx(2.1)
            assert all(hour.reason == "before_declared_boundary" for hour in result.prior_hours[5:])
            foreign = await UsageComparisonStorage(database, history_source_ref=SOURCE, clock=clock).compare(
                Actor.of(owner.portal, "Alice"), query, source_checked_at=clock.now(), confirm=lambda: None
            )
            assert foreign.selected.reason == "not_retained" and foreign.baseline.sample_count == 0
            assert all(
                hour.value_seconds is None and hour.observed_at is None for hour in foreign.prior_hours
            )
            async with database.transaction() as session:
                assert (
                    await session.execute(select(usage_history_buckets).order_by(usage_history_buckets.c.id))
                ).all() == before

    asyncio.run(run())
