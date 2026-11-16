"""Item 4 alerts expansion: dependency dedupe, recurring quiet hours, recorded notifications.

Real ASGI/session/migrated SQLite; synthetic saved collector results, never live I/O.
"""

import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update

from app.health.collector import HealthCollector
from app.health.models import ProbeResult
from app.operations.job_store import JobRepository
from app.operations.records import Actor, JobRecord, new_id
from app.storage.schema import jobs
from tests.operations_support import (
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    post,
    route_outbound,
    settings,
    sign_in,
    sign_out,
)

WEDNESDAY_10AM = datetime(2026, 11, 18, 10, 0, tzinfo=UTC)  # Wednesday


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


async def seed(app, states, *, owner="alice", other="healthy", start=300):
    clock = app.state.operations.alerts.clock
    actor = Actor.of(PORTAL, owner)
    identifiers = []
    for number, state in enumerate(states):
        at = clock.now() - timedelta(seconds=start - number * 30)
        trace = new_id()
        checks = [
            ProbeResult(
                id=probe,
                name="Synthetic",
                layer="Platform",
                endpoint=f"{PORTAL}/{path}",
                checked_at=at,
                status=value,
                duration_ms=1,
                message="private-native-message-do-not-copy",
            )
            for probe, path, value in (
                ("portal", "portaladmin/healthCheck", state),
                ("sharing", "sharing/rest/info", other),
            )
        ]
        outcome = HealthCollector(None, settings(), asyncio.Semaphore(4))._outcome(trace, checks)
        body = json.loads(outcome.result)
        body["checked_at"] = (at + timedelta(seconds=1)).isoformat()
        body["refresh_available_at"] = body["checked_at"]
        result = json.dumps(body)
        identifier = new_id()
        record = JobRecord(
            id=identifier,
            kind="portal_health",
            actor=actor,
            status=outcome.status,
            created_at=at - timedelta(seconds=2),
            started_at=at - timedelta(seconds=1),
            updated_at=at + timedelta(seconds=2),
            finished_at=at + timedelta(seconds=2),
            trace_id=trace,
            result=result,
        )
        async with app.state.operations.database.transaction() as session:
            await JobRepository().insert(session, record)
            await session.execute(
                update(jobs)
                .where(jobs.c.id == identifier)
                .values(
                    started_at=record.started_at,
                    finished_at=record.finished_at,
                    trace_id=trace,
                    result=result,
                )
            )
        identifiers.append(identifier)
    return identifiers


async def preview(client, anchor, revision=0, probe="portal"):
    response = await post(
        client, "/api/alerts/preview", {"probe": probe, "anchor_id": anchor, "revision": revision}
    )
    assert response.status_code == 201, response.text
    return response.json()


async def apply(client, ticket):
    return await post(client, "/api/alerts/evaluate", {"preview_id": ticket["id"], "confirm": True})


async def opened(app, client, *, probe="portal", revision=0, anchor=None):
    anchor = anchor or (await seed(app, ["down"] * 3, other="down"))[-1]
    ticket = await preview(client, anchor, revision, probe)
    response = await apply(client, ticket)
    assert response.status_code == 200, response.text
    return ticket, response.json()


async def set_quiet_hours(client, body):
    response = await post(client, "/api/alerts/quiet-hours/preview", body)
    assert response.status_code == 201, response.text
    ticket = response.json()
    response = await post(
        client, "/api/alerts/quiet-hours/apply", {"preview_id": ticket["id"], "confirm": True}
    )
    assert response.status_code == 200, response.text
    return ticket, response.json()


def test_schema_head_is_quiet_hours_notifications_migration():
    from app.storage.migrations import SchemaMigrator

    assert SchemaMigrator().head == "0032_webhook_secret_not_stored"


