"""Optional verification on a disposable local PostgreSQL database, never the app database.

The owning test harness creates a fresh pca_ops_check_<uuid> database and runtime role.
Ordinary tests skip this module; explicitly supplied test URLs must name that isolated
loopback fixture. Only the outbound HTTP boundary and external clock are synthetic.
"""

import asyncio
import os
import re
from datetime import timedelta

import httpx
import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import func, select, text

from app.clients.sharing import SharingClient
from app.inventory.models import InventoryReport
from app.inventory.snapshots import SnapshotRepository, SnapshotService
from app.operations.job_store import JobRepository
from app.operations.models import ScheduleRequest
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.operations.runtime import operations_runtime
from app.operations.trace_store import TraceRepository
from app.operations.traces import JobTrace
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import inventory_snapshots, jobs, metadata, traces
from tests.operations_support import (
    MAP,
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    ok,
    route_outbound,
    settings,
    settle,
    sign_in,
    sign_out,
)
from tests.test_inventory import SENTINEL, SERVER, EnterprisePortal

ALICE = Actor.of(PORTAL, "alice")
HEALTH = "portaladmin/healthCheck"


def owned_location(variable: str) -> DatabaseLocation:
    raw = os.environ.get(variable)
    if not raw:
        pytest.skip("Disposable PostgreSQL verification was not configured.")
    location = DatabaseLocation.parse(raw)
    if (
        os.environ.get("CONSOLE_TEST_POSTGRES_OWNED") != "1"
        or location.engine != "postgresql"
        or location.url.host != "127.0.0.1"
        or not re.fullmatch(r"pca_ops_check_[0-9a-f]{32}", location.url.database or "")
    ):
        pytest.fail("PostgreSQL verification requires an explicitly owned loopback test database.")
    return location


@pytest.fixture
def pg():
    location = owned_location("CONSOLE_TEST_POSTGRES_URL")

    async def prepare():
        database = Database(location)
        assert await database.open(), "The disposable PostgreSQL schema could not be migrated."
        async with database.transaction() as session:
            # Only the exact, explicitly owned test database accepted above is reset.
            for name in (
                "trace_steps",
                "traces",
                "jobs",
                "schedules",
                "retention_runs",
                "inventory_snapshots",
            ):
                await session.execute(text(f"DELETE FROM {name}"))
        await database.close()

    asyncio.run(prepare())
    return location


def configured(location, **values):
    return settings(
        database_url=location.url.render_as_string(hide_password=False),
        database_migrate_on_start=False,
        worker_enabled=False,
        **values,
    )


def runtime(location, http, **values):
    return operations_runtime(configured(location), http, asyncio.Semaphore(4), **values)


def test_postgresql_migration_matches_schema_and_runs_without_runtime_ddl(pg):
    restricted = owned_location("CONSOLE_TEST_POSTGRES_RUNTIME_URL")

    async def run():
        admin = Database(pg, migrate_on_start=False)
        assert await admin.open()
        async with admin._engine.connect() as connection:
            drift = await connection.run_sync(
                lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
            )
        await admin.close()
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(FakePortal())) as http,
            runtime(restricted, http) as operations,
        ):
            status = await operations.database.status()
            job = await operations.jobs.create(ALICE, "portal_health")
            await operations.worker.pump()
            await settle(operations.worker)
            stored = (await operations.jobs.page(ALICE, 1, 20)).jobs[0]
            async with operations.database.transaction() as session:
                permissions = (
                    await session.execute(
                        text("SELECT has_schema_privilege(current_user, 'public', 'CREATE')")
                    )
                ).scalar_one()
        return drift, status, job, stored, permissions

    drift, status, job, stored, can_create = asyncio.run(run())
    assert drift == [] and status.available and status.engine == "postgresql"
    assert can_create is False
    assert stored.id == job.id and stored.status == "succeeded"
    assert stored.result.status == "healthy"


