"""Synthetic browser data exercises production authorization, plans and safe metric projection."""

import asyncio

import pytest

from app.monitoring.hosts.database_models import MAX_COUNTER
from app.monitoring.hosts.database_queries import POSTGRES_SETUP_SQL
from app.monitoring.hosts.database_service import DatabaseReadDenied
from tests.fixture_database_metrics import COMPLETE, MISSING, RESET, DatabaseMetricsFixture
from tests.operations_support import PORTAL, FakePortal, browser, console, route_outbound, sign_in


def test_ui_database_fixture_preserves_exact_grants_and_denied_actor_zero_contact():
    async def run():
        fixture = DatabaseMetricsFixture(PORTAL, "http://127.0.0.1:5173")
        owner = fixture.runtime.actor(PORTAL, "fixture-owner")
        reader = fixture.runtime.actor(PORTAL, "fixture-reader")
        assert [source.key for source in fixture.runtime.catalog(owner, confirm=lambda: None).sources] == [
            COMPLETE,
            MISSING,
            RESET,
        ]
        assert [source.key for source in fixture.runtime.catalog(reader, confirm=lambda: None).sources] == [
            MISSING
        ]
        assert fixture.connector.connections == []
        for actor in (
            reader,
            fixture.runtime.actor(PORTAL, "Fixture-owner"),
            fixture.runtime.actor("https://other.fixture.test/portal", "fixture-owner"),
        ):
            with pytest.raises(DatabaseReadDenied):
                await fixture.runtime.read(COMPLETE, actor, confirm=lambda: None)
        assert fixture.connector.connections == []

    asyncio.run(run())


def test_ui_database_fixture_runs_real_plans_for_precision_missing_and_reset_cases():
    async def run():
        fixture = DatabaseMetricsFixture(PORTAL, "http://127.0.0.1:5173")
        actor = fixture.runtime.actor(PORTAL, "fixture-owner")
        complete = await fixture.runtime.read(COMPLETE, actor, confirm=lambda: None)
        missing = await fixture.runtime.read(MISSING, actor, confirm=lambda: None)
        reset = await fixture.runtime.read(RESET, actor, confirm=lambda: None)
        complete_metrics = {metric.name: metric for metric in complete.metrics}
        missing_metrics = {metric.name: metric for metric in missing.metrics}
        reset_metrics = {metric.name: metric for metric in reset.metrics}
        assert complete.complete and complete_metrics["transactions_committed"].exact_value == str(
            MAX_COUNTER
        )
        assert complete_metrics["transactions_committed"].kind == "counter"
        assert complete_metrics["database_size_bytes"].unit == "bytes"
        assert not missing.complete and missing.availability == "partial" and missing.stats_reset_at is None
        assert (
            missing_metrics["transactions_committed"].value is None
            and missing_metrics["transactions_committed"].missing == "not_reported"
        )
        assert missing_metrics["disk_blocks_read"].exact_value is None
        assert reset.complete and reset_metrics["transactions_committed"].exact_value == "5"
        assert reset.stats_reset_at > complete.stats_reset_at
        assert 0 < (reset.sampled_at - reset.stats_reset_at).total_seconds() <= 6
        assert len(fixture.connector.connections) == 3
        assert all(
            connection.closed and connection.commands == list(POSTGRES_SETUP_SQL)
            for connection in fixture.connector.connections
        )
        for result in (complete, missing, reset):
            assert result.source_ref.startswith("synthetic-db-")
            assert not any(
                text in result.model_dump_json()
                for text in (
                    "synthetic.invalid",
                    "synthetic-database-only-credential",
                    "synthetic-database-reader",
                )
            )

    asyncio.run(run())


def test_actual_database_api_projects_synthetic_browser_fixture_with_account_switch(monkeypatch):
    portal = FakePortal()
    route_outbound(monkeypatch, portal)

    async def run():
        async with console() as app:
            fixture = DatabaseMetricsFixture(PORTAL, "http://127.0.0.1:5173")
            app.state.database_metrics = fixture.runtime
            async with browser(app) as anonymous:
                assert (await anonymous.get("/api/monitoring/database-sources")).status_code == 403
                assert not fixture.connector.connections
            async with browser(app) as owner:
                await sign_in(owner, "fixture-owner")
                catalog = (await owner.get("/api/monitoring/database-sources")).json()
                assert [source["key"] for source in catalog["sources"]] == [COMPLETE, MISSING, RESET]
                full = await owner.get("/api/monitoring/database-metrics", params={"source": COMPLETE})
                assert full.status_code == 200 and full.json()["complete"]
                committed = next(
                    metric for metric in full.json()["metrics"] if metric["name"] == "transactions_committed"
                )
                assert committed["exact_value"] == str(MAX_COUNTER)
            async with browser(app) as reader:
                await sign_in(reader, "fixture-reader")
                catalog = (await reader.get("/api/monitoring/database-sources")).json()
                assert [source["key"] for source in catalog["sources"]] == [MISSING]
                count = len(fixture.connector.connections)
                assert (
                    await reader.get("/api/monitoring/database-metrics", params={"source": COMPLETE})
                ).status_code == 403
                assert len(fixture.connector.connections) == count
                response = await reader.get("/api/monitoring/database-metrics", params={"source": MISSING})
                assert response.status_code == 200 and response.json()["availability"] == "partial"

    asyncio.run(run())