def test_is_quiet_same_day_and_overnight_spans():
    from app.alerts.models import QuietHoursRule
    from app.alerts.rules.quiet_hours import is_quiet

    day = QuietHoursRule(
        id="a" * 32, probe="portal", days=[2], starts_at="10:00", ends_at="12:00", revision=1
    )
    assert is_quiet(day, datetime(2026, 11, 18, 10, 0, tzinfo=UTC)) is True
    assert is_quiet(day, datetime(2026, 11, 18, 11, 59, tzinfo=UTC)) is True
    assert is_quiet(day, datetime(2026, 11, 18, 12, 0, tzinfo=UTC)) is False
    assert is_quiet(day, datetime(2026, 11, 17, 11, 0, tzinfo=UTC)) is False
    assert is_quiet(None, datetime(2026, 11, 18, 11, 0, tzinfo=UTC)) is False
    night = QuietHoursRule(
        id="b" * 32, probe="portal", days=[2], starts_at="22:00", ends_at="02:00", revision=1
    )
    assert is_quiet(night, datetime(2026, 11, 18, 23, 0, tzinfo=UTC)) is True
    assert is_quiet(night, datetime(2026, 11, 19, 1, 0, tzinfo=UTC)) is True
    assert is_quiet(night, datetime(2026, 11, 19, 3, 0, tzinfo=UTC)) is False
    assert is_quiet(night, datetime(2026, 11, 18, 21, 0, tzinfo=UTC)) is False
    assert is_quiet(night, datetime(2026, 11, 18, 2, 0, tzinfo=UTC)) is False


def test_recorded_adapter_never_sends_and_records_only(peer):
    async def run():
        from app.alerts.models import Evaluation, Evidence
        from app.alerts.rules.notifications import NotificationRecord, RecordedAdapter

        clock = ManualClock(WEDNESDAY_10AM)
        now = clock.now()
        event = Evaluation(
            id="c" * 32,
            probe="portal",
            revision=1,
            evaluated_at=now,
            evidence=Evidence(anchor_id="d" * 32, observations=[], decision="down"),
            outcome="opened",
            inbox=True,
            alert_id="c" * 32,
            active_alert="c" * 32,
            active_since=now,
        )
        delivery = RecordedAdapter(clock).deliver(NotificationRecord.for_evaluation(event))
        assert delivery.adapter == "recorded"
        assert delivery.status == "recorded"
        assert delivery.destination == "recorded-only"
        assert delivery.evaluation_id == event.id
        assert "nothing was sent" in delivery.detail

    asyncio.run(run())


def test_sharing_open_deduped_under_active_portal_root_alert(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            anchor = (await seed(app, ["down"] * 3, other="down"))[-1]
            _, root = await opened(app, client, anchor=anchor)
            assert root["inbox"] is True and root["active_alert"] == root["id"]
            ticket = await preview(client, anchor, 0, "sharing")
            assert ticket["proposed"] == "opened"
            assert ticket["suppressed"] is True and ticket["suppressed_by"] == "dedupe"
            assert ticket["deduplicated"] is True
            assert ticket["dedupe_key"] == f"portal:{root['id']}"
            assert ticket["root_alert_id"] == root["id"]
            response = await apply(client, ticket)
            assert response.status_code == 200, response.text
            event = response.json()
            assert event["outcome"] == "opened"
            assert event["inbox"] is False and event["suppressed"] is True
            assert event["deduplicated"] is True and event["alert_id"] == root["id"]
            assert event["active_alert"] is None and event["active_since"] is None
            status = (await client.get("/api/alerts")).json()
            assert status["rules"][0]["active_alert"] == root["id"]
            assert status["rules"][1]["active_alert"] is None
            receipt = (await client.get(f"/api/alerts/previews/{ticket['id']}")).json()
            assert receipt["state"] == "applied" and receipt["result"] == event
            saved = (await client.get(f"/api/alerts/records/{ticket['id']}")).json()
            assert saved["preview"]["result"] == event
            history = (await client.get("/api/alerts/history")).json()
            assert any(
                item["id"] == event["id"] and item["deduplicated"] is True for item in history["events"]
            )
            # Only the portal root opening produced a recorded delivery.
            deliveries = (await client.get("/api/alerts/notifications")).json()
            assert [item["evaluation_id"] for item in deliveries["records"]] == [root["id"]]

    asyncio.run(run())


def test_sharing_opens_for_real_once_portal_recovers(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            anchor = (await seed(app, ["down"] * 3, other="down"))[-1]
            _, root = await opened(app, client, anchor=anchor)
            ticket = await preview(client, anchor, 0, "sharing")
            assert ticket["deduplicated"] is True
            assert (await apply(client, ticket)).status_code == 200
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3))[-1]
            ticket = await preview(client, anchor, 1)
            assert ticket["proposed"] == "recovered"
            response = await apply(client, ticket)
            assert response.status_code == 200, response.text
            assert response.json()["inbox"] is True
            assert response.json()["alert_id"] == root["id"]
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3, other="down"))[-1]
            ticket = await preview(client, anchor, 1, "sharing")
            assert ticket["proposed"] == "opened"
            assert ticket["suppressed"] is False and ticket["deduplicated"] is False
            assert ticket["dedupe_key"] is None and ticket["root_alert_id"] is None
            response = await apply(client, ticket)
            assert response.status_code == 200, response.text
            event = response.json()
            assert event["inbox"] is True and event["active_alert"] == event["id"]

    asyncio.run(run())


