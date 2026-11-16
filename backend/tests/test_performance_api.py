"""Private timing diagnosis through real sessions, migrated storage and application wiring."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from app.operations.records import Actor, StepRecord, TraceOutcome
from app.operations.trace_store import TraceRepository
from app.performance.diagnosis import PerformanceDiagnoser
from app.performance.repository import PerformanceRepository
from app.storage.schema import traces
from tests.operations_support import (
    COOKIE,
    MAP,
    PORTAL,
    FakePortal,
    browser,
    console,
    route_outbound,
    sign_in,
    sign_out,
)

ALICE = Actor.of(PORTAL, "alice")
SELECTED = "a" * 32
PRIVATE = "private-performance-sentinel"


@pytest.fixture
def portal(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


async def seed(
    session,
    number,
    start,
    *,
    actor=ALICE,
    operation="content.detail",
    status="succeeded",
    duration=1000,
    finish=None,
    steps=(),
    omitted=0,
):
    repository = TraceRepository()
    identifier = number if isinstance(number, str) else f"{number:032x}"
    await repository.start(session, identifier, actor, operation, start)
    await repository.add_steps(session, identifier, list(steps))
    if status != "running":
        assert await repository.finish(
            session,
            identifier,
            TraceOutcome(status, PRIVATE, duration_ms=duration),
            finish or start + timedelta(seconds=1),
            omitted,
        )
    return identifier


async def persisted_ids(app):
    async with app.state.operations.database.transaction() as session:
        return list((await session.execute(select(traces.c.id))).scalars())


def test_real_recorded_operation_is_diagnosed_without_http_trace_writes_or_private_text(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(f"/api/content/{MAP}")
            identifier = response.headers["x-console-trace-id"]
            calls = len(portal.calls)
            before = await persisted_ids(app)
            async with app.state.operations.database.transaction() as session:
                await session.execute(update(traces).where(traces.c.id == identifier).values(summary=PRIVATE))
            diagnosis = await client.get(f"/api/performance/{identifier}")
            assert diagnosis.status_code == 200 and diagnosis.headers["cache-control"] == "no-store"
            body = diagnosis.json()
            assert body["trace_id"] == identifier and body["operation"] == "content.detail"
            assert [step["label"] for step in body["steps"]] == [
                "Read item metadata",
                "Read item configuration",
            ]
            assert all(step["http_status"] == 200 for step in body["steps"])
            assert body["baseline"]["availability"] == "insufficient_history"
            assert len(portal.calls) == calls and await persisted_ids(app) == before
            assert "x-console-trace-id" not in diagnosis.headers
            assert all(
                value not in diagnosis.text for value in (PRIVATE, PORTAL, "alice", MAP, "synthetic-token")
            )

    asyncio.run(run())


def test_unknown_foreign_portal_case_and_malformed_ids_have_one_private_404_before_related_reads(
    portal, monkeypatch
):
    async def forbidden(*args, **kwargs):
        pytest.fail("An unowned trace reached steps or baseline storage.")

    async def run():
        async with console() as app, browser(app) as client, browser(app) as capital:
            await sign_in(client)
            await sign_in(capital, "Alice")
            now = datetime.now(UTC) - timedelta(minutes=2)
            async with app.state.operations.database.transaction() as session:
                await seed(session, SELECTED, now)
                other_portal = await seed(
                    session, 2, now, actor=Actor.of("https://foreign.example/portal", "alice")
                )
                other_account = await seed(session, 3, now, actor=Actor.of(PORTAL, "bob"))
            monkeypatch.setattr(PerformanceRepository, "steps", forbidden)
            monkeypatch.setattr(PerformanceRepository, "baseline", forbidden)
            calls = len(portal.calls)
            responses = [
                await client.get(f"/api/performance/{identifier}")
                for identifier in ("f" * 32, other_portal, other_account, "A" * 32, PRIVATE)
            ]
            responses.append(await capital.get(f"/api/performance/{SELECTED}"))
            for response in responses:
                assert response.status_code == 404 and response.json() == {
                    "detail": "The requested record was not found.",
                    "code": "NOT_FOUND",
                }
            assert len(portal.calls) == calls
            async with browser(app) as anonymous:
                refused = await anonymous.get(f"/api/performance/{PRIVATE}")
                assert refused.status_code == 403 and refused.json()["code"] == "SIGN_IN_REQUIRED"

    asyncio.run(run())


def test_baseline_is_exact_private_prior_terminal_retained_history_with_large_integer_precision(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            start = datetime.now(UTC) - timedelta(minutes=1)
            large = 2**53 + 1
            async with app.state.operations.database.transaction() as session:
                await seed(session, SELECTED, start, duration=large + 10)
                expected = []
                for number, status in enumerate(
                    ("succeeded", "failed", "cancelled", "interrupted", "succeeded"), 1
                ):
                    expected.append(
                        await seed(
                            session,
                            number,
                            start - timedelta(minutes=number),
                            status=status,
                            duration=large + number,
                        )
                    )
                for number, changes in enumerate(
                    (
                        {"actor": Actor.of(PORTAL, "Alice")},
                        {"actor": Actor.of("https://foreign.example/portal", "alice")},
                        {"operation": "directory.users"},
                        {"status": "running"},
                        {"duration": None},
                        {"duration": -1},
                        {"duration": 1.5},
                        {"finish": start},
                        {"finish": start + timedelta(seconds=1)},
                    ),
                    10,
                ):
                    await seed(session, number, start - timedelta(minutes=5), **changes)
                await seed(session, 30, start - timedelta(days=31), duration=999999)
            result = await client.get(f"/api/performance/{SELECTED}")
            assert result.status_code == 200
            body = result.json()
            baseline = body["baseline"]
            assert baseline["sample_ids"] == expected
            assert baseline["sample_count"] == baseline["candidate_count"] == 5
            assert baseline["median_ms"] == str(large + 3) and baseline["p95_ms"] == str(large + 5)
            assert body["duration_ms"] == str(large + 10)
            assert any(finding["code"] == "above_history_p95" for finding in body["findings"])
            assert any("30 days" in note for note in body["limitations"])

    asyncio.run(run())


def test_candidate_and_step_reads_are_bounded_and_omission_keeps_gap_coverage_unknown(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            start = datetime.now(UTC) - timedelta(minutes=1)
            steps = [
                StepRecord(
                    id=f"{1000 + number:032x}",
                    number=number,
                    name=PRIVATE,
                    status="ok",
                    started_at=start,
                    finished_at=start + timedelta(seconds=1),
                    duration_ms=1000,
                    endpoint="sharing/rest/content/items/{itemId}",
                    message=PRIVATE,
                )
                for number in range(1, 601)
            ]
            async with app.state.operations.database.transaction() as session:
                await seed(session, SELECTED, start, steps=steps, omitted=7)
                for number in range(1, 211):
                    await seed(session, number, start - timedelta(seconds=500 - number), duration=number)
            response = await client.get(f"/api/performance/{SELECTED}")
            assert response.status_code == 200
            body = response.json()
            assert len(body["steps"]) == 500 and body["omitted_step_count"] == 107
            assert not body["recorded_steps_complete"] and body["wall_clock_gaps"] == []
            assert body["baseline"]["candidate_count"] == 200
            assert body["baseline"]["sample_ids"] == [f"{number:032x}" for number in range(210, 160, -1)]
            assert body["baseline"]["sample_count"] == 50 and PRIVATE not in response.text

    asyncio.run(run())


@pytest.mark.parametrize("duration", [None, 0])
def test_native_recorded_null_and_zero_durations_keep_http_fields_unset(portal, duration):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            start = datetime.now(UTC) - timedelta(minutes=1)
            finish = start if duration == 0 else start + timedelta(seconds=1)
            step = StepRecord(
                id="b" * 32,
                number=1,
                name=PRIVATE,
                status="ok",
                started_at=start,
                finished_at=finish,
                duration_ms=duration,
            )
            async with app.state.operations.database.transaction() as session:
                await seed(session, SELECTED, start, duration=duration, finish=finish, steps=(step,))
            response = await client.get(f"/api/performance/{SELECTED}")
            assert response.status_code == 200
            body = response.json()
            expected = None if duration is None else "0"
            assert body["duration_ms"] == expected
            assert body["steps"][0]["duration_ms"] == expected
            assert body["steps"][0]["http_status"] is None
            assert body["steps"][0]["arcgis_code"] is None
            assert PRIVATE not in response.text

    asyncio.run(run())


@pytest.mark.parametrize("retention_days", [1, 30])
def test_unpruned_expired_finished_traces_are_not_read_as_current_history(portal, retention_days):
    async def run():
        async with console(trace_retention_days=retention_days) as app, browser(app) as client:
            await sign_in(client)
            start = datetime.now(UTC) - timedelta(days=retention_days, minutes=1)
            async with app.state.operations.database.transaction() as session:
                await seed(session, SELECTED, start)
            assert SELECTED in await persisted_ids(app)
            response = await client.get(f"/api/performance/{SELECTED}")
            assert response.status_code == 404 and response.json()["code"] == "NOT_FOUND"

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["owned", "steps", "baseline"])
def test_signout_between_real_storage_reads_withholds_result(portal, monkeypatch, stage):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            async with app.state.operations.database.transaction() as session:
                await seed(session, SELECTED, datetime.now(UTC) - timedelta(minutes=1))
            owner = TraceRepository if stage == "owned" else PerformanceRepository
            original = getattr(owner, stage)
            reached = False

            async def revoke_after_read(repository, *args, **kwargs):
                nonlocal reached
                result = await original(repository, *args, **kwargs)
                reached = True
                await sign_out(client)
                return result

            monkeypatch.setattr(owner, stage, revoke_after_read)
            response = await client.get(f"/api/performance/{SELECTED}")
            assert reached and response.status_code == 401 and response.json()["code"] == "SESSION_EXPIRED"
            assert "baseline" not in response.text and SELECTED not in response.text

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["open", "diagnose", "commit"])
def test_actual_idle_expiry_around_transaction_and_projection_withholds_result(portal, monkeypatch, stage):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            database = app.state.operations.database
            async with database.transaction() as session:
                await seed(session, SELECTED, datetime.now(UTC) - timedelta(minutes=1))
            store = app.state.auth_service._store
            record = store.find(client.cookies[COOKIE])
            reached = False

            def expire():
                nonlocal reached
                reached = True
                monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS)

            if stage == "diagnose":
                original = PerformanceDiagnoser.diagnose

                def expire_after_projection(diagnoser, *args, **kwargs):
                    result = original(diagnoser, *args, **kwargs)
                    expire()
                    return result

                monkeypatch.setattr(PerformanceDiagnoser, "diagnose", expire_after_projection)
            else:
                original = database.transaction

                @asynccontextmanager
                async def expire_at_transaction_boundary():
                    async with original() as session:
                        if stage == "open":
                            expire()
                        yield session
                    if stage == "commit":
                        expire()

                monkeypatch.setattr(database, "transaction", expire_at_transaction_boundary)
            response = await client.get(f"/api/performance/{SELECTED}")
            assert reached and response.status_code == 401 and response.json()["code"] == "SESSION_EXPIRED"
            assert "baseline" not in response.text and SELECTED not in response.text

    asyncio.run(run())


def test_performance_reads_do_not_extend_session_idle_deadline(portal, monkeypatch):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            async with app.state.operations.database.transaction() as session:
                await seed(session, SELECTED, datetime.now(UTC) - timedelta(minutes=1))
            store = app.state.auth_service._store
            record = store.find(client.cookies[COOKIE])
            last_seen = record.last_seen
            for elapsed in (100, 500, store.IDLE_SECONDS):
                monkeypatch.setattr(store, "_clock", lambda elapsed=elapsed: last_seen + elapsed)
                response = await client.get(f"/api/performance/{SELECTED}")
                assert response.status_code == (401 if elapsed == store.IDLE_SECONDS else 200)
                assert record.last_seen == last_seen

    asyncio.run(run())
