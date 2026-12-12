"""Actual retained-history routes, sessions and storage; native peers stay synthetic."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.monitoring.hosts.database_models import MAX_COUNTER, DatabaseMetric, DatabaseMetricResult
from app.monitoring.hosts.host_models import HostMetricResult
from app.monitoring.metrics.metric_history_storage import MetricCaptureHistoryStorage
from app.monitoring.metrics.metric_storage import MetricCollectionStorage
from app.operations.records import Actor
from tests.fixture_database_metrics import COMPLETE
from tests.fixture_host_metrics import (
    COMPLETE_SOURCE,
    LATENCY_IDS,
    LATENCY_PRIVATE,
    NETWORK_GUIDS,
    NETWORK_IDS,
    fixture_telemetry,
)
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, sign_in, sign_out, table
from tests.test_monitoring_metric_collector import (
    OWNER,
    configuration,
    fingerprint,
    metric_console,
)
from tests.test_monitoring_metric_collector import (
    portal as portal,
)

ENDPOINT = "/api/monitoring/metric-history"
PRIVATE = "private-host.fixture.test/private-query-user"


def completed_hour():
    return datetime.now(UTC).replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)


def parameters(hour, *, kind="database", source=COMPLETE):
    return {"kind": kind, "source": source, "hour_start": hour.strftime("%Y-%m-%dT%H:00:00Z")}


async def save_capture(
    app,
    hour,
    *,
    kind="database",
    actor=None,
    network=False,
    disk_latency=False,
    handles=False,
    restart_indicators=False,
):
    operations = app.state.operations
    actor = actor or Actor.of(PORTAL, OWNER)
    sampled_at, checked_at = hour + timedelta(minutes=8), hour + timedelta(minutes=9)
    if kind == "database":
        report = DatabaseMetricResult(
            source_ref=COMPLETE,
            engine="postgresql",
            checked_at=checked_at,
            sampled_at=sampled_at,
            stats_reset_at=hour - timedelta(days=1),
            complete=False,
            availability="partial",
            message=PRIVATE,
            interpretation=[PRIVATE],
            metrics=[
                DatabaseMetric(
                    name="transactions_committed", value=MAX_COUNTER, unit="transactions", kind="counter"
                ),
                DatabaseMetric(name="deadlocks", value=0, unit="events", kind="counter"),
                DatabaseMetric(name="sessions_active", unit="sessions", kind="gauge", missing="not_reported"),
            ],
        )
    else:
        telemetry = fixture_telemetry(
            network=network,
            disk_latency=disk_latency,
            handles=handles,
            restart_indicators=restart_indicators,
        )
        iis = telemetry.iis.model_copy(
            update={
                "checked_at": sampled_at,
                "files": tuple(
                    file.model_copy(
                        update={
                            "records": tuple(
                                record.model_copy(update={"timestamp": sampled_at - timedelta(minutes=5)})
                                for record in file.records
                            )
                        }
                    )
                    for file in telemetry.iis.files
                ),
            }
        )
        telemetry = telemetry.model_copy(
            update={
                "checked_at": sampled_at,
                "windows": telemetry.windows.model_copy(update={"checked_at": sampled_at}),
                "iis": iis,
            }
        )
        report = HostMetricResult(
            source_ref=COMPLETE_SOURCE,
            checked_at=checked_at,
            sampled_at=sampled_at,
            complete=True,
            availability="available",
            message=PRIVATE,
            telemetry=telemetry,
        )
    identity = fingerprint(operations, kind, report.source_ref)
    saved = await MetricCollectionStorage(
        operations.database, clock=ManualClock(hour + timedelta(minutes=10))
    ).save(actor, report, source_fingerprint=identity, confirm=lambda: None)
    return saved, identity


def assert_private_read(response):
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert "x-console-trace-id" not in response.headers
    for private in (
        PRIVATE,
        "source_fingerprint",
        "synthetic.invalid",
        "synthetic-database-reader",
        "complete-agent.fixture.test",
        "fixture-private",
        "fixture-user",
        "resource-f1000001",
        "resource-f2000001",
        "iis",
        "disks",
    ):
        assert private not in response.text


@pytest.mark.parametrize("kind", ["database", "host"])
def test_history_returns_capture_projection_without_native_reads_or_session_activity(
    portal, isolated_operation_storage, monkeypatch, kind
):
    async def run():
        async with metric_console(configuration(), portal) as (app, connector, agent), browser(app) as client:
            hour = completed_hour()
            saved, identity = await save_capture(app, hour, kind=kind)
            await sign_in(client, OWNER)
            store = app.state.auth_service._store
            record = store.find(client.cookies[COOKIE])
            last_seen = record.last_seen
            monkeypatch.setattr(store, "_clock", lambda: last_seen + 30)
            contacts = len(portal.calls)
            response = await client.get(ENDPOINT, params=parameters(hour, kind=kind, source=saved.source))
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["selection_axis"] == "collected_at" and body["coverage"] == "not_established"
            assert len(body["snapshots"]) == 1
            capture = body["snapshots"][0]
            assert capture["id"] == saved.id
            assert capture["collected_at"] == saved.collected_at.isoformat().replace("+00:00", "Z")
            assert capture["sampled_at"] != capture["collected_at"]
            if kind == "database":
                metrics = {metric["name"]: metric for metric in capture["database_metrics"]}
                assert metrics["transactions_committed"]["exact_value"] == str(MAX_COUNTER)
                assert metrics["deadlocks"]["value"] == 0
                assert metrics["sessions_active"]["value"] is None
                assert metrics["sessions_active"]["missing"] == "not_reported"
                assert capture["database_engine"] == "postgresql"
                assert capture["database_scope"] == "connected_database"
                assert capture["stats_reset_at"] is not None
                assert capture["windows"] is None and not capture["source_complete"]
            else:
                assert capture["database_metrics"] == []
                assert (
                    capture["database_engine"]
                    is capture["database_scope"]
                    is capture["stats_reset_at"]
                    is None
                )
                assert capture["windows"]["cpu"]["utilization_percent"] == 36
                assert capture["windows"]["memory"]["used_bytes"] == 8 * 1024**3
            assert identity not in response.text
            assert_private_read(response)
            assert record.last_seen == last_seen
            assert len(portal.calls) == contacts and not connector.connections and not agent.contacts
            assert table(isolated_operation_storage, "SELECT count(*) FROM traces") == [(0,)]

    asyncio.run(run())


def test_host_capture_projects_exact_network_text_for_configured_aliases_only(
    portal, isolated_operation_storage
):
    async def run():
        async with metric_console(configuration(), portal) as (app, connector, agent), browser(app) as client:
            hour = completed_hour()
            saved, _ = await save_capture(app, hour, kind="host", network=True)
            await sign_in(client, OWNER)
            response = await client.get(ENDPOINT, params=parameters(hour, kind="host", source=saved.source))
            assert response.status_code == 200, response.text
            [capture] = response.json()["snapshots"]
            first, second = capture["windows"]["network"]
            assert first["resource_id"] == NETWORK_IDS[0] and first["received_bytes"] == str(2**64 - 1)
            assert first["sent_bytes"] == "0" and first["counter_semantics"] == "native_cumulative_counter"
            assert second["completeness"] == "complete" and second["sent_bytes"] == "2048"
            assert all(str(guid) not in response.text for guid in NETWORK_GUIDS)
            assert_private_read(response)
            assert not agent.contacts

    asyncio.run(run())


def test_host_capture_projects_exact_latency_counts_without_native_volume_identity(
    portal, isolated_operation_storage
):
    async def run():
        async with metric_console(configuration(), portal) as (app, connector, agent), browser(app) as client:
            hour = completed_hour()
            saved, _ = await save_capture(app, hour, kind="host", disk_latency=True)
            await sign_in(client, OWNER)
            response = await client.get(ENDPOINT, params=parameters(hour, kind="host", source=saved.source))
            assert response.status_code == 200, response.text
            [capture] = response.json()["snapshots"]
            measured, idle = capture["windows"]["disk_latency"]
            assert measured["resource_id"] == LATENCY_IDS[0] and measured["completed_writes"] == str(
                2**53 + 1
            )
            assert measured["read_latency_ms"] == 2.5 and measured["window_seconds"] == 4.0
            assert idle["read_latency_ms"] == 0.0 and idle["write_latency_ms"] is None
            assert idle["issues"][0]["code"] == "no_completed_writes"
            assert all(private.lower() not in response.text.lower() for private in LATENCY_PRIVATE)
            assert_private_read(response)
            assert not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize("username", [OWNER, "fixture-reader"])
def test_current_exact_source_grant_precedes_configuration_and_storage(portal, monkeypatch, username):
    async def run():
        config = configuration()
        async with metric_console(config, portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, username)
            if username == OWNER:
                config.database_metric_read_grants = []

            def forbidden(*args, **kwargs):
                raise AssertionError("A denied history request reached credential configuration or SQL.")

            with monkeypatch.context() as patch:
                patch.setattr(app.state.database_metrics, "configuration", forbidden)
                patch.setattr(app.state.operations.database, "transaction", forbidden)
                response = await client.get(ENDPOINT, params=parameters(completed_hour()))
            assert response.status_code == 403 and response.json()["code"] == "METRIC_COLLECTION_GRANT"
            assert "snapshots" not in response.json()
            assert_private_read(response)
            assert not connector.connections and not agent.contacts

    asyncio.run(run())


def test_history_is_exact_account_and_tenant_private_but_survives_owner_relogin(portal):
    async def run():
        config = configuration()
        config.database_metric_read_grants = [
            *config.database_metric_read_grants,
            config.database_metric_read_grants[0].model_copy(update={"username": "Fixture-owner"}),
        ]
        async with metric_console(config, portal) as (app, connector, agent), browser(app) as client:
            hour = completed_hour()
            own, _ = await save_capture(app, hour)
            differently_cased, _ = await save_capture(app, hour, actor=Actor.of(PORTAL, "Fixture-owner"))
            foreign, _ = await save_capture(app, hour, actor=Actor.of("https://foreign.test/portal", OWNER))
            for username, expected in ((OWNER, own), ("Fixture-owner", differently_cased), (OWNER, own)):
                await sign_in(client, username)
                response = await client.get(ENDPOINT, params=parameters(hour))
                assert response.status_code == 200, response.text
                assert [capture["id"] for capture in response.json()["snapshots"]] == [expected.id]
                assert foreign.id not in response.text
                await sign_out(client)
            assert not connector.connections and not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize("kind", ["database", "host"])
def test_remapped_source_with_same_alias_cannot_return_previous_capture(portal, kind):
    async def run():
        async with metric_console(configuration(), portal) as (app, connector, agent), browser(app) as client:
            hour = completed_hour()
            saved, _ = await save_capture(app, hour, kind=kind)
            await sign_in(client, OWNER)
            native = app.state.database_metrics if kind == "database" else app.state.host_metrics
            configured = native._sources[saved.source]
            changed = (
                {"database": "replacement-private-database"}
                if kind == "database"
                else {"base_url": "https://replacement-agent.fixture.test"}
            )
            native._sources[saved.source] = configured.model_copy(
                update={"connection": configured.connection.model_copy(update=changed)}
            )
            response = await client.get(ENDPOINT, params=parameters(hour, kind=kind, source=saved.source))
            assert response.status_code == 200 and response.json()["snapshots"] == []
            assert saved.id not in response.text
            assert not connector.connections and not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["before_read", "after_read"])
@pytest.mark.parametrize("ending", ["grant", "source", "sign_out", "expiry"])
def test_revocation_or_source_change_across_storage_await_withholds_captures(
    portal, monkeypatch, phase, ending
):
    async def run():
        config = configuration()
        async with metric_console(config, portal) as (app, connector, agent), browser(app) as client:
            hour = completed_hour()
            saved, _ = await save_capture(app, hour)
            await sign_in(client, OWNER)
            reached, release = asyncio.Event(), asyncio.Event()
            original = MetricCaptureHistoryStorage.read

            async def held(storage, *args, **kwargs):
                if phase == "after_read":
                    result = await original(storage, *args, **kwargs)
                reached.set()
                await release.wait()
                return result if phase == "after_read" else await original(storage, *args, **kwargs)

            monkeypatch.setattr(MetricCaptureHistoryStorage, "read", held)
            task = asyncio.create_task(client.get(ENDPOINT, params=parameters(hour)))
            try:
                async with asyncio.timeout(3):
                    await reached.wait()
                if ending == "grant":
                    config.database_metric_read_grants = []
                elif ending == "source":
                    native = app.state.database_metrics
                    configured = native._sources[COMPLETE]
                    native._sources[COMPLETE] = configured.model_copy(
                        update={
                            "connection": configured.connection.model_copy(update={"database": "changed"})
                        }
                    )
                elif ending == "sign_out":
                    await sign_out(client)
                else:
                    store = app.state.auth_service._store
                    current = store._clock()
                    monkeypatch.setattr(store, "_clock", lambda: current + store.IDLE_SECONDS + 1)
                release.set()
                response = await asyncio.wait_for(task, 3)
                assert response.status_code == (403 if ending in ("grant", "source") else 401)
                assert "snapshots" not in response.json() and saved.id not in response.text
                if ending == "source":
                    assert response.json()["code"] == "METRIC_SOURCE_CHANGED"
                assert_private_read(response)
                assert not connector.connections and not agent.contacts
            finally:
                release.set()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("state", ["anonymous", "preauth", "forged", "expired"])
def test_missing_or_expired_session_refuses_before_storage(portal, monkeypatch, state):
    async def run():
        async with (
            metric_console(configuration(), portal) as (app, connector, agent),
            browser(app, "forged-history-session" if state == "forged" else None) as client,
        ):
            if state == "preauth":
                await client.get("/api/auth/session")
            elif state == "expired":
                await sign_in(client, OWNER)
                store = app.state.auth_service._store
                record = store.find(client.cookies[COOKIE])
                monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS)

            def forbidden(*args, **kwargs):
                raise AssertionError("Unauthenticated history request reached SQL.")

            contacts = len(portal.calls)
            with monkeypatch.context() as patch:
                patch.setattr(app.state.operations.database, "transaction", forbidden)
                response = await client.get(ENDPOINT, params=parameters(completed_hour()))
            assert response.status_code == (403 if state in ("anonymous", "preauth") else 401)
            assert "snapshots" not in response.json()
            assert_private_read(response)
            assert len(portal.calls) == contacts and not connector.connections and not agent.contacts

    asyncio.run(run())


@pytest.mark.parametrize(
    "invalid",
    ["missing", "kind", "source", "unknown", "duplicate", "naive", "offset", "unaligned", "current", "old"],
)
def test_invalid_or_unbounded_queries_are_generic_and_never_reach_storage(portal, monkeypatch, invalid):
    async def run():
        async with metric_console(configuration(), portal) as (app, connector, agent), browser(app) as client:
            await sign_in(client, OWNER)
            hour = completed_hour()
            params = parameters(hour)
            if invalid == "missing":
                params.pop("source")
            elif invalid == "kind":
                params["kind"] = PRIVATE
            elif invalid == "source":
                params["source"] = "https://private.invalid/path?password=private-sensitive"
            elif invalid == "unknown":
                params["url"] = "https://private.invalid/path?password=private-sensitive"
            elif invalid == "duplicate":
                params = [*params.items(), ("source", PRIVATE)]
            elif invalid == "naive":
                params["hour_start"] = hour.replace(tzinfo=None).isoformat()
            elif invalid == "offset":
                params["hour_start"] = hour.strftime("%Y-%m-%dT%H:00:00+01:00")
            elif invalid == "unaligned":
                params["hour_start"] = (hour + timedelta(minutes=1)).isoformat()
            else:
                params["hour_start"] = parameters(
                    hour + timedelta(hours=1) if invalid == "current" else hour - timedelta(days=15)
                )["hour_start"]

            def forbidden(*args, **kwargs):
                raise AssertionError("Invalid history query reached SQL.")

            with monkeypatch.context() as patch:
                patch.setattr(app.state.operations.database, "transaction", forbidden)
                response = await client.get(ENDPOINT, params=params)
            assert response.status_code == 422 and response.json()["code"] == "INVALID_INPUT"
            assert "snapshots" not in response.json()
            assert "private.invalid" not in response.text and "private-sensitive" not in response.text
            assert_private_read(response)
            assert not connector.connections and not agent.contacts

    asyncio.run(run())
