"""Saved capture discovery through real sessions and migrated owner-private storage."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.operations.records import Actor
from app.performance.cohort_storage import COHORT_OPERATION
from app.storage.schema import jobs, performance_probe_results, trace_steps, traces
from app.storage.schema import service_query_cohort_attempts as attempts
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, console, sign_in
from tests.test_performance_service_api import MAP
from tests.test_performance_service_api import peer as peer
from tests.test_service_lifecycle_api import assert_private, lifecycle_console, native_lifecycle

HISTORY = "/api/performance/cohort-probes/history"
RUN = "/api/performance/cohort-probes/run"
READ = "/api/performance/cohort-probes/"
START = datetime(2026, 10, 18, 10, tzinfo=UTC)
CHECKED = START + timedelta(hours=1, minutes=1)
ALICE = Actor.of(PORTAL, "alice")


def parameters(start=START):
    return {"hour_start": start.isoformat()}


def history_clock(app, start=START):
    clock = ManualClock(start)
    app.state.operations.cohorts._clock = clock
    app.state.operations.traces._clock = clock
    return clock


async def counts(app):
    async with app.state.operations.database.transaction() as sql:
        return tuple(
            [
                await sql.scalar(select(func.count()).select_from(table))
                for table in (traces, trace_steps, attempts, performance_probe_results, jobs)
            ]
        )


async def reserve(app, clock, actor=ALICE, *, probe="retired-probe", source="retired-source"):
    """A genuine recorded reservation whose missing query does not imply a failed operation."""
    operations = app.state.operations
    async with operations.traces.record_request(actor, COHORT_OPERATION) as recorder:
        receipt = await operations.cohorts.begin(actor, recorder.trace_id, probe, source)
        clock.advance(0.1)
    clock.advance(0.1)
    return recorder.trace_id, receipt.started_at


def assert_header(response, start=START, retention=30):
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {
        "version",
        "hour_start",
        "hour_end",
        "checked_at",
        "retention_days",
        "items",
        "truncated",
        "unverified_records",
        "time_basis",
        "query_evidence",
        "target_association",
        "coverage",
    }
    assert body["version"] == "service-query-observed-v1"
    assert datetime.fromisoformat(body["hour_start"]) == start
    assert datetime.fromisoformat(body["hour_end"]) == start + timedelta(hours=1)
    assert body["retention_days"] == retention
    assert body["time_basis"] == "console_capture_started_at"
    assert body["query_evidence"] == "not_evaluated"
    assert body["target_association"] == body["coverage"] == "not_established"
    assert not body["truncated"] and not body["unverified_records"]
    assert "x-console-trace-id" not in response.headers
    assert_private(response)
    for item in body["items"]:
        assert set(item) == {"trace_id", "probe", "source", "started_at", "finished_at", "status"}
    return body


def test_empty_static_history_route_records_no_activity_and_needs_no_native_configuration(peer):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            history_clock(app, CHECKED)
            record = app.state.auth_service._store.find(client.cookies[COOKIE])
            last_seen = record.last_seen
            before, contacts = await counts(app), len(peer.calls)
            response = await client.get(HISTORY, params=parameters())
            body = assert_header(response)
            assert body["items"] == []
            assert await counts(app) == before == (0, 0, 0, 0, 0)
            assert len(peer.calls) == contacts and record.last_seen == last_seen

    asyncio.run(run())


def test_index_discovers_real_saved_capture_after_alias_retirement_and_one_explicit_get_reopens_it(peer):
    native_lifecycle(peer)

    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            capture = await client.get(RUN, params={"probe": MAP["key"]})
            assert capture.status_code == 200, capture.text
            trace_id = capture.headers["x-console-trace-id"]
            async with env.app.state.operations.database.transaction() as sql:
                reserved = (
                    await sql.execute(select(attempts.c.started_at).where(attempts.c.trace_id == trace_id))
                ).scalar_one()
            start = reserved.replace(minute=0, second=0, microsecond=0)
            history_clock(env.app, start + timedelta(hours=1, minutes=1))
            env.settings.service_probes = []
            env.settings.inventory_targets = []
            before, contacts = await counts(env.app), len(peer.calls)
            indexed = await client.get(HISTORY, params=parameters(start))
            body = assert_header(indexed, start)
            assert len(body["items"]) == 1
            item = body["items"][0]
            assert item["trace_id"] == trace_id and item["status"] == "succeeded"
            assert item["probe"] == MAP["key"] and item["source"] == MAP["source"]
            assert datetime.fromisoformat(item["started_at"]) == reserved
            assert datetime.fromisoformat(item["finished_at"]) >= reserved
            assert len(peer.calls) == contacts and await counts(env.app) == before
            reopened = await client.get(READ + item["trace_id"])
            assert reopened.status_code == 200, reopened.text
            assert reopened.json()["query"] == capture.json()["query"]
            assert reopened.json()["trace_id"] == trace_id
            assert len(peer.calls) == contacts and await counts(env.app) == before
            assert_private(reopened)

    asyncio.run(run())


def test_index_requires_both_owned_rows_exact_account_portal_operation_and_version(peer):
    async def run():
        async with console() as app, browser(app) as alice, browser(app) as case_distinct:
            await sign_in(alice)
            await sign_in(case_distinct, "Alice")
            clock = history_clock(app)
            owned, _ = await reserve(app, clock)
            case_id, _ = await reserve(app, clock, Actor.of(PORTAL, "Alice"))
            await reserve(app, clock, Actor.of(PORTAL, "bob"))
            await reserve(app, clock, Actor.of("https://other.example/portal", "alice"))
            corrupted = []
            for _ in range(4):
                identifier, _ = await reserve(app, clock)
                corrupted.append(identifier)
            async with app.state.operations.database.transaction() as sql:
                await sql.execute(
                    update(attempts).where(attempts.c.trace_id == corrupted[0]).values(actor="bob")
                )
                await sql.execute(update(traces).where(traces.c.id == corrupted[1]).values(actor="bob"))
                await sql.execute(
                    update(attempts).where(attempts.c.trace_id == corrupted[2]).values(version="other-v1")
                )
                await sql.execute(
                    update(traces).where(traces.c.id == corrupted[3]).values(operation="health.overview")
                )
            clock.advance((CHECKED - clock.now()).total_seconds())
            before, contacts = await counts(app), len(peer.calls)
            response = await alice.get(HISTORY, params=parameters())
            assert [item["trace_id"] for item in assert_header(response)["items"]] == [owned]
            response = await case_distinct.get(HISTORY, params=parameters())
            assert [item["trace_id"] for item in assert_header(response)["items"]] == [case_id]
            assert await counts(app) == before and len(peer.calls) == contacts

    asyncio.run(run())


def test_selected_hour_is_half_open_by_reservation_and_running_rows_are_not_query_outcomes(peer):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            clock = history_clock(app, START - timedelta(microseconds=1))
            before, _ = await reserve(app, clock)
            first, _ = await reserve(app, clock)
            operations = app.state.operations
            pending = operations.traces.record_request(ALICE, COHORT_OPERATION)
            recorder = await pending.__aenter__()
            receipt = await operations.cohorts.begin(ALICE, recorder.trace_id, "pending", "retired-source")
            try:
                clock.advance((START + timedelta(hours=1) - clock.now()).total_seconds())
                next_hour, _ = await reserve(app, clock, probe="other-probe")
                clock.advance((CHECKED - clock.now()).total_seconds())
                response = await client.get(HISTORY, params=parameters())
                items = assert_header(response)["items"]
                assert [item["trace_id"] for item in items] == [first, recorder.trace_id]
                assert before not in response.text and next_hour not in response.text
                assert items[0]["status"] == "succeeded"
                assert items[1]["status"] == "running" and items[1]["finished_at"] is None
                assert datetime.fromisoformat(items[1]["started_at"]) == receipt.started_at
            finally:
                await pending.__aexit__(None, None, None)

    asyncio.run(run())


@pytest.mark.parametrize(
    "selection",
    [
        [],
        [("hour_start", START.isoformat()), ("hour_start", START.isoformat())],
        [("hour_start", START.isoformat()), ("probe", "retired-probe")],
        [("hour_start", START.isoformat()), ("source", "retired-source")],
        {"hour_start": "2026-10-18T10:00:00"},
        {"hour_start": "2026-10-18T10:00:00.0000001Z"},
        {"hour_start": "2026-10-18T12:00:00+02:00"},
        {"hour_start": "2026-10-18T10:01:00Z"},
        {"hour_start": "2026-10-18T11:00:00Z"},
        {"hour_start": "2026-10-18T12:00:00Z"},
        {"hour_start": "2026-09-01T10:00:00Z"},
        {"hour_start": "1729256400000"},
    ],
)
def test_invalid_history_selectors_fail_before_native_work_or_trace_creation(peer, selection):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            history_clock(app, CHECKED)
            contacts = len(peer.calls)
            response = await client.get(HISTORY, params=selection)
            assert response.status_code == 422, response.text
            assert response.json()["code"] == "INVALID_INPUT" and "items" not in response.json()
            assert await counts(app) == (0, 0, 0, 0, 0) and len(peer.calls) == contacts
            assert_private(response)

    asyncio.run(run())


@pytest.mark.parametrize("state", ["anonymous", "forged", "expired"])
def test_history_requires_a_current_signed_in_reader_before_disclosing_empty_or_existing_rows(
    peer, monkeypatch, state
):
    async def run():
        async with (
            console() as app,
            browser(app, "forged-history-cookie" if state == "forged" else None) as client,
        ):
            clock = history_clock(app)
            await reserve(app, clock)
            clock.advance((CHECKED - clock.now()).total_seconds())
            if state == "expired":
                await sign_in(client)
                store = app.state.auth_service._store
                record = store.find(client.cookies[COOKIE])
                monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS)
            before, contacts = await counts(app), len(peer.calls)
            response = await client.get(HISTORY, params=parameters())
            assert response.status_code == (403 if state == "anonymous" else 401), response.text
            assert "items" not in response.json()
            assert await counts(app) == before and len(peer.calls) == contacts
            assert_private(response)

    asyncio.run(run())


@pytest.mark.parametrize("retention", [3, 365])
def test_configured_trace_retention_bounds_history_without_native_fallback(peer, retention):
    async def run():
        async with console(trace_retention_days=retention) as app, browser(app) as client:
            await sign_in(client)
            history_clock(app, CHECKED)
            contacts = len(peer.calls)
            response = await client.get(HISTORY, params=parameters())
            assert_header(response, retention=min(retention, 30))
            excluded = START - timedelta(days=min(retention, 30))
            response = await client.get(HISTORY, params=parameters(excluded))
            assert response.status_code == 422 and "items" not in response.json(), response.text
            assert len(peer.calls) == contacts and await counts(app) == (0, 0, 0, 0, 0)

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["expire", "cancel", "retire"])
def test_session_cancellation_and_retired_configuration_are_checked_after_real_index_sql(
    peer, monkeypatch, ending
):
    async def run():
        async with lifecycle_console() as env, browser(env.app) as client:
            await sign_in(client)
            clock = history_clock(env.app)
            trace_id, _ = await reserve(env.app, clock)
            clock.advance((CHECKED - clock.now()).total_seconds())
            before, contacts = await counts(env.app), len(peer.calls)
            reached, release = asyncio.Event(), asyncio.Event()
            original = AsyncSession.execute

            async def hold(session, statement, *args, **kwargs):
                result = await original(session, statement, *args, **kwargs)
                if "JOIN traces ON traces.id = service_query_cohort_attempts.trace_id" in str(statement):
                    reached.set()
                    await release.wait()
                return result

            monkeypatch.setattr(AsyncSession, "execute", hold)
            task = asyncio.create_task(client.get(HISTORY, params=parameters()))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                    if ending == "cancel":
                        task.cancel()
                        with pytest.raises(asyncio.CancelledError):
                            await task
                    else:
                        if ending == "expire":
                            store = env.app.state.auth_service._store
                            store.expire(store.find(client.cookies[COOKIE]).key)
                        else:
                            env.settings.service_probes = []
                            env.settings.inventory_targets = []
                        release.set()
                        response = await task
                        if ending == "expire":
                            assert response.status_code == 401 and "items" not in response.json(), (
                                response.text
                            )
                            assert_private(response)
                        else:
                            assert [item["trace_id"] for item in assert_header(response)["items"]] == [
                                trace_id
                            ]
                assert len(peer.calls) == contacts and await counts(env.app) == before
                assert env.app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