def test_postgresql_real_api_traces_survive_restart_and_isolate_case_sensitive_actors(pg, monkeypatch):
    portal = FakePortal()
    route_outbound(monkeypatch, portal)
    url = pg.url.render_as_string(hide_password=False)

    async def first_process():
        async with console(database_url=url, worker_enabled=False) as app, browser(app) as client:
            await sign_in(client, "Alice")
            success = await client.get(f"/api/content/{MAP}")
            trace_id = success.headers["x-console-trace-id"]
            portal.overrides[f"sharing/rest/content/items/{MAP}"] = lambda request: ok(
                {"error": {"code": 500, "message": "private-postgres-error-sentinel"}}
            )
            failure = await client.get(f"/api/content/{MAP}")
            failed = await client.get(f"/api/traces/{failure.headers['x-console-trace-id']}")
            return trace_id, failed.json()

    async def second_process(trace_id):
        async with console(database_url=url, worker_enabled=False) as app:
            async with browser(app) as same, browser(app) as other:
                await sign_in(same, "Alice")
                await sign_in(other, "alice")
                restored = await same.get(f"/api/traces/{trace_id}")
                hidden = await other.get(f"/api/traces/{trace_id}")
                empty = await other.get("/api/traces")
                return restored, hidden, empty

    trace_id, failed = asyncio.run(first_process())
    restored, hidden, empty = asyncio.run(second_process(trace_id))
    assert restored.json()["trace"]["status"] == "succeeded"
    assert restored.json()["trace"]["step_count"] == 2
    assert hidden.status_code == 404 and empty.json()["total"] == 0
    assert failed["trace"]["status"] == "failed"
    assert (failed["steps"][0]["http_status"], failed["steps"][0]["arcgis_code"]) == (200, 500)
    assert "private-postgres-error-sentinel" not in str(failed)


def test_postgresql_gate_limits_admission_and_competing_workers_claim_once(pg):
    portal = FakePortal()
    clock = ManualClock()

    async def attempt(operation):
        try:
            return await operation
        except OperationsError as refused:
            return refused.code

    async def run():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http,
            runtime(pg, http, clock=clock) as one,
            runtime(pg, http, clock=clock) as two,
        ):
            services = (one, two)
            outcomes = await asyncio.gather(
                *(attempt(services[n % 2].jobs.create(ALICE, "portal_health")) for n in range(12))
            )
            created = [result for result in outcomes if not isinstance(result, str)]
            assert len(created) == 3 and outcomes.count("JOB_LIMIT") == 9
            cancelled = await two.jobs.cancel(ALICE, created[0].id)
            retried = await one.jobs.retry(ALICE, cancelled.id)
            assert cancelled.status == "cancelled" and retried.id != cancelled.id and retried.attempt == 2
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            results = (await one.jobs.page(ALICE, 1, 20)).jobs
            async with one.database.transaction() as session:
                recorded = (await session.execute(select(traces.c.job_id))).scalars().all()
            return results, recorded

    results, recorded = asyncio.run(run())
    assert sorted(job.status for job in results) == ["cancelled", "succeeded", "succeeded", "succeeded"]
    assert len(recorded) == len(set(recorded)) == 3
    assert len(portal.sent(HEALTH)) == len(portal.sent("sharing/rest/info")) == 3


def test_postgresql_due_schedule_and_expired_lease_recover_once_across_workers(pg):
    portal = FakePortal()
    clock = ManualClock()

    async def run():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http,
            runtime(pg, http, clock=clock) as one,
            runtime(pg, http, clock=clock) as two,
        ):
            scheduled = await one.schedules.create(
                ALICE, ScheduleRequest(kind="portal_health", interval_seconds=60, enabled=True)
            )
            crashed = await one.jobs.create(ALICE, "portal_health")
            trace_id = new_id()
            async with one.database.transaction() as session:
                await JobRepository().claim(
                    session, crashed.id, "d" * 32, clock.now(), clock.now() + timedelta(seconds=30)
                )
                await TraceRepository().start(
                    session, trace_id, ALICE, "jobs.portal_health", clock.now(), job_id=crashed.id
                )
                await JobRepository().attach_trace(session, crashed.id, trace_id)
            trace = JobTrace(one.database, TraceRepository(), trace_id, clock)
            steps = await trace.plan([("Portal health endpoint", "GET", HEALTH)])
            await trace.start(steps[0])
            clock.advance(61)
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            recovered = (await one.jobs.page(ALICE, 1, 20)).jobs
            interrupted = await one.traces.detail(ALICE, trace_id)
            async with one.database.transaction() as session:
                late = await JobRepository().finish(
                    session, crashed.id, "d" * 32, "succeeded", clock.now(), "Late.", None, None
                )
                scheduled_ids = (
                    (await session.execute(select(jobs.c.id).where(jobs.c.schedule_id == scheduled.id)))
                    .scalars()
                    .all()
                )
            return recovered, interrupted, late, scheduled_ids

    recovered, interrupted, late, scheduled_ids = asyncio.run(run())
    assert sorted(job.status for job in recovered) == ["interrupted", "succeeded", "succeeded"]
    assert len(scheduled_ids) == 1 and late is False
    assert interrupted.trace.status == interrupted.steps[0].status == "interrupted"
    assert len(portal.sent(HEALTH)) == 2


