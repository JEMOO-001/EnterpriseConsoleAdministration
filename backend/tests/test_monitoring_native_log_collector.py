"""Migrated workers and protected native log history; every upstream is synthetic."""

import asyncio
import json
import ssl
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr
from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import create_app
from app.monitoring.logs.log_source_identity import iis_source_selector
from app.monitoring.storage import CollectionRepository
from app.operations.records import Actor, TraceOutcome
from app.operations.trace_store import TraceRepository
from app.storage.database import StorageUnavailable
from app.storage.schema import jobs, schedules
from tests.operations_support import (
    PORTAL,
    browser,
    ok,
    persisted_text,
    post,
    settings,
    settle,
    sign_in,
    sign_out,
)
from tests.test_host_metric_api import (
    KEY,
    PRIVATE,
    SECRET,
    TARGET,
    SyntheticAgent,
    SyntheticStream,
    grant,
    source,
)
from tests.test_monitoring_api import portal as portal
from tests.test_monitoring_collector import backend_identity
from tests.test_monitoring_log_center import (
    collection_count,
    iis_payload,
    remap,
    seed_console_trace,
)

COLLECTOR_TOKEN = "synthetic-native-collector-credential"
IIS = iis_source_selector(KEY, TARGET)
REPLACEMENT_AGENT_KEY = "synthetic-replacement-agent-read-credential"
ADMISSION_CHANGES = [
    "configured_grant",
    "runtime_grant",
    "source",
    "plan",
    "expired",
    "rotated",
    "configured_agent_key",
    "runtime_agent_key",
    "both_agent_keys",
]


def log_plan(source_key):
    return {"kind": "logs", "source": source_key, "window_seconds": 600}


@asynccontextmanager
async def native_console(*, plans=None, agent=None, changes=None):
    """Use the real lifespan/worker; substitute only the dedicated agent HTTP transport."""
    configuration = settings(
        **{
            "collector_username": "alice",
            "collector_token": SecretStr(COLLECTOR_TOKEN),
            "collector_token_expires_at": datetime.now(UTC) + timedelta(hours=1),
            "monitoring_collection_plans": [log_plan("Console"), log_plan(IIS)] if plans is None else plans,
            "host_metric_sources": [source()],
            "host_metric_read_grants": [grant()],
            **(changes or {}),
        }
    )
    app = create_app(configuration)
    agent = agent or SyntheticAgent(iis_payload())
    async with app.router.lifespan_context(app):
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(agent), verify=ssl.create_default_context()
        ) as transport:
            runtime = app.state.host_metrics
            runtime._http = transport
            accesses = []
            original = runtime.configuration

            def observe_configuration(key):
                accesses.append(key)
                return original(key)

            runtime.configuration = observe_configuration
            yield app, configuration, runtime, agent, accesses


async def queue(client):
    response = await post(client, "/api/jobs", {"kind": "monitoring_collection"})
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def job(client, identifier):
    response = await client.get("/api/jobs")
    assert response.status_code == 200
    return next(row for row in response.json()["jobs"] if row["id"] == identifier)


async def latest(client, source_key):
    return await client.get("/api/monitoring/latest", params={"kind": "logs", "source": source_key})


def pool_clear(app):
    assert app.state.operations.database._engine.pool.checkedout() == 0


async def wait(event):
    async with asyncio.timeout(3):
        await event.wait()


def change_admission(change, config, runtime):
    if change == "configured_grant":
        config.host_metric_read_grants = []
    elif change == "runtime_grant":
        runtime._grants = frozenset()
    elif change == "source":
        remap(runtime)
    elif change == "plan":
        config.monitoring_collection_plans = []
    elif change == "expired":
        config.collector_token_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    elif change == "rotated":
        config.collector_token = SecretStr("synthetic-replacement-native-credential")
    else:

        def replaced(item):
            return item.model_copy(
                update={
                    "connection": item.connection.model_copy(
                        update={"read_key": SecretStr(REPLACEMENT_AGENT_KEY)}
                    )
                }
            )

        if change in {"configured_agent_key", "both_agent_keys"}:
            config.host_metric_sources = [replaced(item) for item in config.host_metric_sources]
        if change in {"runtime_agent_key", "both_agent_keys"}:
            runtime._sources[KEY] = replaced(runtime._sources[KEY])