def test_sharing_unchanged_when_portal_down_but_sharing_healthy(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            anchor = (await seed(app, ["down"] * 3, other="healthy"))[-1]
            await opened(app, client, anchor=anchor)
            ticket = await preview(client, anchor, 0, "sharing")
            assert ticket["proposed"] == "unchanged"
            assert ticket["suppressed"] is False and ticket["deduplicated"] is False

    asyncio.run(run())


def test_quiet_hours_suppress_then_release_and_clear(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock(WEDNESDAY_10AM)
            await sign_in(client)
            _, result = await set_quiet_hours(
                client,
                {
                    "probe": "portal",
                    "revision": 0,
                    "action": "set",
                    "days": [2],
                    "starts_at": "10:00",
                    "ends_at": "12:00",
                },
            )
            assert result["revision"] == 1 and result["rule"]["days"] == [2]
            rule = (await client.get("/api/alerts/quiet-hours/portal")).json()
            assert rule["revision"] == 1 and rule["starts_at"] == "10:00"
            status = (await client.get("/api/alerts")).json()
            assert status["rules"][0]["quiet_hours"]["revision"] == 1
            assert status["rules"][1]["quiet_hours"] is None
            anchor = (await seed(app, ["down"] * 3))[-1]
            ticket = await preview(client, anchor, 0)
            assert ticket["proposed"] == "opened"
            assert ticket["suppressed"] is True and ticket["suppressed_by"] == "quiet_hours"
            assert ticket["quiet_hours_revision"] == 1
            response = await apply(client, ticket)
            assert response.status_code == 200, response.text
            event = response.json()
            assert event["inbox"] is False and event["suppressed_by"] == "quiet_hours"
            # A suppressed opening still opens the alert (so it can recover later);
            # only the inbox entry is withheld.
            assert event["active_alert"] == event["id"]
            assert (await client.get("/api/alerts/notifications")).json()["records"] == []
            clock.advance(2 * 3600 + 1800)  # 12:30, outside the window
            anchor = (await seed(app, ["healthy"] * 3))[-1]
            ticket = await preview(client, anchor, 1)
            assert ticket["proposed"] == "recovered" and ticket["suppressed"] is False
            response = await apply(client, ticket)
            assert response.status_code == 200, response.text
            assert response.json()["inbox"] is True
            assert response.json()["alert_id"] == event["id"]
            deliveries = (await client.get("/api/alerts/notifications")).json()
            assert len(deliveries["records"]) == 1
            assert deliveries["records"][0]["evaluation_id"] == response.json()["id"]
            _, cleared = await set_quiet_hours(client, {"probe": "portal", "revision": 1, "action": "clear"})
            assert cleared["revision"] == 2 and cleared["rule"] is None
            assert (await client.get("/api/alerts/quiet-hours/portal")).status_code == 404
            assert (await client.get("/api/alerts")).json()["rules"][0]["quiet_hours"] is None

    asyncio.run(run())


def test_quiet_hours_validation_and_stale_revision_refuse(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock(WEDNESDAY_10AM)
            await sign_in(client)
            for body in (
                {
                    "probe": "portal",
                    "revision": 0,
                    "action": "set",
                    "days": [7],
                    "starts_at": "10:00",
                    "ends_at": "12:00",
                },
                {
                    "probe": "portal",
                    "revision": 0,
                    "action": "set",
                    "days": [2, 2],
                    "starts_at": "10:00",
                    "ends_at": "12:00",
                },
                {
                    "probe": "portal",
                    "revision": 0,
                    "action": "set",
                    "days": [2],
                    "starts_at": "10:00",
                    "ends_at": "10:00",
                },
                {
                    "probe": "portal",
                    "revision": 0,
                    "action": "set",
                    "days": [2],
                    "starts_at": "24:00",
                    "ends_at": "12:00",
                },
                {"probe": "portal", "revision": 0, "action": "clear", "days": [2]},
            ):
                response = await post(client, "/api/alerts/quiet-hours/preview", body)
                assert response.status_code == 422, response.text
            response = await post(
                client,
                "/api/alerts/quiet-hours/preview",
                {
                    "probe": "portal",
                    "revision": 9,
                    "action": "set",
                    "days": [2],
                    "starts_at": "10:00",
                    "ends_at": "12:00",
                },
            )
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "QUIET_HOURS_CHANGED"

    asyncio.run(run())


def test_quiet_hours_change_between_preview_and_apply_refuses(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock(WEDNESDAY_10AM)
            await sign_in(client)
            await set_quiet_hours(
                client,
                {
                    "probe": "portal",
                    "revision": 0,
                    "action": "set",
                    "days": [2],
                    "starts_at": "10:00",
                    "ends_at": "12:00",
                },
            )
            anchor = (await seed(app, ["down"] * 3))[-1]
            ticket = await preview(client, anchor, 0)
            assert ticket["suppressed_by"] == "quiet_hours"
            await set_quiet_hours(
                client,
                {
                    "probe": "portal",
                    "revision": 1,
                    "action": "set",
                    "days": [2],
                    "starts_at": "10:00",
                    "ends_at": "13:00",
                },
            )
            response = await apply(client, ticket)
            assert response.status_code == 409, response.text

    asyncio.run(run())


def test_notifications_list_record_and_owner_privacy(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, event = await opened(app, client)
            page = (await client.get("/api/alerts/notifications")).json()
            assert len(page["records"]) == 1 and page["next_start"] == -1
            delivery = page["records"][0]
            assert delivery["evaluation_id"] == event["id"]
            assert delivery["adapter"] == "recorded" and delivery["status"] == "recorded"
            assert delivery["destination"] == "recorded-only"
            assert delivery["probe"] == "portal" and delivery["outcome"] == "opened"
            assert delivery["alert_id"] == event["id"]
            single = (await client.get(f"/api/alerts/notifications/{delivery['id']}")).json()
            assert single == delivery
            await sign_out(client)
            await sign_in(client, "bob")
            assert (await client.get("/api/alerts/notifications")).json()["records"] == []
            assert (await client.get(f"/api/alerts/notifications/{delivery['id']}")).status_code == 404

    asyncio.run(run())


def test_notification_pruning_keeps_latest_hundred_per_owner(peer):
    async def run():
        from app.alerts.models import Evaluation, Evidence
        from app.alerts.rules.notifications import NotificationService

        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            actor = Actor.of(PORTAL, "alice")
            service = app.state.operations.alerts.notifications
            assert isinstance(service, NotificationService)
            now = clock.now()
            for number in range(101):
                event = Evaluation(
                    id=f"{number:032x}",
                    probe="portal",
                    revision=number + 1,
                    evaluated_at=now,
                    evidence=Evidence(anchor_id="d" * 32, observations=[], decision="down"),
                    outcome="opened",
                    inbox=True,
                    alert_id=f"{number:032x}",
                    active_alert=f"{number:032x}",
                    active_since=now,
                )
                async with app.state.operations.database.transaction() as session:
                    await service.record(session, actor, event, now)
            async with app.state.operations.database.transaction() as session:
                assert await service.repository.count(session, actor) == 100
            page = (await client.get("/api/alerts/notifications?start=80")).json()
            assert len(page["records"]) == 20 and page["next_start"] == -1
            first = (await client.get("/api/alerts/notifications")).json()
            assert len(first["records"]) == 20 and first["next_start"] == 20

    asyncio.run(run())
