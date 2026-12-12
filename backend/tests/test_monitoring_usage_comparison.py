"""Native weighted hours, private migrated reads and actual session/cancellation fences."""

import asyncio
import hashlib
import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select, update

from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.storage import CollectionRepository, CollectionStorage
from app.monitoring.usage.comparison import (
    MAX_BUCKET_BYTES,
    RetainedComparisonHour,
    UsageComparisonBuilder,
    completed_request,
)
from app.monitoring.usage.comparison_models import UsageComparisonRequest
from app.monitoring.usage.comparison_storage import UsageComparisonRepository, UsageComparisonStorage
from app.monitoring.usage.rollup_models import UsageRollupBucket
from app.monitoring.usage.usage_models import ReportDescriptor, UsagePoint, UsageReportResult, UsageSeries
from app.operations.records import Actor
from app.storage.schema import monitoring_collections, usage_history_buckets, usage_history_series
from tests.operations_support import ManualClock, browser, console, ok, sign_in, sign_out
from tests.test_monitoring_api import SERVER, portal  # noqa: F401

pytestmark = pytest.mark.usefixtures("portal")
AT = datetime(2026, 10, 9, 12, tzinfo=UTC)
REF = opaque_reference("private-report-name", "gis", "report")
RESOURCE = opaque_reference("services/private.MapServer", "gis", "resource")
SOURCE = hashlib.sha256(f"{SERVER.public_url}\0{SERVER.admin_url}".encode()).hexdigest()
ENDPOINT = "/api/monitoring/history/comparison"


def selection(hour_start=AT, **changes):
    return UsageComparisonRequest(
        source="gis", report_ref=REF, resource_ref=RESOURCE, hour_start=hour_start, **changes
    )


def retained(start, number, *, observed=AT + timedelta(hours=2), **changes):
    bucket = UsageRollupBucket(
        start_at=start,
        end_at=start + timedelta(hours=1),
        value=number,
        complete=True,
        covered_seconds=3600,
        native_slices=2,
        missing_slices=0,
        excluded_slices=0,
        limitations=[],
    )
    payload = json.loads(bucket.model_dump_json())
    payload.update(
        {key: value.isoformat() if isinstance(value, datetime) else value for key, value in changes.items()}
    )
    return RetainedComparisonHour(start + timedelta(hours=1), observed, json.dumps(payload))


def comparison(values=(1, 2, 3, 4, 5), selected=10, *, candidates=None, query=None, unit="seconds"):
    query = query or selection()
    candidates = (
        candidates
        if candidates is not None
        else [
            retained(query.hour_start, selected),
            *[
                retained(query.hour_start - timedelta(weeks=week), value)
                for week, value in enumerate(values, 1)
            ],
        ]
    )
    return UsageComparisonBuilder().build(
        query, candidates, unit=unit, now=AT + timedelta(hours=2), source_checked_at=AT + timedelta(hours=2)
    )


@pytest.mark.parametrize("values,median", [((1, 2, 3, 4, 5), 3), ((1, 2, 3, 4, 5, 6), 3.5)])
def test_distinct_completed_weekly_hours_have_conventional_median_and_signed_percent(values, median):
    result = comparison(values)
    assert result.baseline.availability == result.comparison_availability == "available"
    assert result.baseline.sample_count == len(values) and result.baseline.median_seconds == median
    assert result.absolute_difference_seconds == 10 - median
    assert result.percent_difference == pytest.approx(100 * (10 - median) / median)
    assert len(result.prior_hours) == 12 and result.baseline.candidate_count == 12
    assert result.continuity == "unknown" and result.selected.observed_at > result.selected.end_at
    assert "request-level percentiles" in " ".join(result.interpretation)


def test_negative_direction_keeps_absolute_magnitude_and_signed_percentage():
    result = comparison(selected=1)
    assert result.absolute_difference_seconds == 2 and result.percent_difference == pytest.approx(-200 / 3)


def test_offset_midnight_selects_strictly_earlier_matching_utc_weekday_and_hour():
    query = selection("2026-10-09T03:00:00+03:00")
    result = comparison(query=query)
    assert result.hour_start == AT.replace(hour=0)
    assert [item.start_at for item in result.prior_hours] == [
        result.hour_start - timedelta(weeks=week) for week in range(1, 13)
    ]
    assert all(
        item.start_at.weekday() == result.hour_start.weekday()
        and item.start_at.hour == 0
        and item.end_at < result.hour_start
        for item in result.prior_hours
    )


