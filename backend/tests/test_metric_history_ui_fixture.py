"""Opt-in fixture uses actual sessions, capture routes and isolated migrated retained storage."""

import asyncio
from datetime import datetime, timedelta

import pytest
from sqlalchemy import select

from app.monitoring.hosts.database_models import MAX_COUNTER, DatabaseMetric, DatabaseMetricResult
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.metrics.metric_collector_models import MetricCollectionPlan
from app.monitoring.metrics.metric_storage import MetricCollectionStorage
from app.operations.records import Actor
from app.storage.schema import metric_collections
from tests import fixture_metric_history, ui_fixture
from tests.fixture_database_metrics import COMPLETE
from tests.fixture_host_metrics import COMPLETE_SOURCE
from tests.fixture_metric_history import (
    METRIC_HISTORY_FIXTURE_LABEL,
    completed_capture_start,
    seed_metric_history,
)
from tests.operations_support import ManualClock, browser, table
from tests.test_usage_comparison_ui_fixture import sign_in

ENDPOINT = "/api/monitoring/metric-history"


@pytest.fixture
def synthetic_captures(monkeypatch):
    start = completed_capture_start()
    monkeypatch.setattr(fixture_metric_history, "completed_capture_start", lambda now=None: start)
    monkeypatch.setenv("CONSOLE_FIXTURE_METRIC_HISTORY", "true")
    for flag in (
        "CONSOLE_FIXTURE_USAGE_COMPARISON",
        "CONSOLE_FIXTURE_LOG_CONTEXT",
        "CONSOLE_FIXTURE_LOG_DEBUG",
        "CONSOLE_FIXTURE_SERVICE_PROBES",
    ):
        monkeypatch.delenv(flag, raising=False)
    calls = []
    original = ui_fixture.handler

    def record(request):
        calls.append(request)
        return original(request)

    monkeypatch.setattr(ui_fixture, "handler", record)
    return start, calls


def selection(start, kind="database", source=COMPLETE):
    return {"kind": kind, "source": source, "hour_start": start.isoformat()}


async def saved_rows(database):
    async with database.transaction() as session:
        return (await session.execute(select(metric_collections).order_by(metric_collections.c.id))).all()


def test_enabled_fixture_lists_safe_synthetic_captures_with_independent_native_times(synthetic_captures):
    start, calls = synthetic_captures
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as reader:
            await sign_in(owner)
            await sign_in(reader, "fixture-reader")
            calls.clear()
            database = await owner.get(ENDPOINT, params=selection(start))
            host = await owner.get(ENDPOINT, params=selection(start, "host", COMPLETE_SOURCE))
            assert database.status_code == host.status_code == 200
            assert database.headers["cache-control"] == host.headers["cache-control"] == "no-store"
            assert calls == [] and app.state.performance_probe_fixture.requests == ()
            for response in (database, host):
                body = response.json()
                assert body["selection_axis"] == "collected_at" and body["coverage"] == "not_established"
                assert len(body["snapshots"]) == 2
                assert datetime.fromisoformat(body["hour_start"]) == start
                assert datetime.fromisoformat(body["hour_end"]) == start + timedelta(hours=1)
                for snapshot in body["snapshots"]:
                    assert (
                        start <= datetime.fromisoformat(snapshot["collected_at"]) < start + timedelta(hours=1)
                    )
                    assert datetime.fromisoformat(snapshot["checked_at"]) < datetime.fromisoformat(
                        snapshot["collected_at"]
                    )
                    assert datetime.fromisoformat(snapshot["sampled_at"]) != datetime.fromisoformat(
                        snapshot["collected_at"]
                    )
                for excluded in (
                    "resource-",
                    "iis",
                    "disks",
                    "fixture-password",
                    "synthetic.invalid",
                    "stats source",
                    "read_key",
                    "source_fingerprint",
                ):
                    assert excluded not in response.text
            first_database = database.json()["snapshots"][0]
            assert datetime.fromisoformat(first_database["sampled_at"]) < start
            assert first_database["database_engine"] == "postgresql"
            assert first_database["database_scope"] == "connected_database"
            metrics = {metric["name"]: metric for metric in first_database["database_metrics"]}
            assert metrics["sessions_total"]["value"] == 0 and metrics["sessions_total"]["exact_value"] == "0"
            assert metrics["transactions_committed"]["value"] == MAX_COUNTER
            assert metrics["transactions_committed"]["exact_value"] == str(MAX_COUNTER)
            assert metrics["transactions_rolled_back"]["value"] is None
            assert metrics["transactions_rolled_back"]["missing"] == "not_reported"
            first_host, second_host = host.json()["snapshots"]
            assert datetime.fromisoformat(first_host["windows"]["checked_at"]) < start
            assert first_host["windows"]["cpu"]["utilization_percent"] == 0
            assert second_host["windows"]["cpu"]["utilization_percent"] is None
            assert second_host["windows"]["cpu"]["issues"][0]["code"] == "first_cpu_sample"
            assert not second_host["source_complete"]
            assert second_host["database_metrics"] == [] and second_host["stats_reset_at"] is None
            for kind, source in (("database", COMPLETE), ("host", COMPLETE_SOURCE)):
                denied = await reader.get(ENDPOINT, params=selection(start, kind, source))
                assert denied.status_code == 403 and denied.json()["code"] == "METRIC_COLLECTION_GRANT"
            assert calls == []
            listing = await owner.get("/api/traces")
            assert listing.status_code == 200 and METRIC_HISTORY_FIXTURE_LABEL in listing.json()["scope"]
            rows = await saved_rows(app.state.operations.database)
            assert len(rows) == 4
            for row in rows:
                plan = MetricCollectionPlan(kind=row.kind, source=row.source)
                fingerprint = app.state.operations.metric_sources.fingerprint(
                    Actor.of(ui_fixture.PORTAL, "fixture-owner"), plan, confirm=lambda: None
                )
                assert row.portal == ui_fixture.PORTAL and row.actor_key == "fixture-owner"
                assert row.source_fingerprint == fingerprint
                assert row.source_fingerprint not in database.text + host.text

    asyncio.run(run())


