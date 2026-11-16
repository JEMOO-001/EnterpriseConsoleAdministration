"""Real jobs, grants, traces and migrated storage with only native peers replaced."""

import asyncio
import ssl
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.main import create_app
from app.monitoring.hosts.database_driver import PostgresMetricAdapter
from app.monitoring.hosts.database_models import MAX_COUNTER, DatabaseMetric, DatabaseMetricResult
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.host_models import HostMetricResult
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.metrics.metric_collector import MetricCollector
from app.monitoring.metrics.metric_collector_models import MetricCollectionPlan
from app.monitoring.metrics.metric_storage import MetricCollectionRepository, MetricCollectionStorage
from app.operations.models import ScheduleChange, ScheduleRequest
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.operations.runtime import operations_runtime
from app.operations.worker import WorkerTiming
from tests.fixture_database_metrics import COMPLETE, MISSING, SYNTHETIC_PASSWORD, SyntheticPostgresConnector
from tests.fixture_host_metrics import (
    COMPLETE_SOURCE,
    LATENCY_IDS,
    NETWORK_GUIDS,
    NETWORK_IDS,
    PARTIAL_SOURCE,
    READ_KEY,
    FixtureAgentHandler,
    fixture_host_configuration,
    fixture_telemetry,
)
from tests.operations_support import (
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    ok,
    persisted_text,
    post,
    route_outbound,
    settings,
    settle,
    sign_in,
    sign_out,
    table,
)

OWNER = "fixture-owner"
BACKEND_CREDENTIAL = "synthetic-metric-collector-credential"


def configuration(**changes):
    sources, grants = fixture_host_configuration(PORTAL)
    databases = [
        {
            "key": key,
            "engine": "postgresql",
            "connection": {
                "engine": "postgresql",
                "host": "synthetic.invalid",
                "port": 5432,
                "database": key,
                "username": "synthetic-database-reader",
                "password": SYNTHETIC_PASSWORD,
            },
        }
        for key in (COMPLETE, MISSING)
    ]
    values = dict(
        collector_username=OWNER,
        collector_token=SecretStr(BACKEND_CREDENTIAL),
        collector_token_expires_at=datetime.now(UTC) + timedelta(hours=2),
        database_metric_sources=databases,
        database_metric_read_grants=[
            {"source": key, "portal_url": PORTAL, "username": OWNER} for key in (COMPLETE, MISSING)
        ],
        host_metric_sources=sources,
        host_metric_read_grants=grants,
        metric_collection_plans=[
            {"kind": "database", "source": COMPLETE},
            {"kind": "host", "source": COMPLETE_SOURCE},
        ],
    )
    values.update(changes)
    return settings(**values)


@pytest.fixture
def portal(monkeypatch):
    peer = FakePortal()
    peer.overrides["sharing/rest/community/self"] = lambda request: (
        ok({"username": OWNER, "disabled": False})
        if request.headers.get("X-Esri-Authorization") == f"Bearer {BACKEND_CREDENTIAL}"
        else peer.default(request)
    )
    route_outbound(monkeypatch, peer)
    return peer


@asynccontextmanager
async def native_runtime(
    config,
    portal,
    *,
    agent=None,
    clock=None,
    connector=None,
    timing=WorkerTiming(),  # noqa: B008  # frozen dataclass; the shared default is immutable
):
    connector = connector or SyntheticPostgresConnector()
    agent = agent or FixtureAgentHandler()
    gate = asyncio.Semaphore(4)
    context = ssl.create_default_context()
    async with (
        httpx.AsyncClient(transport=httpx.MockTransport(portal)) as portal_http,
        httpx.AsyncClient(transport=httpx.MockTransport(agent), verify=context) as agent_http,
    ):
        database = DatabaseMetricRuntime(
            config, adapters={"postgresql": PostgresMetricAdapter(connector.connect)}
        )
        host = HostMetricRuntime(
            config.host_metric_sources, config.host_metric_read_grants, agent_http, gate, tls_context=context
        )
        async with operations_runtime(
            config,
            portal_http,
            gate,
            clock=clock,
            database_metrics=database,
            host_metrics=host,
            timing=timing,
        ) as operations:
            yield operations, database, host, connector, agent