def test_native_job_after_signout_has_private_saved_history_and_no_portal_verification(
    portal, isolated_operation_storage
):
    async def run():
        async with native_console() as (app, config, runtime, agent, accesses), browser(app) as client:
            await sign_in(client)
            await seed_console_trace(app, 1, Actor.of(PORTAL, "alice"), "failed", duration=0)
            await seed_console_trace(app, 2, Actor.of(PORTAL, "Alice"), "failed", duration=99)
            await seed_console_trace(app, 3, Actor.of("https://other.example/portal", "alice"), "failed")
            status = (await client.get("/api/monitoring/collector-status")).json()
            assert status["available"]
            assert (
                "Local-only Console/IIS runs check configured identity and required source grants"
                in status["message"]
            )
            assert "current Portal account validity remains unverified" in status["message"]
            identifier = await queue(client)
            await sign_out(client)
            before = len(portal.calls)
            await app.state.operations.worker.pump()
            await settle(app)
            assert len(portal.calls) == before
            assert len(agent.contacts) == 1
            assert agent.contacts[0].headers["X-Agent-Read-Key"] == SECRET
            assert COLLECTOR_TOKEN not in str(agent.contacts[0].headers)
            assert all(stream.closed for stream in agent.streams)
            await sign_in(client)
            outcome = await job(client, identifier)
            assert outcome["status"] == "succeeded", outcome
            assert outcome["result"]["planned"] == 2 and len(outcome["result"]["collections"]) == 2
            assert not outcome["result"]["complete"]
            console_saved, iis_saved = [await latest(client, key) for key in ("Console", IIS)]
            assert console_saved.status_code == iis_saved.status_code == 200
            logs = console_saved.json()["report"]["result"]["logs"]
            assert [row["key"] for row in logs] == [f"Console:{1:032x}"]
            assert logs[0]["elapsed_value"] == 0 and logs[0]["elapsed_unit"] == "ms"
            native = iis_saved.json()["report"]["result"]
            assert not native["complete"] and native["logs"]
            assert {row["elapsed_value"] for row in native["logs"]} >= {None, 0, 1500}
            trace = (await client.get("/api/traces/" + outcome["trace_id"])).json()
            assert trace["steps"] and all(step["http_status"] is None for step in trace["steps"])
            saved_ids = [console_saved.json()["id"], iis_saved.json()["id"]]
            contacts = len(agent.contacts)
            for username in ("Alice", "bob"):
                async with browser(app) as other:
                    await sign_in(other, username)
                    assert (await latest(other, "Console")).json() is None
                    assert (await latest(other, IIS)).status_code == 403
                    assert (await other.get("/api/traces/" + outcome["trace_id"])).status_code == 404
            assert len(agent.contacts) == contacts
            text = persisted_text(isolated_operation_storage)
            assert all(
                value not in text
                for value in (COLLECTOR_TOKEN, SECRET, TARGET, PRIVATE, "private-native-route")
            )
            pool_clear(app)
        async with native_console() as (app, config, runtime, agent, accesses), browser(app) as client:
            await sign_in(client)
            assert [(await latest(client, key)).json()["id"] for key in ("Console", IIS)] == saved_ids
            assert not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize("readable", ["empty", "partial", "unreadable"])
def test_iis_execution_success_is_separate_from_snapshot_coverage(portal, readable):
    body = iis_payload()
    file = body["iis"]["files"][0]
    if readable == "empty":
        file.update(records=[], rows_seen=0, bytes_read=0)
    elif readable == "partial":
        file["completeness"] = "partial"
    else:
        file.update(completeness="unavailable", records=[], rows_seen=0, bytes_read=0)

    async def run():
        async with native_console(plans=[log_plan(IIS)], agent=SyntheticAgent(body)) as values:
            app, config, runtime, agent, accesses = values
            async with browser(app) as client:
                await sign_in(client)
                identifier = await queue(client)
                before = len(portal.calls)
                await app.state.operations.worker.pump()
                await settle(app)
                outcome = await job(client, identifier)
                assert outcome["status"] == ("failed" if readable == "unreadable" else "succeeded"), outcome
                assert not outcome["result"]["complete"]
                if readable != "unreadable":
                    saved = (await latest(client, IIS)).json()["report"]["result"]
                    assert not saved["complete"]
                    if readable == "empty":
                        assert saved["logs"] == []
                assert len(portal.calls) == before and len(agent.contacts) == 1
                pool_clear(app)

    asyncio.run(run())