def test_postgresql_parallel_requests_preserve_every_durable_step_and_count(pg):
    portal = FakePortal()

    async def run():
        release = asyncio.Event()

        async def held(request):
            await release.wait()
            return portal.default(request)

        portal.overrides[f"sharing/rest/content/items/{MAP}"] = held
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http,
            runtime(pg, http) as operations,
        ):
            async with operations.traces.record_request(ALICE, "dependencies.inspect") as recorder:
                client = SharingClient(http, PORTAL, observer=recorder, gate=asyncio.Semaphore(4))

                async def reads():
                    await asyncio.gather(*(client.item(MAP) for _ in range(32)))

                pending = asyncio.create_task(reads())
                try:
                    async with asyncio.timeout(5):
                        while True:
                            progress = await operations.traces.detail(ALICE, recorder.trace_id)
                            if len(progress.steps) == 32:
                                break
                            await asyncio.sleep(0.01)
                    # All 32 insert transactions have committed. Re-read after that
                    # barrier so a poll spanning different READ COMMITTED snapshots
                    # cannot itself account for the mismatched count.
                    progress = await operations.traces.detail(ALICE, recorder.trace_id)
                    assert progress.trace.step_count == 32
                    assert {step.status for step in progress.steps} == {"running"}
                finally:
                    release.set()
                    await pending
            return await operations.traces.detail(ALICE, recorder.trace_id)

    detail = asyncio.run(run())
    assert detail.trace.status == "succeeded"
    assert detail.trace.step_count == len(detail.steps) == 32
    assert [step.number for step in detail.steps] == list(range(1, 33))
    assert {step.status for step in detail.steps} == {"ok"}


@pytest.mark.parametrize("late_snapshot", [False, True])
def test_postgresql_recovery_respects_committed_cancellation_even_after_expired_snapshot(pg, late_snapshot):
    portal = FakePortal()
    clock = ManualClock()

    async def run():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http,
            runtime(pg, http, clock=clock) as operations,
        ):
            job = await operations.jobs.create(ALICE, "portal_health")
            async with operations.database.transaction() as session:
                await JobRepository().claim(
                    session, job.id, "d" * 32, clock.now(), clock.now() + timedelta(seconds=30)
                )
            clock.advance(31)
            if late_snapshot:
                # The recovery worker selects the expired snapshot before taking
                # admission. Hold that real database lock, then commit cancellation
                # through the production service while recovery waits. No repository
                # is mocked and no worker task has yet contacted the synthetic Portal.
                async with operations.database.transaction() as held:
                    await held.execute(text("SELECT name FROM admission_gates FOR UPDATE"))
                    pending = asyncio.create_task(operations.worker.pump())
                    async with asyncio.timeout(5):
                        while True:
                            async with operations.database.transaction() as probe:
                                waiting = (
                                    await probe.execute(
                                        text(
                                            "SELECT count(*) FROM pg_stat_activity "
                                            "WHERE datname = current_database() "
                                            "AND pid <> pg_backend_pid() AND wait_event_type = 'Lock' "
                                            "AND query LIKE '%admission_gates%'"
                                        )
                                    )
                                ).scalar_one()
                            if waiting:
                                break
                            await asyncio.sleep(0.01)
                    requested = await operations.jobs.cancel(ALICE, job.id)
                    assert requested.cancel_requested and requested.status == "running"
                await pending
            else:
                await operations.jobs.cancel(ALICE, job.id)
                await operations.worker.pump()
            await settle(operations.worker)
            return (await operations.jobs.page(ALICE, 1, 20)).jobs, job.id

    history, original_id = asyncio.run(run())
    assert len(history) == 1 and history[0].id == original_id
    assert history[0].status == "interrupted" and history[0].cancel_requested
    assert portal.sent(HEALTH) == [] and portal.sent("sharing/rest/info") == []


