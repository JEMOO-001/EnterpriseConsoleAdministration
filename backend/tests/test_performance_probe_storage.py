"""Durable private probe evidence on migrated SQL with real application/session admission."""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import delete, func, insert, select, update

import app.performance.probe_storage as probe_storage
import app.performance.probes as probes
from app.operations.catalog import ErrorClass, Operation
from app.operations.policy import OperationsError
from app.operations.records import Actor, TraceOutcome
from app.operations.trace_store import TraceRepository
from app.performance.diagnosis import UNKNOWN_PHASE_LIMITATION
from app.performance.network_phases import NetworkPhaseObserver
from app.performance.probe_models import (
    PROBE_LABELS,
    PROBE_LIMITATIONS,
    PerformanceProbeResult,
)
from app.performance.probe_storage import MAX_PROBE_BYTES, ProbeStorage
from app.storage.database import Database, StorageUnavailable
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import (
    admission_gates,
    metadata,
    metric_collections,
    performance_probe_results,
    traces,
)
from tests.operations_support import (
    COOKIE,
    MAP,
    PORTAL,
    FakePortal,
    browser,
    console,
    ok,
    route_outbound,
    sign_in,
)

PRIVATE = "private-native-probe-callback-body-header-sentinel"
AT = datetime(2026, 10, 9, 10, 11, 12, 123456, tzinfo=UTC)
SELECTED = "a" * 32
LARGE = 2**53 + 1
PREFIXES = (
    "connection.connect_tcp",
    "connection.start_tls",
    "http11.send_request_headers",
    "http11.send_request_body",
    "http11.receive_response_headers",
    "http11.receive_response_body",
    "http11.response_closed",
)


class OpaqueInfo(dict):
    def get(self, key, default=None):
        pytest.fail("Callback information was inspected.")

    def items(self):
        pytest.fail("Callback information was copied.")

    def __repr__(self):
        pytest.fail("Callback information was represented.")


@pytest.fixture
def portal(monkeypatch):
    peer = FakePortal()

    async def information(request):
        callback = request.extensions["trace"]
        for prefix in PREFIXES:
            await callback(f"{prefix}.started", OpaqueInfo(request=PRIVATE, headers=PRIVATE))
            await callback(f"{prefix}.complete", OpaqueInfo(stream=PRIVATE, exception=PRIVATE))
        return ok({"currentVersion": "11.4", "private": PRIVATE})

    peer.overrides["sharing/rest"] = information
    peer.overrides["sharing/rest/search"] = lambda request: ok(
        {"total": 0, "start": 1, "num": 0, "nextStart": -1, "results": [], "private": PRIVATE}
    )
    route_outbound(monkeypatch, peer)
    return peer


async def sample(kind="portal-information"):
    collector = NetworkPhaseObserver(monotonic_ns=lambda: 0, wall_clock=lambda: AT)
    for prefix in PREFIXES:
        await collector.trace(f"{prefix}.started", OpaqueInfo(request=PRIVATE))
        await collector.trace(f"{prefix}.complete", OpaqueInfo(headers=PRIVATE))
    return PerformanceProbeResult(
        kind=kind,
        label=PROBE_LABELS[kind],
        status="completed",
        checked_at=AT,
        duration_ms="0",
        http_status=200,
        arcgis_code=None,
        error_class=None,
        network_phases=collector.finish(),
        limitations=list(PROBE_LIMITATIONS),
    )


async def running(
    app,
    identifier=SELECTED,
    *,
    actor=None,
    operation=Operation.PERFORMANCE_INFORMATION,
    terminal=None,
    start=None,
):
    actor = actor or Actor.of(PORTAL, "alice")
    start = start or datetime.now(UTC) - timedelta(minutes=1)
    async with app.state.operations.database.transaction() as session:
        repository = TraceRepository()
        await repository.start(session, identifier, actor, operation, start)
        if terminal:
            await repository.finish(
                session, identifier, TraceOutcome(terminal, "Fixed outcome.", duration_ms=0), start
            )
    return identifier


async def rows(app):
    async with app.state.operations.database.transaction() as session:
        return (await session.execute(select(performance_probe_results))).all()


def lease_for(app, client):
    return app.state.auth_service.resolve_read(client.cookies[COOKIE])


def end_session(app, client):
    store = app.state.auth_service._store
    store.replace(store.find(client.cookies[COOKIE]))