def test_console_exclusion_precedes_sql_omission_probe_and_retains_only_exact_actor(portal):
    async def run():
        async with native_console(plans=[log_plan("Console")]) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            actor = Actor.of(PORTAL, "alice")
            observed = datetime.now(UTC) - timedelta(minutes=5)
            repository = TraceRepository()
            async with app.state.operations.database.transaction() as session:
                for number in range(1, 202):
                    trace_id = f"{number:032x}"
                    await repository.start(session, trace_id, actor, "content.search", observed)
                    await repository.finish(
                        session, trace_id, TraceOutcome("failed", PRIVATE, "NETWORK", 0), observed
                    )
            identifier = await queue(client)
            before = len(portal.calls)
            await app.state.operations.worker.pump()
            await settle(app)
            outcome = await job(client, identifier)
            saved = (await latest(client, "Console")).json()["report"]["result"]
            assert outcome["status"] == "succeeded" and not outcome["result"]["complete"]
            assert not saved["complete"] and saved["scanned"] == 200
            assert len(saved["logs"]) == 200
            assert f"trace-{outcome['trace_id']}" not in {row["request_ref"] for row in saved["logs"]}
            assert any("additional records were omitted" in note for note in saved["limitations"])
            assert not accesses and not agent.contacts and len(portal.calls) == before
            pool_clear(app)

    asyncio.run(run())


@pytest.mark.parametrize("denial", ["actor", "configured_grant", "runtime_grant"])
def test_denied_native_identity_cannot_lookup_agent_credentials_or_enqueue(portal, denial):
    async def run():
        changes = {"host_metric_read_grants": []} if denial == "configured_grant" else {}
        async with native_console(plans=[log_plan(IIS)], changes=changes) as values:
            app, config, runtime, agent, accesses = values
            if denial == "runtime_grant":
                runtime._grants = frozenset()
            async with browser(app) as client:
                await sign_in(client, "Alice" if denial == "actor" else "alice")
                before = len(portal.calls)
                status = (await client.get("/api/monitoring/collector-status")).json()
                response = await post(client, "/api/jobs", {"kind": "monitoring_collection"})
                assert not status["available"] and response.status_code == 403
                assert not accesses and not agent.contacts and len(portal.calls) == before
                assert (await client.get("/api/jobs")).json()["jobs"] == []

    asyncio.run(run())


@pytest.mark.parametrize("change", ["expired", "rotated"])
def test_queued_native_identity_is_rechecked_before_reading_local_history(portal, change):
    async def run():
        async with native_console(plans=[log_plan("Console")]) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            identifier = await queue(client)
            # A queued job uses the current configured identity; an expired one is refused.
            if change == "expired":
                config.collector_token_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            else:
                config.collector_token = SecretStr("synthetic-replacement-native-credential")
            before = len(portal.calls)
            await app.state.operations.worker.pump()
            await settle(app)
            outcome = await job(client, identifier)
            assert outcome["status"] == ("failed" if change == "expired" else "succeeded")
            assert await collection_count(app) == (0 if change == "expired" else 1)
            assert not accesses and not agent.contacts and len(portal.calls) == before

    asyncio.run(run())


@pytest.mark.parametrize("change", ADMISSION_CHANGES)
def test_native_gate_wait_rechecks_grants_source_and_captured_identity_before_agent_contact(portal, change):
    async def run():
        async with native_console(plans=[log_plan(IIS)]) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            identifier = await queue(client)
            admitted = asyncio.Event()
            original = runtime._admission.acquire

            async def mark_admitted():
                result = await original()
                admitted.set()
                return result

            runtime._admission.acquire = mark_admitted
            permits = runtime._gate._value
            for _ in range(permits):
                await runtime._gate.acquire()
            released = False
            before = len(portal.calls)
            try:
                await app.state.operations.worker.pump()
                await wait(admitted)
                change_admission(change, config, runtime)
                accesses.clear()
                for _ in range(permits):
                    runtime._gate.release()
                released = True
                await settle(app)
                outcome = await job(client, identifier)
                assert outcome["status"] == "failed", outcome
                assert await collection_count(app) == 0 and not agent.contacts and len(portal.calls) == before
                if change in {"configured_grant", "runtime_grant", "expired", "rotated"}:
                    assert not accesses
                pool_clear(app)
            finally:
                if not released:
                    for _ in range(permits):
                        runtime._gate.release()

    asyncio.run(run())