def test_four_prior_hours_or_unknown_selected_hour_withhold_comparison():
    insufficient = comparison((1, 2, 3, 4))
    assert (
        insufficient.baseline.availability == insufficient.comparison_availability == "insufficient_history"
    )
    assert insufficient.baseline.median_seconds is None and insufficient.absolute_difference_seconds is None
    unavailable = comparison(selected=None)
    assert unavailable.baseline.median_seconds == 3
    assert (
        unavailable.comparison_availability
        == unavailable.percent_unavailable_reason
        == "selected_hour_unavailable"
    )
    assert unavailable.percent_difference is None and unavailable.absolute_difference_seconds is None


def test_native_zero_is_eligible_but_zero_denominator_percentage_is_unknown():
    result = comparison((0, 0, 0, 0, 0), selected=2)
    assert result.baseline.median_seconds == 0 and result.baseline.sample_count == 5
    assert result.absolute_difference_seconds == 2 and result.percent_difference is None
    assert result.percent_unavailable_reason == "zero_baseline"


def test_even_median_underflow_and_percentage_overflow_have_explicit_unknown_states():
    underflow = comparison((0, 0, 0, 5e-324, 5e-324, 5e-324))
    assert (
        underflow.baseline.availability
        == underflow.comparison_availability
        == "numeric_precision_unavailable"
    )
    assert underflow.baseline.median_seconds is None and underflow.absolute_difference_seconds is None
    assert underflow.percent_unavailable_reason == "numeric_precision_unavailable"
    overflow = comparison((5e-324,) * 5, selected=10**15)
    assert overflow.baseline.availability == "available"
    assert (
        overflow.percent_difference is None
        and overflow.percent_unavailable_reason == "numeric_precision_unavailable"
    )


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"start_at": AT - timedelta(minutes=1)}, "invalid_interval"),
        ({"end_at": AT + timedelta(minutes=30)}, "invalid_interval"),
        ({"start_at": AT.replace(tzinfo=None)}, "invalid_interval"),
        ({"complete": False}, "incomplete_hour"),
        ({"covered_seconds": 1800}, "incomplete_hour"),
        ({"native_slices": 0}, "incomplete_hour"),
        ({"missing_slices": 1}, "incomplete_hour"),
        ({"excluded_slices": 1}, "incomplete_hour"),
        ({"limitations": ["incomplete_native_report"]}, "incomplete_hour"),
        ({"value": None}, "invalid_value"),
        ({"value": -1}, "invalid_value"),
        ({"value": 10**15 + 1}, "invalid_value"),
        ({"value": 10**309}, "invalid_value"),
        ({"value": True}, "invalid_retained_evidence"),
    ],
)
def test_independent_hour_geometry_native_coverage_and_value_validation(changes, reason):
    result = comparison(candidates=[retained(AT, 1, **changes)])
    assert not result.selected.eligible and result.selected.reason == reason
    assert result.selected.value_seconds is None


@pytest.mark.parametrize("capture", [AT, AT + timedelta(hours=3), AT.replace(tzinfo=None), None])
def test_invalid_or_future_capture_dates_cannot_enter_comparison(capture):
    result = comparison(candidates=[retained(AT, 1, observed=capture)])
    assert result.selected.reason == "invalid_capture_time" and result.selected.observed_at is None


