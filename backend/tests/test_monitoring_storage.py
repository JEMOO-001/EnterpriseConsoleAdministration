"""Real migrated storage retains private snapshots with native-time cutoffs and rollback."""

import asyncio
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.clients.sharing import PortalAuthenticationError
from app.monitoring.models import LogInspection
from app.monitoring.storage import CollectionRepository, CollectionStorage
from app.monitoring.usage.usage_models import UsagePoint, UsageReportResult, UsageSeries
from app.operations.records import Actor
from app.storage.schema import monitoring_collections
from tests.operations_support import ManualClock, browser, console, sign_in
from tests.test_monitoring_api import portal, window  # noqa: F401

pytestmark = pytest.mark.usefixtures("portal")


def metric_report(clock):
    return UsageReportResult(
        target="gis",
        checked_at=clock.now(),
        complete=True,
        series=[
            UsageSeries(
                resource_ref="resource-" + "a" * 16,
                metric="RequestCount",
                unit="requests",
                points=[
                    UsagePoint(end_at=clock.now() - timedelta(days=10), value=2),
                    UsagePoint(end_at=clock.now(), value=None, missing="not_reported"),
                ],
            )
        ],
    )


def test_latest_route_survives_restart_and_is_private_to_exact_actor():
    async def run():
        async with console() as app, browser(app) as alice:
            await sign_in(alice)
            response = await alice.get("/api/logs", params=window())
            assert response.status_code == 200 and response.json()["retained_id"]
            saved_id = response.json()["retained_id"]
            stored = await alice.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            assert stored.status_code == 200 and stored.json()["id"] == saved_id
            assert stored.json()["report"]["result"]["logs"][0]["pattern"] == "timeout"
            async with browser(app) as bob:
                await sign_in(bob, "bob")
                assert (
                    await bob.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
                ).json() is None
                await sign_in(bob, "Alice")
                assert (
                    await bob.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
                ).json() is None
        async with console() as restarted, browser(restarted) as alice:
            await sign_in(alice)
            result = await alice.get("/api/monitoring/latest", params={"kind": "logs", "source": "Portal"})
            assert result.json()["id"] == saved_id

    asyncio.run(run())


def test_raw_native_points_age_out_on_read_and_idle_prune_without_new_collection():
    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            repository = CollectionRepository(clock)
            storage = CollectionStorage(app.state.operations.database, repository)
            saved = await storage.save(actor, metric_report(clock), confirm=lambda: None)
            clock.advance(5 * 86400)
            latest = await storage.latest(actor, "usage", "gis", confirm=lambda: None)
            assert [point.value for point in latest.report.series[0].points] == [None]
            assert not latest.report.complete
            assert any("Retention omitted" in note for note in latest.report.limitations)
            async with app.state.operations.database.transaction() as session:
                await repository.prune(session, actor.portal, clock.now())
                payload = (
                    await session.execute(
                        select(monitoring_collections.c.report).where(monitoring_collections.c.id == saved.id)
                    )
                ).scalar_one()
                assert '"value":2.0' not in payload
            clock.advance(10 * 86400)
            assert await storage.latest(actor, "usage", "gis", confirm=lambda: None) is None
            async with app.state.operations.database.transaction() as session:
                await repository.prune(session, actor.portal, clock.now())
                assert (
                    await session.execute(select(func.count()).select_from(monitoring_collections))
                ).scalar_one() == 0

    asyncio.run(run())


def test_log_retention_keeps_warnings_and_errors_only_and_uses_native_event_time():
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            observed = LogInspection.model_validate((await client.get("/api/logs", params=window())).json())
            clock = ManualClock(start=observed.checked_at + timedelta(seconds=1))
            observed.checked_at = clock.now()
            first = observed.result.logs[0]
            observed.result.logs = [
                first.model_copy(update={"time": clock.now() - timedelta(days=89)}),
                first.model_copy(update={"time": clock.now(), "level": "FINE", "key": "fine"}),
            ]
            storage = CollectionStorage(app.state.operations.database, clock=clock)
            actor = Actor.of(app.state.operations.portal_url, "alice")
            stored = await storage.save(actor, observed, confirm=lambda: None)
            assert len(stored.report.result.logs) == 1 and stored.report.patterns[0].count == 1
            assert not stored.report.result.complete
            assert any("Retention omitted" in note for note in stored.report.result.limitations)
            assert len(observed.result.logs) == 2  # response evidence was not changed by retention.
            clock.advance(2 * 86400)
            latest = await storage.latest(actor, "logs", "Portal", confirm=lambda: None)
            assert latest.report.result.logs == [] and latest.report.patterns == []
            assert not latest.report.result.complete
            assert any("Retention omitted" in note for note in latest.report.result.limitations)

    asyncio.run(run())


def test_late_session_rejection_rolls_back_collection_after_insert():
    async def run():
        async with console() as app:
            clock, count = ManualClock(), 0

            def confirm():
                nonlocal count
                count += 1
                if count == 2:
                    raise PortalAuthenticationError()

            storage = CollectionStorage(app.state.operations.database, clock=clock)
            actor = Actor.of(app.state.operations.portal_url, "alice")
            with pytest.raises(PortalAuthenticationError):
                await storage.save(actor, metric_report(clock), confirm=confirm)
            assert await storage.latest(actor, "usage", "gis", confirm=lambda: None) is None

    asyncio.run(run())


def test_concurrent_collection_caps_and_other_portal_isolation():
    class Bounded(CollectionRepository):
        ACTOR_CAP = 3
        PORTAL_CAP = 5

    async def run():
        clock = ManualClock()
        async with console() as app:
            actor = Actor.of(app.state.operations.portal_url, "alice")
            storage = CollectionStorage(app.state.operations.database, Bounded(clock))
            await asyncio.gather(
                *(storage.save(actor, metric_report(clock), confirm=lambda: None) for _ in range(10))
            )
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(select(func.count()).select_from(monitoring_collections))
                ).scalar_one() == 3
            other_portal = Actor.of("https://other.example/portal", "alice")
            assert await storage.latest(other_portal, "usage", "gis", confirm=lambda: None) is None

    asyncio.run(run())