def test_actual_application_preserves_exact_native_phases_and_private_trace_link_after_reopen(
    portal, monkeypatch
):
    def native_observer():
        native = iter((0, 0, 0, LARGE * 1_000_000, *((LARGE * 1_000_000) for _ in range(10))))
        return NetworkPhaseObserver(monotonic_ns=lambda: next(native), wall_clock=lambda: AT)

    monkeypatch.setattr(probes, "NetworkPhaseObserver", native_observer)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/performance/probes/portal-information")
            assert response.status_code == 200
            identifier = response.headers["x-console-trace-id"]
            immediate = response.json()
            assert immediate["network_phases"]["status"] == "complete"
            assert [phase["duration_ms"] for phase in immediate["network_phases"]["phases"]] == [
                "0",
                str(LARGE),
                *(["0"] * 5),
            ]
            [row] = await rows(app)
            assert row.trace_id == identifier and len(row.payload.encode("utf-8")) <= MAX_PROBE_BYTES
            assert (
                PRIVATE not in row.payload
                and "synthetic-token" not in row.payload
                and PORTAL not in row.payload
            )
            before_calls = len(portal.calls)
            retained = await client.get(f"/api/performance/{identifier}")
            assert retained.status_code == 200 and retained.headers["cache-control"] == "no-store"
            assert retained.json()["probe"] == immediate
            assert UNKNOWN_PHASE_LIMITATION not in retained.json()["limitations"]
            assert any(
                "missing or incomplete phases remain unknown" in note
                for note in retained.json()["limitations"]
            )
            assert len(portal.calls) == before_calls
            detail = (await client.get(f"/api/traces/{identifier}")).json()
            assert detail["trace"]["step_count"] == 1 and len(detail["steps"]) == 1
        async with console() as reopened, browser(reopened) as client:
            await sign_in(client)
            calls = len(portal.calls)
            retained = await client.get(f"/api/performance/{identifier}")
            assert retained.status_code == 200 and retained.json()["probe"] == immediate
            assert len(portal.calls) == calls

    asyncio.run(run())