def test_seed_and_history_reads_never_contact_native_metric_readers(synthetic_captures, monkeypatch):
    start, calls = synthetic_captures
    app = ui_fixture.app
    monkeypatch.setenv("CONSOLE_FIXTURE_METRIC_HISTORY", "false")

    async def unexpected(*args, **kwargs):
        raise AssertionError("Synthetic capture seeding and retained reads must not sample native sources.")

    monkeypatch.setattr(DatabaseMetricRuntime, "read", unexpected)
    monkeypatch.setattr(HostMetricRuntime, "read", unexpected)

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            calls.clear()
            assert await saved_rows(app.state.operations.database) == []
            await seed_metric_history(app.state.operations)
            assert len(await saved_rows(app.state.operations.database)) == 4
            for kind, source in (("database", COMPLETE), ("host", COMPLETE_SOURCE)):
                response = await owner.get(ENDPOINT, params=selection(start, kind, source))
                assert response.status_code == 200 and len(response.json()["snapshots"]) == 2
            assert calls == []

    asyncio.run(run())


def test_fixture_restart_preserves_saved_ids_and_captured_corrections(synthetic_captures):
    start, _ = synthetic_captures
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            operations = app.state.operations
            actor = Actor.of(ui_fixture.PORTAL, "fixture-owner")
            plan = MetricCollectionPlan(kind="database", source=COMPLETE)
            fingerprint = operations.metric_sources.fingerprint(actor, plan, confirm=lambda: None)
            captured_at = start + timedelta(minutes=50)
            report = DatabaseMetricResult(
                source_ref=COMPLETE,
                engine="postgresql",
                checked_at=captured_at,
                sampled_at=captured_at - timedelta(seconds=1),
                availability="available",
                complete=True,
                metrics=[DatabaseMetric(name="sessions_total", value=7, unit="sessions", kind="gauge")],
            )
            await MetricCollectionStorage(operations.database, clock=ManualClock(captured_at)).save(
                actor, report, source_fingerprint=fingerprint, confirm=lambda: None
            )
            before = await saved_rows(operations.database)
            await seed_metric_history(operations)
            assert await saved_rows(operations.database) == before
            response = await owner.get(ENDPOINT, params=selection(start))
            snapshots = response.json()["snapshots"]
            assert len(snapshots) == 3 and snapshots[-1]["database_metrics"][0]["value"] == 7
            ids = [snapshot["id"] for snapshot in snapshots]
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            assert await saved_rows(app.state.operations.database) == before
            response = await owner.get(ENDPOINT, params=selection(start))
            assert [snapshot["id"] for snapshot in response.json()["snapshots"]] == ids
            assert response.json()["snapshots"][-1]["database_metrics"][0]["value"] == 7

    asyncio.run(run())


@pytest.mark.parametrize("flag", [None, "false", "TRUE", "1"])
def test_fixture_capture_seed_requires_exact_true(monkeypatch, isolated_operation_storage, flag):
    if flag is None:
        monkeypatch.delenv("CONSOLE_FIXTURE_METRIC_HISTORY", raising=False)
    else:
        monkeypatch.setenv("CONSOLE_FIXTURE_METRIC_HISTORY", flag)
    for other in (
        "CONSOLE_FIXTURE_USAGE_COMPARISON",
        "CONSOLE_FIXTURE_LOG_CONTEXT",
        "CONSOLE_FIXTURE_LOG_DEBUG",
        "CONSOLE_FIXTURE_SERVICE_PROBES",
    ):
        monkeypatch.delenv(other, raising=False)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            assert table(isolated_operation_storage, "SELECT count(*) FROM metric_collections") == [(0,)]
            assert table(isolated_operation_storage, "SELECT count(*) FROM usage_history_series") == [(0,)]
            await sign_in(owner)
            response = await owner.get(ENDPOINT, params=selection(completed_capture_start()))
            assert response.status_code == 200 and response.json()["snapshots"] == []
            traces = (await owner.get("/api/traces")).json()
            assert METRIC_HISTORY_FIXTURE_LABEL not in traces["scope"]
            reports = await owner.get("/api/monitoring/reports", params={"source": "fixture-hosting"})
            assert reports.status_code == 200 and len(reports.json()["reports"]) == 2
            assert not app.state.log_debug_fixture.enabled

    asyncio.run(run())


def test_capture_fixture_and_usage_comparison_enable_independently(
    synthetic_captures, monkeypatch, isolated_operation_storage
):
    start, _ = synthetic_captures
    monkeypatch.setenv("CONSOLE_FIXTURE_USAGE_COMPARISON", "true")
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner)
            response = await owner.get(ENDPOINT, params=selection(start))
            assert response.status_code == 200 and len(response.json()["snapshots"]) == 2
            assert table(isolated_operation_storage, "SELECT count(*) FROM metric_collections") == [(4,)]
            assert table(isolated_operation_storage, "SELECT count(*) FROM usage_history_series")[0][0] > 0
            reports = await owner.get("/api/monitoring/reports", params={"source": "fixture-hosting"})
            assert reports.status_code == 200 and len(reports.json()["reports"]) == 2

    asyncio.run(run())