@pytest.mark.parametrize(
    "payload",
    [
        "private raw native message",
        '{"value":1,"value":2}',
        '{"value":NaN}',
        '{"value":Infinity}',
        "{" + " " * MAX_BUCKET_BYTES + "}",
        '"' + "界" * (MAX_BUCKET_BYTES // 2) + '"',
        '"\ud800"',
        "[" * 1000 + "0" + "]" * 1000,
    ],
)
def test_malformed_duplicate_nonfinite_oversized_and_deep_payloads_stay_private(payload):
    candidate = replace(retained(AT, 1), payload=payload)
    result = comparison(candidates=[candidate])
    assert result.selected.reason == "invalid_retained_evidence"
    assert result.selected.value_seconds is None
    assert "private raw native message" not in result.model_dump_json()


def test_duplicate_slots_and_unverified_units_are_not_arbitrary_winners():
    first = retained(AT, 1)
    conflict = replace(first, payload=retained(AT, 2).payload)
    result = comparison(candidates=[first, conflict])
    assert result.selected.reason == "invalid_retained_evidence"
    assert comparison(candidates=[first], unit="unverified").selected.reason == "unverified_unit"
    with pytest.raises(ValueError, match="bounded work"):
        comparison(candidates=[first] * 14)


@pytest.mark.parametrize(
    "changes",
    [
        {"hour_start": "2026-10-09T12:00:00"},
        {"hour_start": "2026-10-09T12:01:00Z"},
        {"hour_start": "0001-01-01T00:00:00Z"},
        {"hour_start": "0001-01-01T00:00:00+03:00"},
        {"hour_start": "9999-12-31T23:00:00Z"},
        {"hour_start": 0},
        {"source": "https://private.example"},
        {"report_ref": "private-report-name"},
        {"resource_ref": "services/private.MapServer"},
        {"metric": "RequestCount"},
    ],
)
def test_fixed_request_rejects_unsupported_fields_timezone_alignment_and_datetime_edges(changes):
    fields = selection().model_dump() | changes
    with pytest.raises(ValidationError):
        UsageComparisonRequest.model_validate(fields)


def test_copied_frozen_request_and_unfinished_hour_are_revalidated():
    query = selection().model_copy(update={"hour_start": AT + timedelta(minutes=1)})
    with pytest.raises(ValueError):
        completed_request(query, AT + timedelta(hours=2))
    with pytest.raises(ValueError):
        completed_request(selection(), AT + timedelta(minutes=59))


def report(start, observed, value, *, source_ref=SOURCE):
    return UsageReportResult(
        target="gis",
        history_source_ref=source_ref,
        checked_at=observed,
        complete=True,
        report=ReportDescriptor(
            report_ref=REF, period="LAST_DAY", metrics=["RequestCount", "RequestAvgResponseTime"]
        ),
        series=[
            UsageSeries(
                resource_ref=RESOURCE,
                metric=metric,
                unit=unit,
                points=[
                    UsagePoint(end_at=start + timedelta(minutes=30 * index), value=sample)
                    for index, sample in enumerate(values)
                ],
            )
            for metric, unit, values in (
                ("RequestCount", "requests", (0, 10, 30)),
                ("RequestAvgResponseTime", "seconds", (None, value, value + 0.4)),
            )
        ],
    )


async def seed(database, actor, start, *, clock=None, weeks=12):
    clock = clock or ManualClock(datetime.now(UTC) - timedelta(seconds=1))
    storage = CollectionStorage(database, clock=clock)
    await storage.save(actor, report(start, clock.now(), 1.8), confirm=lambda: None)
    for week in range(1, weeks + 1):
        await storage.save(
            actor, report(start - timedelta(weeks=week), clock.now(), week), confirm=lambda: None
        )


async def stored_counts(database):
    async with database.transaction() as session:
        return tuple(
            [
                (await session.execute(select(func.count()).select_from(table))).scalar_one()
                for table in (monitoring_collections, usage_history_series, usage_history_buckets)
            ]
        )


def test_actual_native_weighted_hours_survive_raw_expiry_and_read_only_comparison_reopen():
    async def run():
        clock = ManualClock(AT + timedelta(hours=2))
        async with console() as app:
            database = app.state.operations.database
            actor = Actor.of(app.state.operations.portal_url, "alice")
            await seed(database, actor, AT, clock=clock)
            before = await stored_counts(database)
            result = await UsageComparisonStorage(database, history_source_ref=SOURCE, clock=clock).compare(
                actor, selection(), source_checked_at=clock.now(), confirm=lambda: None
            )
            assert result.selected.value_seconds == pytest.approx(2.1)
            assert result.baseline.sample_count == 12 and result.baseline.median_seconds == pytest.approx(6.8)
            assert result.absolute_difference_seconds == pytest.approx(4.7)
            assert await stored_counts(database) == before
        async with console() as reopened:
            result = await UsageComparisonStorage(
                reopened.state.operations.database, history_source_ref=SOURCE, clock=clock
            ).compare(actor, selection(), source_checked_at=clock.now(), confirm=lambda: None)
            assert result.baseline.sample_count == 12 and result.selected.value_seconds == pytest.approx(2.1)

    asyncio.run(run())


@pytest.mark.parametrize(
    "foreign", ["actor_case", "portal", "physical_source", "source", "report", "resource"]
)
def test_retained_comparison_requires_every_exact_private_namespace_dimension(foreign):
    async def run():
        clock = ManualClock(AT + timedelta(hours=2))
        async with console() as app:
            database = app.state.operations.database
            owner = Actor.of(app.state.operations.portal_url, "alice")
            await seed(database, owner, AT, clock=clock, weeks=5)
            actor, source_ref, query = owner, SOURCE, selection()
            if foreign == "actor_case":
                actor = Actor.of(owner.portal, "Alice")
            elif foreign == "portal":
                actor = Actor.of("https://other.example/portal", "alice")
            elif foreign == "physical_source":
                source_ref = "d" * 64
            else:
                fields = {
                    "source": "other",
                    "report": "report-" + "d" * 16,
                    "resource": "resource-" + "d" * 16,
                }
                key = foreign if foreign == "source" else foreign + "_ref"
                query = query.model_copy(update={key: fields[foreign]})
            result = await UsageComparisonStorage(
                database, history_source_ref=source_ref, clock=clock
            ).compare(actor, query, source_checked_at=clock.now(), confirm=lambda: None)
            assert result.baseline.sample_count == 0 and result.selected.reason == "not_retained"
            assert all(item.value_seconds is None for item in result.prior_hours)

    asyncio.run(run())


def test_storage_filters_expired_five_minute_and_other_metric_rows_without_deleting_history():
    async def run():
        clock = ManualClock(AT + timedelta(hours=2))
        async with console() as app:
            database = app.state.operations.database
            actor = Actor.of(app.state.operations.portal_url, "alice")
            await seed(database, actor, AT, clock=clock, weeks=5)
            before = await stored_counts(database)
            clock.advance(366 * 86400)
            result = await UsageComparisonStorage(database, history_source_ref=SOURCE, clock=clock).compare(
                actor, selection(), source_checked_at=clock.now(), confirm=lambda: None
            )
            assert result.baseline.sample_count == 0 and result.selected.reason == "not_retained"
            assert await stored_counts(database) == before

    asyncio.run(run())


@pytest.mark.parametrize("payload", ["private raw SQL", "x" * (MAX_BUCKET_BYTES + 1)])
def test_sql_payload_bound_and_corrupt_rows_are_unknown_without_raw_projection(payload):
    async def run():
        clock = ManualClock(AT + timedelta(hours=2))
        async with console() as app:
            database = app.state.operations.database
            actor = Actor.of(app.state.operations.portal_url, "alice")
            await seed(database, actor, AT, clock=clock, weeks=5)
            async with database.transaction() as session:
                await session.execute(
                    update(usage_history_buckets)
                    .where(
                        usage_history_buckets.c.resolution == "hourly",
                        usage_history_buckets.c.end_at == AT + timedelta(hours=1),
                    )
                    .values(payload=payload)
                )
            result = await UsageComparisonStorage(database, history_source_ref=SOURCE, clock=clock).compare(
                actor, selection(), source_checked_at=clock.now(), confirm=lambda: None
            )
            assert result.baseline.sample_count == 5
            assert (
                result.selected.reason == "invalid_retained_evidence"
                and result.selected.value_seconds is None
            )
            assert payload not in result.model_dump_json()

    asyncio.run(run())


def parameters(start):
    return {"source": "gis", "report_ref": REF, "resource_ref": RESOURCE, "hour_start": start.isoformat()}


@pytest.mark.parametrize("case", ["anonymous", "extra", "future", "edge"])
def test_api_refuses_invalid_or_unsigned_requests_before_any_native_contact(request, case):
    peer = request.getfixturevalue("portal")

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
            params = parameters(start)
            if case != "anonymous":
                await sign_in(client)
            if case == "extra":
                params["metric"] = "RequestCount"
            elif case == "future":
                params["hour_start"] = (
                    datetime.now(UTC).replace(minute=0, second=0, microsecond=0).isoformat()
                )
            elif case == "edge":
                params["hour_start"] = "0001-01-01T00:00:00Z"
            before = len(peer.calls)
            response = await client.get(ENDPOINT, params=params)
            assert response.status_code == (403 if case == "anonymous" else 422)
            assert len(peer.calls) == before and "private-report-name" not in response.text

    asyncio.run(run())


def test_api_uses_fresh_visibility_and_private_namespace_before_retained_lookup(request, monkeypatch):
    peer = request.getfixturevalue("portal")

    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as alice, browser(app) as bob:
            await sign_in(alice)
            await sign_in(bob, username="bob")
            start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
            actor = Actor.of(app.state.operations.portal_url, "alice")
            await seed(app.state.operations.database, actor, start)
            response = await alice.get(ENDPOINT, params=parameters(start))
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            body = response.json()
            assert body["baseline"]["sample_count"] == 12 and body["selected"][
                "value_seconds"
            ] == pytest.approx(2.1)
            assert all(
                secret not in response.text
                for secret in ("private-report-name", "private.MapServer", SOURCE, "alice", SERVER.public_url)
            )
            assert (await bob.get(ENDPOINT, params=parameters(start))).json()["baseline"]["sample_count"] == 0
            original = UsageComparisonRepository.read
            calls = []

            async def observed(repository, *args, **kwargs):
                calls.append(True)
                return await original(repository, *args, **kwargs)

            monkeypatch.setattr(UsageComparisonRepository, "read", observed)
            peer.overrides["/server/admin/usagereports"] = lambda _: ok({"error": {"code": 403}})
            hidden = await alice.get(ENDPOINT, params=parameters(start))
            assert hidden.status_code == 503 and hidden.json()["code"] == "HISTORY_SOURCE_NOT_VISIBLE"
            assert calls == [] and "prior_hours" not in hidden.json()

    asyncio.run(run())


def test_absent_current_resource_cannot_read_retained_values(monkeypatch):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
            calls = []

            async def forbidden(*args, **kwargs):
                calls.append(True)
                raise AssertionError("Retained lookup must not start.")

            monkeypatch.setattr(UsageComparisonRepository, "read", forbidden)
            response = await client.get(
                ENDPOINT, params=parameters(start) | {"resource_ref": "resource-" + "f" * 16}
            )
            assert response.status_code == 404 and response.json()["code"] == "HISTORY_SERIES_NOT_VISIBLE"
            assert calls == []

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["capture", "lookup"])
def test_actual_asgi_cancellation_during_capture_or_lookup_rolls_back_and_releases_connection(
    monkeypatch, phase
):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            reached = asyncio.Event()
            target = CollectionRepository if phase == "capture" else UsageComparisonRepository
            method = "save" if phase == "capture" else "read"
            original = getattr(target, method)

            async def hold(repository, *args, **kwargs):
                result = await original(repository, *args, **kwargs)
                reached.set()
                await asyncio.Event().wait()
                return result

            monkeypatch.setattr(target, method, hold)
            start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
            task = asyncio.create_task(client.get(ENDPOINT, params=parameters(start)))
            async with asyncio.timeout(5):
                await reached.wait()
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task
            assert app.state.operations.database._engine.pool.checkedout() == 0
            if phase == "capture":
                assert await stored_counts(app.state.operations.database) == (0, 0, 0)

    asyncio.run(run())


def test_late_sign_out_during_retained_lookup_withholds_private_response(monkeypatch):
    async def run():
        async with console(inventory_targets=[SERVER]) as app, browser(app) as client:
            await sign_in(client)
            reached, release = asyncio.Event(), asyncio.Event()
            original = UsageComparisonRepository.read

            async def hold(repository, *args, **kwargs):
                result = await original(repository, *args, **kwargs)
                reached.set()
                await release.wait()
                return result

            monkeypatch.setattr(UsageComparisonRepository, "read", hold)
            start = datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=2)
            task = asyncio.create_task(client.get(ENDPOINT, params=parameters(start)))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    await sign_out(client)
                    release.set()
                    response = await task
                assert response.status_code == 401 and "prior_hours" not in response.text
                assert app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