def test_unobserved_search_phases_are_retained_without_inventing_zero_and_passive_history_stays_passive(
    portal,
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/performance/probes/portal-search")
            identifier = response.headers["x-console-trace-id"]
            immediate = response.json()
            assert immediate["network_phases"]["phases"] == []
            assert len(immediate["network_phases"]["unobserved_phase_codes"]) == 7
            diagnosis = (await client.get(f"/api/performance/{identifier}")).json()
            assert diagnosis["probe"] == immediate
            ordinary = await client.get(f"/api/content/{MAP}")
            calls = len(portal.calls)
            count = len(await rows(app))
            retained = await client.get(f"/api/performance/{ordinary.headers['x-console-trace-id']}")
            assert retained.json()["probe"] is None
            assert UNKNOWN_PHASE_LIMITATION in retained.json()["limitations"]
            assert len(portal.calls) == calls and len(await rows(app)) == count == 1

    asyncio.run(run())


@pytest.mark.parametrize("body", [{"currentVersion": None}, {"error": {"code": 403, "message": PRIVATE}}])
def test_failed_native_response_and_actual_request_failure_are_retained_together(portal, body):
    async def run():
        original = portal.overrides["sharing/rest"]

        async def failed(request):
            await original(request)
            return ok(body)

        portal.overrides["sharing/rest"] = failed
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/performance/probes/portal-information")
            assert response.status_code == 200 and response.json()["status"] == "failed"
            identifier = response.headers["x-console-trace-id"]
            retained = (await client.get(f"/api/performance/{identifier}")).json()
            assert retained["probe"] == response.json()
            assert retained["probe"]["network_phases"]["status"] == "complete"
            [step] = retained["steps"]
            assert step["status"] == "failed" and step["http_status"] == 200
            assert step["error_class"] == retained["probe"]["error_class"]
            assert PRIVATE not in json.dumps(retained)

    asyncio.run(run())


@pytest.mark.parametrize("duration", [None, "0", str(2**63 - 1)])
def test_store_revalidates_and_preserves_exact_zero_null_int64_and_utc(portal, duration):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            lease = lease_for(app, client)
            await running(app)
            result = (await sample()).model_copy(update={"duration_ms": duration})
            await app.state.operations.performance.store_probe(
                Actor.of(PORTAL, "alice"), SELECTED, result, confirm=lease.confirm
            )
            diagnosis = await app.state.operations.performance.read(
                Actor.of(PORTAL, "alice"), SELECTED, confirm=lease.confirm
            )
            assert diagnosis.probe.duration_ms == duration
            assert diagnosis.probe.checked_at == AT and diagnosis.probe.checked_at.utcoffset() == timedelta(0)
            assert all(
                phase.started_at == AT and phase.finished_at == AT
                for phase in diagnosis.probe.network_phases.phases
            )
            assert diagnosis.probe.model_dump_json() == result.model_dump_json()

    asyncio.run(run())


@pytest.mark.parametrize(
    "case", ["account", "case", "portal", "missing", "malformed", "finished", "operation", "wrong-kind"]
)
def test_storage_admission_requires_exact_owned_running_matching_operation_before_probe_write(
    portal, monkeypatch, case
):
    async def forbidden(*args, **kwargs):
        pytest.fail("An unowned or terminal trace reached native probe storage.")

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            lease = lease_for(app, client)
            changes = {
                "account": {"actor": Actor.of(PORTAL, "bob")},
                "case": {"actor": Actor.of(PORTAL, "Alice")},
                "portal": {"actor": Actor.of("https://foreign.example/portal", "alice")},
                "finished": {"terminal": "succeeded"},
                "operation": {"operation": Operation.CONTENT_DETAIL},
            }.get(case, {})
            if case != "missing":
                await running(app, **changes)
            if case not in ("operation", "wrong-kind"):
                monkeypatch.setattr(ProbeStorage, "write", forbidden)
            identifier = PRIVATE if case == "malformed" else SELECTED
            result = await sample("portal-search" if case == "wrong-kind" else "portal-information")
            with pytest.raises(
                ValueError if case in ("operation", "wrong-kind") else OperationsError
            ) as caught:
                await app.state.operations.performance.store_probe(
                    Actor.of(PORTAL, "alice"), identifier, result, confirm=lease.confirm
                )
            if isinstance(caught.value, OperationsError):
                assert caught.value.status == 404 and caught.value.code == "NOT_FOUND"
            assert await rows(app) == []

    asyncio.run(run())


@pytest.mark.parametrize("case", ["account", "case", "portal", "missing", "malformed", "expired", "ordinary"])
def test_private_or_expired_trace_never_reaches_probe_lookup(portal, monkeypatch, case):
    async def forbidden(*args, **kwargs):
        pytest.fail("An unadmitted trace reached private probe rows.")

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            changes = {
                "account": {"actor": Actor.of(PORTAL, "bob")},
                "case": {"actor": Actor.of(PORTAL, "Alice")},
                "portal": {"actor": Actor.of("https://foreign.example/portal", "alice")},
                "expired": {"start": datetime.now(UTC) - timedelta(days=31), "terminal": "succeeded"},
                "ordinary": {"operation": Operation.CONTENT_DETAIL},
            }.get(case, {})
            if case != "missing":
                await running(app, **changes)
            monkeypatch.setattr(ProbeStorage, "read", forbidden)
            response = await client.get(f"/api/performance/{PRIVATE if case == 'malformed' else SELECTED}")
            assert response.status_code == (200 if case == "ordinary" else 404)
            if case == "ordinary":
                assert response.json()["probe"] is None

    asyncio.run(run())


CORRUPTIONS = (
    "extra",
    "kind",
    "label",
    "duration",
    "boolean-code",
    "status",
    "naive-time",
    "phase-label",
    "phase-info",
    "event",
    "limitations",
    "array",
    "duplicate",
    "nonfinite",
    "oversized",
    "utf8",
    "wrong-operation",
)


@pytest.mark.parametrize("corruption", CORRUPTIONS)
def test_corrupted_or_foreign_operation_payloads_are_withheld_without_raw_projection(portal, corruption):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/performance/probes/portal-information")
            identifier = response.headers["x-console-trace-id"]
            body = response.json()
            if corruption == "extra":
                body["raw"] = PRIVATE
            elif corruption == "kind":
                body["kind"] = PRIVATE
            elif corruption == "label":
                body["label"] = PROBE_LABELS["portal-search"]
            elif corruption == "duration":
                body["duration_ms"] = str(2**63)
            elif corruption == "boolean-code":
                body["http_status"] = True
            elif corruption == "status":
                body["status"] = "failed"
            elif corruption == "naive-time":
                body["checked_at"] = "2026-10-09T10:11:12"
            elif corruption == "phase-label":
                body["network_phases"]["phases"][0]["label"] = "TLS negotiation"
            elif corruption == "phase-info":
                body["network_phases"]["phases"][0]["info"] = PRIVATE
            elif corruption == "event":
                body["network_phases"]["native_event_names"] = [PRIVATE]
            elif corruption == "limitations":
                body["limitations"] = [PRIVATE] * 5
            elif corruption == "array":
                body = [PRIVATE]
            payload = json.dumps(body)
            if corruption == "duplicate":
                payload = '{"kind":"portal-search",' + payload[1:]
            elif corruption == "nonfinite":
                payload = '{"duration_ms":NaN,' + payload[1:]
            elif corruption == "oversized":
                payload = "x" * (MAX_PROBE_BYTES + 1)
            elif corruption == "utf8":
                payload = '{"private":"' + ("\U0001f680" * 9000) + '"}'
                assert len(payload) < MAX_PROBE_BYTES < len(payload.encode("utf-8"))
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(performance_probe_results)
                    .where(performance_probe_results.c.trace_id == identifier)
                    .values(payload=payload)
                )
                if corruption == "wrong-operation":
                    await session.execute(
                        update(traces)
                        .where(traces.c.id == identifier)
                        .values(operation=Operation.PERFORMANCE_SEARCH)
                    )
            diagnosis = await client.get(f"/api/performance/{identifier}")
            assert diagnosis.status_code == 200 and diagnosis.json()["probe"] is None
            assert PRIVATE not in diagnosis.text
            assert UNKNOWN_PHASE_LIMITATION in diagnosis.json()["limitations"]

    asyncio.run(run())