@pytest.mark.parametrize("change", ADMISSION_CHANGES)
def test_native_post_insert_fence_rolls_back_real_saved_rows_if_admission_changes(
    portal, monkeypatch, change
):
    original = CollectionRepository.save

    async def run():
        async with native_console(plans=[log_plan(IIS)]) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            identifier = await queue(client)
            inserted = []

            async def change_after_insert(repository, session, *args, **kwargs):
                saved = await original(repository, session, *args, **kwargs)
                inserted.append(saved.id)
                change_admission(change, config, runtime)
                return saved

            monkeypatch.setattr(CollectionRepository, "save", change_after_insert)
            before = len(portal.calls)
            await app.state.operations.worker.pump()
            await settle(app)
            outcome = await job(client, identifier)
            assert inserted and outcome["status"] == "failed", outcome
            assert not outcome["result"]["collections"] and await collection_count(app) == 0
            assert len(agent.contacts) == 1 and len(portal.calls) == before
            assert all(stream.closed for stream in agent.streams)
            pool_clear(app)
            if change in {"configured_grant", "both_agent_keys"}:
                monkeypatch.setattr(CollectionRepository, "save", original)
                now = datetime.now(UTC)
                history = await client.get(
                    "/api/logs",
                    params={
                        "source": "Console",
                        "from_time": (now - timedelta(minutes=10)).isoformat(),
                        "to_time": now.isoformat(),
                        "request_id": outcome["trace_id"],
                    },
                )
                assert history.status_code == 200, history.text
                [failed_job] = history.json()["result"]["logs"]
                assert failed_job["request_ref"] == "trace-" + outcome["trace_id"]
                assert failed_job["level"] == "SEVERE" and failed_job["pattern"].startswith(
                    "console_failed_permission:"
                )
                assert failed_job["message"].endswith(": Required access was unavailable for this identity.")
                assert "portal" not in failed_job["message"].casefold()
                assert "webadaptor" not in failed_job["message"].casefold()
                assert len(portal.calls) == before and len(agent.contacts) == 1
                pool_clear(app)

    asyncio.run(run())


def test_new_job_uses_aligned_rotated_agent_key_without_changing_or_exposing_selector(
    portal, isolated_operation_storage
):
    async def run():
        async with native_console(plans=[log_plan(IIS)]) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            change_admission("both_agent_keys", config, runtime)
            identifier = await queue(client)
            before = len(portal.calls)
            await app.state.operations.worker.pump()
            await settle(app)
            outcome = await job(client, identifier)
            assert outcome["status"] == "succeeded", outcome
            saved = await latest(client, IIS)
            assert saved.status_code == 200 and saved.json()["report"]["result"]["logs"]
            assert (
                len(agent.contacts) == 1
                and agent.contacts[0].headers["X-Agent-Read-Key"] == REPLACEMENT_AGENT_KEY
            )
            assert REPLACEMENT_AGENT_KEY not in saved.text
            assert REPLACEMENT_AGENT_KEY not in persisted_text(isolated_operation_storage)
            assert len(portal.calls) == before

    asyncio.run(run())


def test_cancelled_native_batch_withholds_result_but_preserves_earlier_committed_private_evidence(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(iis_payload()).encode()], arrived=arrived, release=release)
        async with (
            native_console(agent=SyntheticAgent(stream=stream)) as values,
            browser(values[0]) as client,
        ):
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            await seed_console_trace(app, 1, Actor.of(PORTAL, "alice"), "failed")
            identifier = await queue(client)
            before = len(portal.calls)
            try:
                await app.state.operations.worker.pump()
                await wait(arrived)
                assert await collection_count(app) == 1
                response = await post(client, f"/api/jobs/{identifier}/cancel")
                assert response.status_code == 200, response.text
                await settle(app)
                outcome = await job(client, identifier)
                assert outcome["status"] == "cancelled" and outcome["result"] is None
                assert (await latest(client, "Console")).json() is not None
                assert (await latest(client, IIS)).json() is None
                assert await collection_count(app) == 1 and stream.closed and len(portal.calls) == before
                pool_clear(app)
            finally:
                release.set()

    asyncio.run(run())