@asynccontextmanager
async def metric_console(config, portal, *, agent=None):
    app = create_app(config)
    async with app.router.lifespan_context(app):
        # Production routes/session middleware and operation composition remain real.
        # The injected peers are the only synthetic dependencies; root wires these
        # same runtime kwargs into main.py for production and the UI fixture.
        async with native_runtime(config, portal, agent=agent) as (
            operations,
            database,
            host,
            connector,
            agent,
        ):
            app.state.operations = operations
            app.state.database_metrics, app.state.host_metrics = database, host
            yield app, connector, agent


async def collect(operations):
    queued = await operations.jobs.create(Actor.of(PORTAL, OWNER), "metric_collection")
    await operations.worker.pump()
    await settle(operations.worker)
    return next(
        job
        for job in (await operations.jobs.page(Actor.of(PORTAL, OWNER), 1, 20)).jobs
        if job.id == queued.id
    )


def fingerprint(operations, kind, source):
    return operations.metric_sources.fingerprint(
        Actor.of(PORTAL, OWNER), MetricCollectionPlan(kind=kind, source=source), confirm=lambda: None
    )


def test_native_job_after_logout_retains_exact_values_and_fixed_private_trace(
    portal, isolated_operation_storage
):
    async def run():
        async with metric_console(configuration(), portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            assert (await client.get("/api/monitoring/metric-collector-status")).json()["available"]
            queued = await post(client, "/api/jobs", {"kind": "metric_collection"})
            assert queued.status_code == 201
            await sign_out(client)
            await app.state.operations.worker.pump()
            await settle(app)
            await sign_in(client, OWNER)
            job = (await client.get("/api/jobs")).json()["jobs"][0]
            assert job["id"] == queued.json()["id"] and job["status"] == "succeeded"
            assert job["result"]["complete"] and len(job["result"]["collections"]) == 2
            database = (
                await client.get(
                    "/api/monitoring/metric-latest", params={"kind": "database", "source": COMPLETE}
                )
            ).json()
            counter = next(
                metric
                for metric in database["report"]["metrics"]
                if metric["name"] == "transactions_committed"
            )
            assert counter["exact_value"] == str(MAX_COUNTER)
            assert database["id"] == job["result"]["collections"][0]["collection_id"]
            assert "source_fingerprint" not in database
            host = (
                await client.get(
                    "/api/monitoring/metric-latest", params={"kind": "host", "source": COMPLETE_SOURCE}
                )
            ).json()
            assert host["report"]["telemetry"]["windows"]["cpu"]["utilization_percent"] == 36
            assert host["report"]["telemetry"]["iis"]["files"][0]["records"][0]["duration_ms"] == 0
            trace = (await client.get(f"/api/traces/{job['trace_id']}")).json()
            assert trace["trace"]["operation"] == "jobs.metric_collection"
            assert [step["endpoint"] for step in trace["steps"]] == [
                "sharing/rest/community/self",
                "database/fixed-aggregate-read",
                "agent/v1/telemetry",
            ]
            assert all(step["status"] == "ok" for step in trace["steps"])
            assert len(connector.connections) == len(agent.contacts) == 1
            assert connector.connections[0].closed
            await sign_out(client)
            await sign_in(client, "fixture-reader")
            denied = await client.get(
                "/api/monitoring/metric-latest", params={"kind": "database", "source": COMPLETE}
            )
            assert denied.status_code == 403 and "report" not in denied.json()
            assert (
                await client.get(
                    "/api/monitoring/metric-latest", params={"kind": "host", "source": PARTIAL_SOURCE}
                )
            ).json() is None
        retained = persisted_text(isolated_operation_storage)
        for private in (
            BACKEND_CREDENTIAL,
            READ_KEY,
            SYNTHETIC_PASSWORD,
            "synthetic.invalid",
            "synthetic-database-reader",
            "fixture-private",
            "fixture-user",
        ):
            assert private not in retained

    asyncio.run(run())


@pytest.mark.parametrize(
    "missing", ["plans", "identity", "database_grant", "host_grant", "runtime", "foreign_actor"]
)
def test_admission_requires_fixed_plans_separate_identity_runtimes_and_every_source_grant(portal, missing):
    config = configuration()
    if missing == "plans":
        config.metric_collection_plans = []
    elif missing == "identity":
        config.collector_token = None
    elif missing == "database_grant":
        config.database_metric_read_grants = []
    elif missing == "host_grant":
        config.host_metric_read_grants = []

    async def run():
        if missing == "runtime":
            async with (
                httpx.AsyncClient(transport=httpx.MockTransport(portal)) as client,
                operations_runtime(config, client, asyncio.Semaphore(4)) as operations,
            ):
                with pytest.raises(OperationsError) as error:
                    await operations.jobs.create(Actor.of(PORTAL, OWNER), "metric_collection")
                assert error.value.code == "METRIC_RUNTIME_NOT_CONFIGURED"
        else:
            async with native_runtime(config, portal) as (operations, database, host, connector, agent):
                actor = Actor.of(PORTAL, "Fixture-Owner" if missing == "foreign_actor" else OWNER)
                with pytest.raises(OperationsError) as error:
                    await operations.schedules.create(
                        actor, ScheduleRequest(kind="metric_collection", interval_seconds=60, enabled=True)
                    )
                assert error.value.code in {
                    "METRIC_COLLECTOR_NOT_CONFIGURED",
                    "COLLECTOR_NOT_CONFIGURED",
                    "METRIC_COLLECTION_GRANT",
                    "COLLECTOR_IDENTITY",
                }
                assert not connector.connections and not agent.contacts
        assert not portal.calls

    asyncio.run(run())


def test_queued_expiry_and_changed_portal_identity_prevent_native_contact(portal):
    async def run():
        config = configuration()
        async with native_runtime(config, portal) as (operations, database, host, connector, agent):
            await operations.jobs.create(Actor.of(PORTAL, OWNER), "metric_collection")
            config.collector_token_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            await operations.worker.pump()
            await settle(operations.worker)
            assert (await operations.jobs.page(Actor.of(PORTAL, OWNER), 1, 20)).jobs[0].status == "failed"
            assert not portal.calls and not connector.connections and not agent.contacts
        portal.overrides["sharing/rest/community/self"] = lambda _: ok(
            {"username": "intruder", "disabled": False}
        )
        async with native_runtime(configuration(), portal) as (operations, database, host, connector, agent):
            job = await collect(operations)
            assert job.status == "failed" and not job.result.collections
            assert not connector.connections and not agent.contacts

    asyncio.run(run())


class HeldAgent(FixtureAgentHandler):
    def __init__(self):
        super().__init__()
        self.arrived, self.release, self.closed = asyncio.Event(), asyncio.Event(), asyncio.Event()

    async def __call__(self, request):
        self.arrived.set()
        try:
            await self.release.wait()
            return await super().__call__(request)
        finally:
            self.closed.set()


@pytest.mark.parametrize("ending", ["cancel", "grant", "selection", "credential", "rotation"])
def test_late_cancel_or_revocation_withholds_held_native_read_before_storage(
    portal, isolated_operation_storage, ending
):
    async def run():
        config = configuration()
        config.metric_collection_plans = [
            plan for plan in config.metric_collection_plans if plan.kind == "host"
        ]
        agent = HeldAgent()
        async with native_runtime(config, portal, agent=agent) as (
            operations,
            database,
            host,
            connector,
            agent,
        ):
            actor = Actor.of(PORTAL, OWNER)
            job = await operations.jobs.create(actor, "metric_collection")
            await operations.worker.pump()
            async with asyncio.timeout(3):
                await agent.arrived.wait()
            if ending == "cancel":
                await operations.jobs.cancel(actor, job.id)
            elif ending == "grant":
                config.host_metric_read_grants = []
            elif ending == "selection":
                config.metric_collection_plans = []
            elif ending == "credential":
                config.collector_token_expires_at = datetime.now(UTC) - timedelta(seconds=1)
            else:
                config.collector_token = SecretStr("replacement-synthetic-metric-collector-credential")
            agent.release.set()
            await settle(operations.worker)
            saved_job = (await operations.jobs.page(actor, 1, 20)).jobs[0]
            assert saved_job.status == ("cancelled" if ending == "cancel" else "failed")
            assert agent.closed.is_set()
            assert table(isolated_operation_storage, "SELECT count(*) FROM metric_collections") == [(0,)]

    asyncio.run(run())


def test_batch_deadline_preserves_completed_database_without_claiming_host_coverage(portal, monkeypatch):
    monkeypatch.setattr(MetricCollector, "BATCH_SECONDS", 0.3)

    async def run():
        async with native_runtime(configuration(), portal, agent=HeldAgent()) as (
            operations,
            database,
            host,
            connector,
            agent,
        ):
            job = await collect(operations)
            assert job.status == "failed" and not job.result.complete
            assert len(job.result.collections) == 1 and job.result.collections[0].kind == "database"
            saved = await MetricCollectionStorage(operations.database).latest(
                Actor.of(PORTAL, OWNER),
                "database",
                COMPLETE,
                source_fingerprint=fingerprint(operations, "database", COMPLETE),
                confirm=lambda: None,
            )
            assert saved.id == job.result.collections[0].collection_id
            assert agent.closed.is_set()

    asyncio.run(run())


def test_partial_null_native_source_stays_incomplete_in_saved_job_and_trace(portal):
    config = configuration()
    config.metric_collection_plans = [
        config.metric_collection_plans[0].model_copy(update={"source": MISSING})
    ]

    async def run():
        async with native_runtime(config, portal) as (operations, database, host, connector, agent):
            job = await collect(operations)
            assert (
                job.status == "failed" and not job.result.complete and not job.result.collections[0].complete
            )
            saved = await MetricCollectionStorage(operations.database).latest(
                Actor.of(PORTAL, OWNER),
                "database",
                MISSING,
                source_fingerprint=fingerprint(operations, "database", MISSING),
                confirm=lambda: None,
            )
            counter = next(
                metric for metric in saved.report.metrics if metric.name == "transactions_committed"
            )
            assert counter.value is None and counter.exact_value is None and counter.missing == "not_reported"
            trace = await operations.traces.detail(Actor.of(PORTAL, OWNER), job.trace_id)
            assert trace.steps[-1].status == "failed" and trace.steps[-1].error_class == "NOT_VISIBLE"

    asyncio.run(run())


def test_saved_host_collection_retains_exact_network_text_without_native_identity(
    portal, isolated_operation_storage
):
    async def run():
        agent = FixtureAgentHandler(network=True)
        async with (
            metric_console(configuration(), portal, agent=agent) as (app, connector, agent),
            browser(app) as client,
        ):
            await sign_in(client, OWNER)
            job = await collect(app.state.operations)
            assert job.status == "succeeded" and job.result.complete
            host = (
                await client.get(
                    "/api/monitoring/metric-latest", params={"kind": "host", "source": COMPLETE_SOURCE}
                )
            ).json()
            first, second = host["report"]["telemetry"]["windows"]["network"]
            assert first["resource_id"] == NETWORK_IDS[0] and first["received_bytes"] == str(2**64 - 1)
            assert first["sent_bytes"] == "0" and first["transmit_discard_packets"] == str(2**53 + 1)
            assert second["received_bytes"] == "1024" and second["completeness"] == "complete"
            assert host["report"]["telemetry"]["windows"]["cpu"]["utilization_percent"] == 36
        retained = persisted_text(isolated_operation_storage)
        assert f'"received_bytes":"{2**64 - 1}"' in retained
        for private in (
            *(str(guid) for guid in NETWORK_GUIDS),
            *(guid.hex for guid in NETWORK_GUIDS),
            READ_KEY,
        ):
            assert private.lower() not in retained.lower()

    asyncio.run(run())


def test_saved_host_collection_retains_latency_and_reports_honest_partial_coverage(
    portal, isolated_operation_storage
):
    async def run():
        agent = FixtureAgentHandler(disk_latency=True)
        async with (
            metric_console(configuration(), portal, agent=agent) as (app, connector, agent),
            browser(app) as client,
        ):
            await sign_in(client, OWNER)
            job = await collect(app.state.operations)
            # An idle write direction is unknown evidence: the snapshot is saved but incomplete.
            assert job.status == "failed" and not job.result.complete
            assert len(job.result.collections) == 2
            host = (
                await client.get(
                    "/api/monitoring/metric-latest", params={"kind": "host", "source": COMPLETE_SOURCE}
                )
            ).json()
            assert host["report"]["availability"] == "partial"
            measured, idle = host["report"]["telemetry"]["windows"]["disk_latency"]
            assert measured["resource_id"] == LATENCY_IDS[0] and measured["completed_writes"] == str(
                2**53 + 1
            )
            assert measured["read_latency_ms"] == 2.5 and measured["completeness"] == "complete"
            assert idle["completeness"] == "partial" and idle["write_latency_ms"] is None
            assert host["report"]["telemetry"]["windows"]["cpu"]["utilization_percent"] == 36
        retained = persisted_text(isolated_operation_storage)
        assert f'"completed_writes":"{2**53 + 1}"' in retained
        for private in ("harddiskvolume", "volume{", "6f1d3c5a-0000-4000-8000-00000000f401", READ_KEY):
            assert private.lower() not in retained.lower()

    asyncio.run(run())


def test_current_grant_is_required_before_retained_snapshot_lookup(portal):
    async def run():
        config = configuration()
        async with metric_console(config, portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            await collect(app.state.operations)
            config.database_metric_read_grants = []
            configuration_reads = []
            original_configuration = app.state.database_metrics.configuration

            def observed_configuration(source):
                configuration_reads.append(source)
                return original_configuration(source)

            app.state.database_metrics.configuration = observed_configuration
            # Even unavailable storage cannot turn a denied lookup into a storage read.
            await app.state.operations.database.close()
            denied = await client.get(
                "/api/monitoring/metric-latest", params={"kind": "database", "source": COMPLETE}
            )
            assert denied.status_code == 403 and denied.json()["code"] == "METRIC_COLLECTION_GRANT"
            assert "report" not in denied.json()
            assert len(connector.connections) == 1
            assert not configuration_reads

    asyncio.run(run())


def test_scheduled_metrics_pause_restart_and_coalesce_without_browser_session(portal):
    clock = ManualClock(datetime.now(UTC))
    actor = Actor.of(PORTAL, OWNER)
    config = configuration()

    async def first():
        async with native_runtime(config, portal, clock=clock) as (
            operations,
            database,
            host,
            connector,
            agent,
        ):
            schedule = await operations.schedules.create(
                actor, ScheduleRequest(kind="metric_collection", interval_seconds=60, enabled=True)
            )
            clock.advance(61)
            await operations.worker.pump()
            await settle(operations.worker)
            assert (await operations.jobs.page(actor, 1, 20)).total == 1
            await operations.schedules.change(actor, schedule.id, ScheduleChange(enabled=False))
            clock.advance(120)
            await operations.worker.pump()
            assert (await operations.jobs.page(actor, 1, 20)).total == 1
            await operations.schedules.change(actor, schedule.id, ScheduleChange(enabled=True))
            return schedule.id

    async def restart(identifier):
        clock.advance(3600)
        async with native_runtime(config, portal, clock=clock) as (
            operations,
            database,
            host,
            connector,
            agent,
        ):
            await operations.worker.pump()
            await settle(operations.worker)
            await operations.worker.pump()
            jobs = (await operations.jobs.page(actor, 1, 20)).jobs
            assert len(jobs) == 2 and all(
                job.status == "succeeded" and job.schedule_id == identifier for job in jobs
            )
            assert (await operations.schedules.page(actor)).schedules[
                0
            ].next_run_at == clock.now() + timedelta(seconds=60)
            assert len(connector.connections) == len(agent.contacts) == 1

    asyncio.run(restart(asyncio.run(first())))


@pytest.mark.parametrize(
    "plans",
    [
        [{"kind": "database", "source": "unconfigured"}],
        [{"kind": "host", "source": COMPLETE_SOURCE, "url": "https://private.invalid"}],
        [{"kind": "database", "source": COMPLETE}] * 2,
        [{"kind": "logs", "source": "Portal"}],
    ],
)
def test_backend_metric_selections_are_typed_unique_and_configuration_only(plans):
    with pytest.raises(ValidationError):
        configuration(metric_collection_plans=plans)


def test_metric_storage_native_age_caps_exact_account_and_portal_isolation(
    portal, monkeypatch, isolated_operation_storage
):
    monkeypatch.setattr(MetricCollectionRepository, "ACTOR_CAP", 2)
    clock = ManualClock(datetime.now(UTC))
    owner, case_changed, foreign = (
        Actor.of(PORTAL, OWNER),
        Actor.of(PORTAL, "Fixture-owner"),
        Actor.of("https://foreign.test/portal", OWNER),
    )

    async def run():
        async with native_runtime(configuration(), portal, clock=clock) as (
            operations,
            database,
            host,
            connector,
            agent,
        ):
            storage = MetricCollectionStorage(operations.database, clock=clock)
            report = DatabaseMetricResult(
                source_ref=COMPLETE,
                engine="postgresql",
                checked_at=clock.now(),
                sampled_at=clock.now(),
                complete=True,
                availability="available",
                metrics=[DatabaseMetric(name="deadlocks", value=0, unit="events", kind="counter")],
            )
            for actor in (owner, case_changed, foreign):
                await storage.save(actor, report, source_fingerprint="f" * 64, confirm=lambda: None)
            clock.advance(1)
            await storage.save(owner, report, source_fingerprint="f" * 64, confirm=lambda: None)
            clock.advance(1)
            latest = await storage.save(owner, report, source_fingerprint="f" * 64, confirm=lambda: None)
            assert table(
                isolated_operation_storage,
                "SELECT count(*) FROM metric_collections WHERE portal = 'https://example.test/portal' AND actor_key = 'fixture-owner'",
            ) == [(2,)]
            assert (
                await storage.latest(
                    owner, "database", COMPLETE, source_fingerprint="f" * 64, confirm=lambda: None
                )
            ).id == latest.id
            assert (
                await storage.latest(
                    case_changed, "database", COMPLETE, source_fingerprint="f" * 64, confirm=lambda: None
                )
            ).id != latest.id
            assert (
                await storage.latest(
                    foreign, "database", COMPLETE, source_fingerprint="f" * 64, confirm=lambda: None
                )
            ).id != latest.id
            clock.advance(14 * 86400 + 1)
            assert (
                await storage.latest(
                    owner, "database", COMPLETE, source_fingerprint="f" * 64, confirm=lambda: None
                )
                is None
            )

    asyncio.run(run())


def test_metric_storage_omits_old_iis_records_and_preserves_zero_current_values(portal):
    async def run():
        async with native_runtime(configuration(), portal) as (operations, database, host, connector, agent):
            telemetry = fixture_telemetry()
            file = telemetry.iis.files[0]
            old = file.records[0].model_copy(update={"timestamp": datetime.now(UTC) - timedelta(days=15)})
            file = file.model_copy(update={"records": (old, *file.records[1:])})
            telemetry = telemetry.model_copy(
                update={"iis": telemetry.iis.model_copy(update={"files": (file,)})}
            )
            report = HostMetricResult(
                source_ref=COMPLETE_SOURCE,
                checked_at=datetime.now(UTC),
                sampled_at=telemetry.checked_at,
                complete=True,
                availability="available",
                telemetry=telemetry,
            )
            saved = await MetricCollectionStorage(operations.database).save(
                Actor.of(PORTAL, OWNER), report, source_fingerprint="f" * 64, confirm=lambda: None
            )
            assert not saved.report.complete and saved.report.availability == "partial"
            assert len(saved.report.telemetry.iis.files[0].records) == 2
            assert saved.report.telemetry.iis.files[0].records[0].duration_ms == 0
            assert saved.report.telemetry.iis.files[0].completeness == "partial"
            assert any("Retention omitted" in limitation for limitation in saved.limitations)
            assert report.complete and len(report.telemetry.iis.files[0].records) == 3

    asyncio.run(run())


def test_competing_metric_workers_dispatch_one_occurrence_and_retain_one_snapshot_per_source(
    portal, isolated_operation_storage
):
    config = configuration()
    clock = ManualClock(datetime.now(UTC))
    actor = Actor.of(PORTAL, OWNER)

    async def run():
        async with (
            native_runtime(config, portal, clock=clock) as (one, _, _, connector_one, agent_one),
            native_runtime(config, portal, clock=clock) as (two, _, _, connector_two, agent_two),
        ):
            schedule = await one.schedules.create(
                actor, ScheduleRequest(kind="metric_collection", interval_seconds=60, enabled=True)
            )
            clock.advance(3600)
            await asyncio.gather(one.worker.pump(), two.worker.pump())
            await asyncio.gather(settle(one.worker), settle(two.worker))
            jobs = (await one.jobs.page(actor, 1, 20)).jobs
            assert len(jobs) == 1 and jobs[0].status == "succeeded"
            assert jobs[0].schedule_id == schedule.id and len(jobs[0].result.collections) == 2
            assert len(connector_one.connections) + len(connector_two.connections) == 1
            assert len(agent_one.contacts) + len(agent_two.contacts) == 1
            assert table(
                isolated_operation_storage, "SELECT kind, count(*) FROM metric_collections GROUP BY kind"
            ) == [("database", 1), ("host", 1)]
            assert table(
                isolated_operation_storage, "SELECT count(*), count(DISTINCT job_id) FROM traces"
            ) == [(1, 1)]

    asyncio.run(run())


@pytest.mark.parametrize("kind", ["database", "host"])
def test_remapped_native_alias_cannot_return_previous_physical_source_snapshot(portal, kind):
    async def run():
        async with metric_console(configuration(), portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            await collect(app.state.operations)
            source = COMPLETE if kind == "database" else COMPLETE_SOURCE
            before = await client.get(
                "/api/monitoring/metric-latest", params={"kind": kind, "source": source}
            )
            old = before.json()
            assert old is not None and old["report"]["complete"]
            native = app.state.database_metrics if kind == "database" else app.state.host_metrics
            configured = native._sources[source]
            changed = configured.connection.model_copy(
                update={"database": MISSING}
                if kind == "database"
                else {"base_url": "https://replacement-agent.fixture.test"}
            )
            native._sources[source] = configured.model_copy(update={"connection": changed})
            after = await client.get("/api/monitoring/metric-latest", params={"kind": kind, "source": source})
            assert after.status_code == 200 and after.json() is None
            # Namespace comes from the injected runtime rather than unchanged root
            # settings. The authorized retained lookup makes no native request.
            assert len(connector.connections) == len(agent.contacts) == 1
            if kind == "database":
                await collect(app.state.operations)
                replacement = (
                    await client.get("/api/monitoring/metric-latest", params={"kind": kind, "source": source})
                ).json()
                assert replacement["id"] != old["id"] and not replacement["report"]["complete"]
                counter = next(
                    metric
                    for metric in replacement["report"]["metrics"]
                    if metric["name"] == "transactions_committed"
                )
                assert counter["value"] is None

    asyncio.run(run())


def test_connection_credential_rotation_preserves_same_physical_source_namespace(portal):
    async def run():
        async with metric_console(configuration(), portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            await collect(app.state.operations)
            for kind, source, native, replacement in (
                (
                    "database",
                    COMPLETE,
                    app.state.database_metrics,
                    {"password": SecretStr("replacement-synthetic-database-password")},
                ),
                (
                    "host",
                    COMPLETE_SOURCE,
                    app.state.host_metrics,
                    {"read_key": SecretStr("replacement-synthetic-agent-read-key-value")},
                ),
            ):
                old = (
                    await client.get("/api/monitoring/metric-latest", params={"kind": kind, "source": source})
                ).json()
                configured = native._sources[source]
                native._sources[source] = configured.model_copy(
                    update={"connection": configured.connection.model_copy(update=replacement)}
                )
                latest = (
                    await client.get("/api/monitoring/metric-latest", params={"kind": kind, "source": source})
                ).json()
                assert latest["id"] == old["id"]
                assert "source_fingerprint" not in latest
            assert len(connector.connections) == len(agent.contacts) == 1

    asyncio.run(run())


def test_remapping_source_during_held_native_read_rolls_back_snapshot(portal, isolated_operation_storage):
    async def run():
        config = configuration()
        config.metric_collection_plans = [
            plan for plan in config.metric_collection_plans if plan.kind == "host"
        ]
        agent = HeldAgent()
        async with native_runtime(config, portal, agent=agent) as (
            operations,
            database,
            host,
            connector,
            agent,
        ):
            queued = await operations.jobs.create(Actor.of(PORTAL, OWNER), "metric_collection")
            await operations.worker.pump()
            async with asyncio.timeout(3):
                await agent.arrived.wait()
            configured = host._sources[COMPLETE_SOURCE]
            host._sources[COMPLETE_SOURCE] = configured.model_copy(
                update={
                    "connection": configured.connection.model_copy(
                        update={"base_url": "https://replacement-agent.fixture.test"}
                    )
                }
            )
            agent.release.set()
            await settle(operations.worker)
            job = next(
                job
                for job in (await operations.jobs.page(Actor.of(PORTAL, OWNER), 1, 20)).jobs
                if job.id == queued.id
            )
            assert job.status == "failed" and not job.result.collections
            assert table(isolated_operation_storage, "SELECT count(*) FROM metric_collections") == [(0,)]

    asyncio.run(run())


def test_recovered_old_worker_cannot_commit_snapshot_after_held_native_read(
    portal, isolated_operation_storage
):
    async def run():
        config = configuration()
        config.metric_collection_plans = [
            plan for plan in config.metric_collection_plans if plan.kind == "host"
        ]
        clock = ManualClock(datetime.now(UTC))
        timing = WorkerTiming(heartbeat_seconds=30, lease_seconds=5)
        agent = HeldAgent()
        async with (
            native_runtime(config, portal, agent=agent, clock=clock, timing=timing) as (old, _, _, _, _),
            native_runtime(config, portal, clock=clock, timing=timing) as (replacement, _, _, _, _),
        ):
            actor = Actor.of(PORTAL, OWNER)
            original = await old.jobs.create(actor, "metric_collection")
            await old.worker.pump()
            async with asyncio.timeout(3):
                await agent.arrived.wait()
            clock.advance(6)
            await replacement.worker.pump()
            await settle(replacement.worker)
            jobs = (await replacement.jobs.page(actor, 1, 20)).jobs
            interrupted = next(job for job in jobs if job.id == original.id)
            retried = next(job for job in jobs if job.id != original.id)
            assert interrupted.status == "interrupted" and retried.status == "succeeded"
            saved = retried.result.collections[0].collection_id
            agent.release.set()
            await settle(old.worker)
            assert table(isolated_operation_storage, "SELECT id FROM metric_collections") == [(saved,)]
            after = (await replacement.jobs.page(actor, 1, 20)).jobs
            assert next(job for job in after if job.id == original.id).status == "interrupted"
            assert next(job for job in after if job.id == retried.id).status == "succeeded"
            assert agent.closed.is_set()

    asyncio.run(run())


def test_expired_still_owned_metric_attempt_is_interrupted_and_replayable_without_snapshot(
    portal, isolated_operation_storage
):
    async def run():
        config = configuration()
        config.metric_collection_plans = [
            plan for plan in config.metric_collection_plans if plan.kind == "host"
        ]
        clock = ManualClock(datetime.now(UTC))
        # Controlled clock expiry occurs before a real-time heartbeat can renew.
        timing = WorkerTiming(heartbeat_seconds=30, lease_seconds=5)
        agent = HeldAgent()
        async with native_runtime(config, portal, agent=agent, clock=clock, timing=timing) as (
            operations,
            _,
            _,
            _,
            _,
        ):
            actor = Actor.of(PORTAL, OWNER)
            original = await operations.jobs.create(actor, "metric_collection")
            await operations.worker.pump()
            async with asyncio.timeout(3):
                await agent.arrived.wait()
            clock.advance(6)
            agent.release.set()
            await settle(operations.worker)
            jobs = (await operations.jobs.page(actor, 1, 20)).jobs
            interrupted = next(job for job in jobs if job.id == original.id)
            retry = next(job for job in jobs if job.id != original.id)
            assert interrupted.status == "interrupted" and "lease" in interrupted.message
            assert retry.status == "pending" and retry.attempt == 2
            assert table(isolated_operation_storage, "SELECT count(*) FROM metric_collections") == [(0,)]

    asyncio.run(run())