@pytest.mark.parametrize("invalid", ["label", "duration", "code", "phase-label", "byte-limit"])
def test_unsafe_constructed_or_copied_dto_is_revalidated_before_insert(portal, monkeypatch, invalid):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            lease = lease_for(app, client)
            await running(app)
            result = await sample()
            if invalid == "label":
                result = result.model_copy(update={"label": PRIVATE})
            elif invalid == "duration":
                result = result.model_copy(update={"duration_ms": str(2**63)})
            elif invalid == "code":
                result = result.model_copy(update={"http_status": True})
            elif invalid == "phase-label":
                phase = result.network_phases.phases[0].model_copy(update={"label": PRIVATE})
                result = result.model_copy(
                    update={"network_phases": result.network_phases.model_copy(update={"phases": [phase]})}
                )
            elif invalid == "byte-limit":
                assert MAX_PROBE_BYTES == 32_768
                monkeypatch.setattr(probe_storage, "MAX_PROBE_BYTES", 1)
            with pytest.raises(ValueError) as caught:
                await app.state.operations.performance.store_probe(
                    Actor.of(PORTAL, "alice"), SELECTED, result, confirm=lease.confirm
                )
            assert PRIVATE not in str(caught.value) and await rows(app) == []

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["owned", "write", "read"])
def test_real_signout_around_owned_admission_write_and_retained_read_withholds_results(
    portal, monkeypatch, stage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            if stage == "read":
                response = await client.get("/api/performance/probes/portal-information")
                identifier = response.headers["x-console-trace-id"]
            owner = TraceRepository if stage == "owned" else ProbeStorage
            method = "owned" if stage == "owned" else stage
            original = getattr(owner, method)

            async def revoke(repository, *args, **kwargs):
                result = await original(repository, *args, **kwargs)
                end_session(app, client)
                return result

            monkeypatch.setattr(owner, method, revoke)
            response = await client.get(
                f"/api/performance/{identifier}"
                if stage == "read"
                else "/api/performance/probes/portal-information"
            )
            assert response.status_code == 401 and response.json()["code"] == "SESSION_EXPIRED"
            assert "network_phases" not in response.text
            assert ("x-console-trace-id" in response.headers) == (stage != "read")
            assert len(await rows(app)) == (1 if stage == "read" else 0)

    asyncio.run(run())


def test_required_probe_storage_failure_withholds_result_and_records_whole_operation_failure(
    portal, monkeypatch
):
    async def unavailable(*args, **kwargs):
        raise StorageUnavailable()

    monkeypatch.setattr(ProbeStorage, "write", unavailable)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/performance/probes/portal-information")
            assert response.status_code == 503 and response.json()["code"] == "STORAGE_UNAVAILABLE"
            assert "network_phases" not in response.text
            assert len(response.headers["x-console-trace-id"]) == 32
            assert await rows(app) == []
            async with app.state.operations.database.transaction() as session:
                [trace] = (await session.execute(select(traces))).all()
                assert trace.status == "failed" and trace.error_class == ErrorClass.STORAGE
                assert trace.step_count == 1 and trace.failed_steps == 0

    asyncio.run(run())


def test_cancellation_during_probe_write_rolls_back_and_propagates_after_recording(portal, monkeypatch):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            written = asyncio.Event()
            original = ProbeStorage.write

            async def hold(repository, *args, **kwargs):
                await original(repository, *args, **kwargs)
                written.set()
                await asyncio.Event().wait()

            monkeypatch.setattr(ProbeStorage, "write", hold)
            task = asyncio.create_task(client.get("/api/performance/probes/portal-information"))
            await written.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert await rows(app) == []
            assert app.state.operations.database._engine.pool.checkedout() == 0
            async with app.state.operations.database.transaction() as session:
                [trace] = (await session.execute(select(traces))).all()
                assert trace.status == "interrupted" and trace.step_count == 1

    asyncio.run(run())


def test_cancellation_during_retained_probe_lookup_releases_connection_without_new_activity(
    portal, monkeypatch
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/performance/probes/portal-information")
            identifier = response.headers["x-console-trace-id"]
            calls = len(portal.calls)
            reached = asyncio.Event()
            original = ProbeStorage.read

            async def hold(repository, *args, **kwargs):
                await original(repository, *args, **kwargs)
                reached.set()
                await asyncio.Event().wait()

            monkeypatch.setattr(ProbeStorage, "read", hold)
            task = asyncio.create_task(client.get(f"/api/performance/{identifier}"))
            await reached.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert app.state.operations.database._engine.pool.checkedout() == 0
            assert len(await rows(app)) == 1 and len(portal.calls) == calls
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(func.count()).select_from(traces))).scalar_one() == 1

    asyncio.run(run())