def test_cancelled_worker_rolls_back_actual_collection_insert_and_releases_storage(portal, monkeypatch):
    original = CollectionRepository.save

    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        async with native_console(plans=[log_plan(IIS)]) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            identifier = await queue(client)
            inserted = []

            async def held_insert(repository, session, *args, **kwargs):
                saved = await original(repository, session, *args, **kwargs)
                inserted.append(saved.id)
                arrived.set()
                await release.wait()
                return saved

            monkeypatch.setattr(CollectionRepository, "save", held_insert)
            before = len(portal.calls)
            try:
                worker = app.state.operations.worker
                await worker.pump()
                await wait(arrived)
                assert app.state.operations.database._engine.pool.checkedout() == 1
                worker.cancel_running(identifier)
                await settle(app)
                outcome = await job(client, identifier)
                assert inserted and outcome["status"] == "cancelled" and outcome["result"] is None
                assert await collection_count(app) == 0 and (await latest(client, IIS)).json() is None
                assert len(agent.contacts) == 1 and all(stream.closed for stream in agent.streams)
                assert len(portal.calls) == before
                pool_clear(app)
            finally:
                release.set()

    asyncio.run(run())


def test_cancelled_console_worker_releases_actual_window_sql_transaction(portal, monkeypatch):
    original = AsyncSession.execute

    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        async with native_console(plans=[log_plan("Console")]) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            await seed_console_trace(app, 1, Actor.of(PORTAL, "alice"), "failed")
            identifier = await queue(client)
            query_count = 0

            async def held_window(session, statement, *args, **kwargs):
                nonlocal query_count
                result = await original(session, statement, *args, **kwargs)
                # Hold the actual bounded native window after its SQL executes on leased storage.
                if "coalesce(traces.finished_at, traces.started_at) AS observed_at" in str(statement):
                    query_count += 1
                    arrived.set()
                    await release.wait()
                return result

            monkeypatch.setattr(AsyncSession, "execute", held_window)
            before = len(portal.calls)
            try:
                worker = app.state.operations.worker
                await worker.pump()
                await wait(arrived)
                assert app.state.operations.database._engine.pool.checkedout() == 1
                # A SQL transaction owns SQLite's writer lock, so use the actual worker cancellation
                # boundary instead of queueing an API database write behind that same lock.
                worker.cancel_running(identifier)
                await settle(app)
                outcome = await job(client, identifier)
                assert query_count == 1 and outcome["status"] == "cancelled" and outcome["result"] is None
                assert await collection_count(app) == 0 and (await latest(client, "Console")).json() is None
                assert not agent.contacts and len(portal.calls) == before
                pool_clear(app)
                # The released pool can commit subsequent work, not merely report zero leases.
                retry = await queue(client)
                release.set()
                await worker.pump()
                await settle(app)
                assert (await job(client, retry))["status"] == "succeeded"
            finally:
                release.set()

    asyncio.run(run())


def test_native_schedule_survives_restart_and_coalesces_missed_intervals_without_portal_contacts(portal):
    async def run():
        plans = [log_plan("Console")]
        async with native_console(plans=plans) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            response = await post(
                client,
                "/api/schedules",
                {"kind": "monitoring_collection", "enabled": True, "interval_seconds": 60},
            )
            assert response.status_code == 201, response.text
            schedule_id = response.json()["id"]
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(schedules)
                    .where(schedules.c.id == schedule_id)
                    .values(next_run_at=datetime.now(UTC) - timedelta(hours=2))
                )
            await sign_out(client)
        async with native_console(plans=plans) as values:
            app, config, runtime, agent, accesses = values
            before = len(portal.calls)
            worker = app.state.operations.worker
            await worker.pump()
            await settle(app)
            await worker.pump()
            await settle(app)
            async with browser(app) as client:
                await sign_in(client)
                rows = (await client.get("/api/jobs")).json()["jobs"]
                assert (
                    len(rows) == 1
                    and rows[0]["schedule_id"] == schedule_id
                    and rows[0]["status"] == "succeeded"
                )
                assert (await latest(client, "Console")).json() is not None
                catalog = (await client.get("/api/schedules")).json()["schedules"]
                assert len(catalog) == 1 and datetime.fromisoformat(catalog[0]["next_run_at"]) > datetime.now(
                    UTC
                )
            assert len(portal.calls) == before + 2  # Fresh browser sign-in only.
            assert not agent.contacts and not accesses
            pool_clear(app)

    asyncio.run(run())