def test_postgresql_signout_during_final_record_write_withholds_private_response(pg, monkeypatch):
    portal = FakePortal()
    route_outbound(monkeypatch, portal)
    # A real PostgreSQL trigger holds only the final trace-state write, after
    # both HTTP spans have completed. No repository or session method is mocked.
    gate = 1873041

    async def run():
        async with (
            console(database_url=pg.url.render_as_string(hide_password=False), worker_enabled=False) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            database = app.state.operations.database
            async with database.transaction() as session:
                await session.execute(
                    text(
                        f"CREATE FUNCTION fixture_finish_gate() RETURNS trigger LANGUAGE plpgsql AS $$ "
                        f"BEGIN PERFORM pg_advisory_xact_lock({gate}); RETURN NEW; END; $$"
                    )
                )
                await session.execute(
                    text(
                        "CREATE TRIGGER fixture_finish_gate BEFORE UPDATE ON traces FOR EACH ROW "
                        "WHEN (OLD.status = 'running' AND NEW.status <> 'running') "
                        "EXECUTE FUNCTION fixture_finish_gate()"
                    )
                )
            try:
                async with database.transaction() as held:
                    await held.execute(text(f"SELECT pg_advisory_xact_lock({gate})"))
                    pending = asyncio.create_task(client.get(f"/api/content/{MAP}"))
                    async with asyncio.timeout(5):
                        while True:
                            async with database.transaction() as probe:
                                waiting = (
                                    await probe.execute(
                                        text(
                                            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' "
                                            f"AND objid = {gate} AND NOT granted"
                                        )
                                    )
                                ).scalar_one()
                            if waiting:
                                break
                            await asyncio.sleep(0.01)
                    assert not pending.done()
                    await sign_out(client)
                response = await pending
                assert response.status_code == 401
                assert response.json()["code"] == "SESSION_EXPIRED"
                assert "Item b" not in response.text
            finally:
                async with database.transaction() as session:
                    await session.execute(text("DROP TRIGGER fixture_finish_gate ON traces"))
                    await session.execute(text("DROP FUNCTION fixture_finish_gate()"))

    asyncio.run(run())


def test_postgresql_inventory_api_survives_restart_with_private_projected_evidence(pg, monkeypatch):
    portal = EnterprisePortal()
    route_outbound(monkeypatch, portal)
    url = pg.url.render_as_string(hide_password=False)

    async def first_process():
        async with (
            console(database_url=url, worker_enabled=False, inventory_targets=[SERVER]) as app,
            browser(app) as client,
        ):
            await sign_in(client)
            response = await client.get("/api/inventory")
            assert response.status_code == 200
            saved = response.json()
            async with app.state.operations.database.transaction() as session:
                payloads = (await session.execute(select(inventory_snapshots.c.report))).scalars().all()
            for secret in (SENTINEL, "synthetic-token-alice", "synthetic-server-token"):
                assert secret not in response.text and secret not in str(payloads)
            return saved

    async def second_process(saved):
        async with console(database_url=url, worker_enabled=False) as app:
            async with browser(app) as owner, browser(app) as other:
                await sign_in(owner)
                await sign_in(other, "Alice")
                restored = await owner.get("/api/inventory/latest")
                assert restored.json() == saved
                assert (await other.get("/api/inventory/latest")).json() is None
                await sign_out(owner)
                assert (await owner.get("/api/inventory/latest")).status_code == 403

    saved = asyncio.run(first_process())
    assert {r["name"] for r in saved["resources"] if r["category"] == "services"} == {"Roads", "Parcels"}
    asyncio.run(second_process(saved))


def test_postgresql_parallel_inventory_writers_enforce_private_caps_and_idle_expiry_without_ddl(pg):
    restricted = owned_location("CONSOLE_TEST_POSTGRES_RUNTIME_URL")
    clock = ManualClock()
    actors = (ALICE, Actor.of(PORTAL, "Alice"))

    def report(actor, checked_at):
        return InventoryReport(
            actor=actor.username,
            portal_url=actor.portal,
            checked_at=checked_at,
            duration_ms=0,
            resources=[],
            catalogs=[],
            limited=False,
            request_count=0,
            scope="Disposable PostgreSQL storage fixture",
            limitations=[],
        )

    async def run():
        async with (
            httpx.AsyncClient(transport=httpx.MockTransport(FakePortal())) as http,
            runtime(restricted, http, clock=clock) as one,
            runtime(restricted, http, clock=clock) as two,
        ):
            stores = tuple(SnapshotService(ops.database, clock=clock) for ops in (one, two))
            await asyncio.gather(
                *(
                    stores[n % 2].save(
                        actors[n % 2], report(actors[n % 2], clock.now() + timedelta(seconds=n))
                    )
                    for n in range(50)
                )
            )
            async with one.database.transaction() as session:
                counts = [
                    await session.scalar(
                        select(func.count())
                        .select_from(inventory_snapshots)
                        .where(SnapshotRepository.owner(actor))
                    )
                    for actor in actors
                ]
            assert counts == [20, 20]
            assert (await stores[0].latest(actors[0])).actor == "alice"
            assert (await stores[1].latest(actors[1])).actor == "Alice"
            clock.advance(31 * 86400)
            assert await stores[0].latest(actors[0]) is None
            await one.worker.pump()
            async with one.database.transaction() as session:
                assert await session.scalar(select(func.count()).select_from(inventory_snapshots)) == 0

    asyncio.run(run())