def test_migration_rolls_back_to_0005_and_reupgrades_without_touching_prior_rows_or_gates(tmp_path):
    async def run():
        database = Database(DatabaseLocation.sqlite_file(tmp_path / "migration.sqlite3"))
        assert await database.open()
        migrator = SchemaMigrator()
        async with database.transaction() as session:
            await TraceRepository().start(
                session, SELECTED, Actor.of(PORTAL, "alice"), Operation.PERFORMANCE_INFORMATION, AT
            )
            await ProbeStorage().write(session, SELECTED, Operation.PERFORMANCE_INFORMATION, await sample())
            await session.execute(
                insert(metric_collections).values(
                    id="b" * 32,
                    portal=PORTAL,
                    actor_key="alice",
                    actor="alice",
                    kind="database",
                    source="synthetic",
                    source_fingerprint="c" * 64,
                    collected_at=AT,
                    report="{}",
                )
            )
        async with database._engine.begin() as connection:
            await connection.run_sync(lambda sync: migrator.downgrade(sync, "0005_metric_collections"))
            tables = await connection.run_sync(lambda sync: sync.dialect.get_table_names(sync))
            assert "performance_probe_results" not in tables and "metric_collections" in tables
            assert (await connection.execute(select(func.count()).select_from(traces))).scalar_one() == 1
            assert (
                await connection.execute(select(func.count()).select_from(metric_collections))
            ).scalar_one() == 1
            gates = (await connection.execute(select(admission_gates.c.name))).scalars().all()
            assert sorted(gates) == ["inventory", "metrics", "monitoring", "work"]
            await connection.run_sync(lambda sync: migrator.upgrade(sync))
            assert await connection.run_sync(migrator.current) == "0006_performance_probes"
            drift = await connection.run_sync(
                lambda sync: compare_metadata(MigrationContext.configure(sync), metadata)
            )
            assert drift == []
        async with database.transaction() as session:
            assert (
                await session.execute(select(func.count()).select_from(performance_probe_results))
            ).scalar_one() == 0
            assert (
                await session.execute(select(func.count()).select_from(metric_collections))
            ).scalar_one() == 1
        await database.close()

    asyncio.run(run())


def test_existing_trace_pruning_cascades_probe_rows_and_preserves_retained_other_actor(portal):
    async def run():
        async with console() as app:
            repository = TraceRepository()
            async with app.state.operations.database.transaction() as session:
                for identifier, actor, start in (
                    (SELECTED, Actor.of(PORTAL, "alice"), AT - timedelta(days=31)),
                    ("b" * 32, Actor.of(PORTAL, "bob"), AT),
                ):
                    await repository.start(
                        session, identifier, actor, Operation.PERFORMANCE_INFORMATION, start
                    )
                    await ProbeStorage().write(
                        session, identifier, Operation.PERFORMANCE_INFORMATION, await sample()
                    )
                    await repository.finish(
                        session, identifier, TraceOutcome("succeeded", "Completed.", duration_ms=0), start
                    )
                assert await repository.prune(session, PORTAL, AT - timedelta(days=30), 100) == 1
            [row] = await rows(app)
            assert row.trace_id == "b" * 32
            async with app.state.operations.database.transaction() as session:
                await session.execute(delete(traces).where(traces.c.id == "b" * 32))
            assert await rows(app) == []

    asyncio.run(run())