def test_recovered_worker_lease_withholds_late_native_snapshot_from_previous_worker(portal):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = SyntheticStream([json.dumps(iis_payload()).encode()], arrived=arrived, release=release)
        async with native_console(plans=[log_plan(IIS)], agent=SyntheticAgent(stream=stream)) as first:
            app_a, config, runtime, agent_a, accesses = first
            async with browser(app_a) as client:
                await sign_in(client)
                old_id = await queue(client)
                before = len(portal.calls)
                await app_a.state.operations.worker.pump()
                try:
                    await wait(arrived)
                    async with app_a.state.operations.database.transaction() as session:
                        await session.execute(
                            update(jobs)
                            .where(jobs.c.id == old_id)
                            .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
                        )
                    async with native_console(plans=[log_plan(IIS)]) as second:
                        app_b, config_b, runtime_b, agent_b, accesses_b = second
                        await app_b.state.operations.worker.pump()
                        await settle(app_b)
                        assert await collection_count(app_b) == 1
                        release.set()
                        await settle(app_a)
                        rows = (await client.get("/api/jobs")).json()["jobs"]
                        old = next(row for row in rows if row["id"] == old_id)
                        replacements = [row for row in rows if row["id"] != old_id]
                        assert old["status"] == "interrupted" and old["result"] is None
                        assert len(replacements) == 1 and replacements[0]["status"] == "succeeded"
                        assert await collection_count(app_a) == 1
                        saved = (await latest(client, IIS)).json()
                        assert saved["id"] == replacements[0]["result"]["collections"][0]["collection_id"]
                        assert stream.closed and len(agent_a.contacts) == len(agent_b.contacts) == 1
                        assert len(portal.calls) == before
                        pool_clear(app_a)
                        pool_clear(app_b)
                finally:
                    release.set()

    asyncio.run(run())


def test_storage_failure_rolls_back_native_evidence_and_recovery_can_recollect(portal, monkeypatch):
    original = CollectionRepository.save

    async def fail_after_insert(repository, session, *args, **kwargs):
        await original(repository, session, *args, **kwargs)
        raise StorageUnavailable()

    async def run():
        async with native_console(plans=[log_plan(IIS)]) as values, browser(values[0]) as client:
            app, config, runtime, agent, accesses = values
            await sign_in(client)
            identifier = await queue(client)
            monkeypatch.setattr(CollectionRepository, "save", fail_after_insert)
            before = len(portal.calls)
            await app.state.operations.worker.pump()
            await settle(app)
            outcome = await job(client, identifier)
            assert outcome["status"] == "running" and outcome["result"] is None
            assert await collection_count(app) == 0
            pool_clear(app)
            monkeypatch.setattr(CollectionRepository, "save", original)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(jobs)
                    .where(jobs.c.id == identifier)
                    .values(lease_expires_at=datetime.now(UTC) - timedelta(seconds=1))
                )
            await app.state.operations.worker.pump()
            await settle(app)
            rows = (await client.get("/api/jobs")).json()["jobs"]
            assert {row["status"] for row in rows} == {"interrupted", "succeeded"}
            assert len(rows) == 2 and await collection_count(app) == 1
            assert len(agent.contacts) == 2 and len(portal.calls) == before
            pool_clear(app)

    asyncio.run(run())


def test_mixed_native_and_remote_job_still_verifies_portal_and_uses_http_trace_steps(portal):
    backend_identity(portal)
    # The synthetic peer recognizes the separate credential used by this native harness.
    original_identity = portal.overrides["sharing/rest/community/self"]
    portal.overrides["sharing/rest/community/self"] = lambda request: (
        ok({"username": "alice", "disabled": False})
        if request.headers.get("X-Esri-Authorization") == "Bearer " + COLLECTOR_TOKEN
        else original_identity(request)
    )

    async def run():
        async with native_console(plans=[log_plan("Console"), log_plan(IIS), log_plan("Portal")]) as values:
            app, config, runtime, agent, accesses = values
            async with browser(app) as client:
                await sign_in(client)
                identifier = await queue(client)
                before = len(portal.calls)
                await app.state.operations.worker.pump()
                await settle(app)
                outcome = await job(client, identifier)
                assert outcome["status"] == "succeeded" and len(outcome["result"]["collections"]) == 3, (
                    outcome
                )
                assert not outcome["result"]["complete"]
                requests = portal.calls[before:]
                assert [portal.path(request) for request in requests] == [
                    "sharing/rest/community/self",
                    "portaladmin/logs/query",
                ]
                assert all(
                    request.headers["X-Esri-Authorization"] == "Bearer " + COLLECTOR_TOKEN
                    for request in requests
                )
                trace = (await client.get("/api/traces/" + outcome["trace_id"])).json()
                assert len(trace["steps"]) == 2 and all(step["http_status"] == 200 for step in trace["steps"])
                assert len(agent.contacts) == 1 and await collection_count(app) == 3

    asyncio.run(run())
