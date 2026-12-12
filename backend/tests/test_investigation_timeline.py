"""Real ASGI timeline reads over seeded owned rows; no native Portal contact."""

import asyncio
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import insert

from app.alerts.models import Evaluation, Evidence, MaintenanceWindow, Observation
from app.alerts.notices.job_failure_models import JobFailure
from app.alerts.rules.maintenance_models import MaintenanceResult
from app.incidents.models import IncidentRecord, Member
from app.monitoring.investigation_timeline_models import (
    PORTAL_WIDE_NOTE,
    RETENTION_NOTE,
    TRACE_START_NOTE,
    UNVERIFIED_NOTE,
    completed_timeline_window,
)
from app.operations.records import Actor, StepRecord, TraceOutcome, new_id
from app.operations.trace_store import TraceRepository
from app.storage.schema import (
    alert_events,
    alert_maintenance_events,
    incident_events,
    job_failure_notices,
)
from tests.operations_support import (
    ITEM,
    PORTAL,
    FakePortal,
    browser,
    console,
    route_outbound,
    sign_in,
)

OTHER_ITEM = "c" * 32


@pytest.fixture
def peer(monkeypatch):
    portal = FakePortal()
    route_outbound(monkeypatch, portal)
    return portal


def window(now):
    return {
        "since": (now - timedelta(hours=2)).isoformat(),
        "until": now.isoformat(),
    }


_UNSET = object()


async def seed_trace(app, owner="alice", *, target=ITEM, started=None, step_started=_UNSET, trace_id=None):
    actor = Actor.of(PORTAL, owner)
    trace_id = trace_id or new_id()
    started = started or datetime.now(UTC) - timedelta(minutes=30)
    step_started = started if step_started is _UNSET else step_started
    async with app.state.operations.database.transaction() as session:
        await TraceRepository().start(session, trace_id, actor, "content.detail", started)
        await TraceRepository().add_steps(
            session,
            trace_id,
            [
                StepRecord(
                    id=new_id(),
                    number=1,
                    name="Read item metadata",
                    status="ok",
                    started_at=step_started,
                    finished_at=(step_started + timedelta(seconds=1)) if step_started else None,
                    duration_ms=12,
                    method="GET",
                    endpoint="sharing/rest/content/items/{itemId}",
                    target=target,
                    http_status=200,
                    message="Read item metadata.",
                )
            ],
        )
        await TraceRepository().finish(
            session,
            trace_id,
            TraceOutcome(status="succeeded", summary="Done."),
            started + timedelta(seconds=2),
        )
    return trace_id


def evaluation_payload(identifier, evaluated_at, probe="portal", outcome="opened", decision="down"):
    anchor = new_id()
    return Evaluation(
        id=identifier,
        probe=probe,
        revision=1,
        evaluated_at=evaluated_at,
        evidence=Evidence(
            anchor_id=anchor,
            observations=[
                Observation(
                    job_id=anchor,
                    trace_id=new_id(),
                    finished_at=evaluated_at,
                    observed_at=evaluated_at,
                    state="down",
                )
            ],
            decision=decision,
        ),
        outcome=outcome,
        inbox=True,
    )


async def seed_evaluation(app, identifier, evaluated_at, owner="alice", revision=1, **values):
    payload = evaluation_payload(identifier, evaluated_at, **values)
    payload = payload.model_copy(update={"revision": revision})
    async with app.state.operations.database.transaction() as session:
        await session.execute(
            insert(alert_events).values(
                id=identifier,
                portal=PORTAL,
                actor_key=owner,
                actor=owner,
                probe=payload.probe,
                revision=revision,
                evaluated_at=evaluated_at,
                payload=payload.model_dump_json(),
            )
        )
    return identifier


async def seed_maintenance(
    app, identifier, changed_at, *, starts_at, ends_at, action="schedule", owner="alice", revision=1
):
    result = MaintenanceResult(
        id=identifier,
        probe="portal",
        revision=revision,
        maintenance_revision=1,
        action=action,
        changed_at=changed_at,
        window=MaintenanceWindow(id=new_id(), starts_at=starts_at, ends_at=ends_at, reason="planned_work"),
    )
    async with app.state.operations.database.transaction() as session:
        await session.execute(
            insert(alert_maintenance_events).values(
                id=identifier,
                portal=PORTAL,
                actor_key=owner,
                actor=owner,
                probe="portal",
                revision=revision,
                action=action,
                changed_at=changed_at,
                payload=result.model_dump_json(),
            )
        )
    return identifier


async def seed_job_failure(app, identifier, finished_at, owner="alice"):
    failure = JobFailure(
        id=identifier,
        kind="portal_health",
        attempt=1,
        created_at=finished_at - timedelta(seconds=10),
        started_at=finished_at - timedelta(seconds=5),
        finished_at=finished_at,
        trace_evidence="missing",
        trace_id=None,
    )
    async with app.state.operations.database.transaction() as session:
        await session.execute(
            insert(job_failure_notices).values(
                id=identifier,
                portal=PORTAL,
                actor_key=owner,
                actor=owner,
                job_id=new_id(),
                kind="portal_health",
                evaluated_at=finished_at,
                payload=failure.model_dump_json(),
            )
        )
    return identifier


async def seed_incident(app, identifier, changed_at, member_ids, owner="alice"):
    record = IncidentRecord(
        id=identifier,
        incident_id=new_id(),
        revision=1,
        action="create",
        status="open",
        changed_at=changed_at,
        title="Operator investigation",
        note=None,
        members=[
            Member(
                id=member_id,
                verified_opening=True,
                probe="portal",
                opened_at=changed_at,
                anchor_id=new_id(),
            )
            for member_id in member_ids
        ],
    )
    async with app.state.operations.database.transaction() as session:
        await session.execute(
            insert(incident_events).values(
                id=identifier,
                portal=PORTAL,
                actor_key=owner,
                actor=owner,
                incident_id=record.incident_id,
                revision=1,
                changed_at=changed_at,
                payload=record.model_dump_json(),
            )
        )
    return identifier


def test_timeline_requires_sign_in(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            now = datetime.now(UTC)
            response = await client.get(f"/api/investigations/{ITEM}/timeline", params=window(now))
            assert response.status_code == 403

    asyncio.run(run())


def test_timeline_rejects_malformed_item_and_bad_windows(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = datetime.now(UTC)
            assert (
                await client.get("/api/investigations/not-an-id/timeline", params=window(now))
            ).status_code == 404
            base = f"/api/investigations/{ITEM}/timeline"
            assert (
                await client.get(base, params={"since": now.isoformat(), "until": now.isoformat()})
            ).status_code == 422
            assert (
                await client.get(
                    base,
                    params={
                        "since": (now - timedelta(days=8)).isoformat(),
                        "until": now.isoformat(),
                    },
                )
            ).status_code == 422
            assert (
                await client.get(
                    base,
                    params={
                        "since": (now - timedelta(hours=1)).isoformat(),
                        "until": (now + timedelta(hours=1)).isoformat(),
                    },
                )
            ).status_code == 422
            assert (
                await client.get(
                    base,
                    params={"since": "2026-11-15T10:00:00", "until": now.isoformat()},
                )
            ).status_code == 422
            assert (
                await client.get(
                    base,
                    params=[
                        ("since", (now - timedelta(hours=1)).isoformat()),
                        ("since", (now - timedelta(hours=2)).isoformat()),
                        ("until", now.isoformat()),
                    ],
                )
            ).status_code == 422

    asyncio.run(run())


def test_empty_timeline_reports_its_limits(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = datetime.now(UTC)
            response = await client.get(f"/api/investigations/{ITEM}/timeline", params=window(now))
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["item_id"] == ITEM and body["entries"] == []
            assert body["counts"] == {
                "console_trace_step": 0,
                "alert_evaluation": 0,
                "maintenance_window": 0,
                "job_failure": 0,
                "incident_record": 0,
            }
            assert body["limited"] is False
            assert body["limitations"] == [PORTAL_WIDE_NOTE, RETENTION_NOTE]

    asyncio.run(run())


def test_trace_steps_are_the_only_item_evidence(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = datetime.now(UTC)
            in_window = now - timedelta(minutes=30)
            await seed_trace(app, target=ITEM, started=in_window, step_started=in_window)
            await seed_trace(app, target=ITEM, started=in_window, step_started=None)
            await seed_trace(app, target=OTHER_ITEM, started=in_window, step_started=in_window)
            await seed_trace(
                app, target=ITEM, started=now - timedelta(days=2), step_started=now - timedelta(days=2)
            )
            response = await client.get(f"/api/investigations/{ITEM}/timeline", params=window(now))
            assert response.status_code == 200, response.text
            body = response.json()
            assert [entry["kind"] for entry in body["entries"]] == ["console_trace_step"] * 2
            assert all(entry["association"] == "item_target" for entry in body["entries"])
            assert {entry["time_basis"] for entry in body["entries"]} == {
                "step_started_at",
                "trace_started_at",
            }
            assert body["counts"]["console_trace_step"] == 2
            assert TRACE_START_NOTE in body["limitations"]

    asyncio.run(run())


def test_portal_wide_context_joins_the_window_without_item_claims(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = datetime.now(UTC)
            at = now - timedelta(minutes=45)
            evaluation = await seed_evaluation(app, new_id(), at)
            old_evaluation = await seed_evaluation(app, new_id(), now - timedelta(days=2), revision=2)
            await seed_maintenance(
                app,
                new_id(),
                at,
                starts_at=now - timedelta(hours=1),
                ends_at=now + timedelta(hours=1),
            )
            await seed_maintenance(
                app,
                new_id(),
                at,
                starts_at=now - timedelta(hours=5),
                ends_at=now - timedelta(hours=4),
                revision=2,
            )
            await seed_job_failure(app, new_id(), at)
            await seed_incident(app, new_id(), at, [evaluation])
            await seed_incident(app, new_id(), at, [old_evaluation])
            await seed_incident(app, new_id(), at, [new_id()])
            response = await client.get(f"/api/investigations/{ITEM}/timeline", params=window(now))
            assert response.status_code == 200, response.text
            body = response.json()
            kinds = [(entry["kind"], entry["association"]) for entry in body["entries"]]
            assert kinds == [
                ("maintenance_window", "portal_wide"),
                ("alert_evaluation", "portal_wide"),
                ("job_failure", "portal_wide"),
                ("incident_record", "via_alert_evaluation"),
            ]
            assert [entry["at"] for entry in body["entries"]] == sorted(
                entry["at"] for entry in body["entries"]
            )
            assert body["counts"] == {
                "console_trace_step": 0,
                "alert_evaluation": 1,
                "maintenance_window": 1,
                "job_failure": 1,
                "incident_record": 1,
            }
            maintenance = next(entry for entry in body["entries"] if entry["kind"] == "maintenance_window")
            assert maintenance["reason"] == "planned_work" and maintenance["status"] == "schedule"
            assert datetime.fromisoformat(maintenance["window_start"]) == now - timedelta(hours=1)
            assert datetime.fromisoformat(maintenance["window_end"]) == now + timedelta(hours=1)

    asyncio.run(run())


def test_unverifiable_records_are_excluded_not_repaired(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = datetime.now(UTC)
            identifier = new_id()
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(alert_events).values(
                        id=identifier,
                        portal=PORTAL,
                        actor_key="alice",
                        actor="alice",
                        probe="portal",
                        revision=1,
                        evaluated_at=now - timedelta(minutes=10),
                        payload="not-json",
                    )
                )
            response = await client.get(f"/api/investigations/{ITEM}/timeline", params=window(now))
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["entries"] == [] and body["limited"] is False
            assert UNVERIFIED_NOTE in body["limitations"]

    asyncio.run(run())


def test_other_operator_records_stay_private(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = datetime.now(UTC)
            at = now - timedelta(minutes=20)
            await seed_trace(app, owner="bob", target=ITEM, started=at, step_started=at)
            await seed_evaluation(app, new_id(), at, owner="bob")
            response = await client.get(f"/api/investigations/{ITEM}/timeline", params=window(now))
            assert response.status_code == 200, response.text
            assert response.json()["entries"] == []

    asyncio.run(run())


def test_trace_step_cap_reports_limited(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = datetime.now(UTC)
            trace_id = new_id()
            started = now - timedelta(minutes=30)
            actor = Actor.of(PORTAL, "alice")
            async with app.state.operations.database.transaction() as session:
                await TraceRepository().start(session, trace_id, actor, "content.detail", started)
                await TraceRepository().add_steps(
                    session,
                    trace_id,
                    [
                        StepRecord(
                            id=new_id(),
                            number=number,
                            name="Read item metadata",
                            status="ok",
                            started_at=started + timedelta(seconds=number),
                            finished_at=started + timedelta(seconds=number + 1),
                            duration_ms=1,
                            target=ITEM,
                            message="Read item metadata.",
                        )
                        for number in range(1, 52)
                    ],
                )
                await TraceRepository().finish(
                    session,
                    trace_id,
                    TraceOutcome(status="succeeded", summary="Done."),
                    started + timedelta(minutes=1),
                )
            response = await client.get(f"/api/investigations/{ITEM}/timeline", params=window(now))
            assert response.status_code == 200, response.text
            body = response.json()
            assert len(body["entries"]) == 50 and body["limited"] is True
            assert body["counts"]["console_trace_step"] == 50

    asyncio.run(run())


def test_traces_filter_by_target(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            now = datetime.now(UTC)
            in_window = now - timedelta(minutes=30)
            first = await seed_trace(app, target=ITEM, started=in_window, step_started=in_window)
            await seed_trace(app, target=OTHER_ITEM, started=in_window, step_started=in_window)
            response = await client.get("/api/traces", params={"target": ITEM})
            assert response.status_code == 200, response.text
            body = response.json()
            assert [trace["id"] for trace in body["traces"]] == [first] and body["total"] == 1
            assert (await client.get("/api/traces", params={"target": OTHER_ITEM})).json()["total"] == 1
            assert (await client.get("/api/traces", params={"target": "not-an-id"})).status_code == 422
            assert (await client.get("/api/traces")).json()["total"] == 2

    asyncio.run(run())


def test_completed_timeline_window_rejects_out_of_range_windows():
    now = datetime.now(UTC)
    assert completed_timeline_window(now - timedelta(hours=1), now, now) == (
        now - timedelta(hours=1),
        now,
    )
    for since, until in (
        (now, now),
        (now - timedelta(days=8), now),
        (now - timedelta(hours=1), now + timedelta(hours=1)),
        (now - timedelta(days=31), now - timedelta(days=30)),
    ):
        try:
            completed_timeline_window(since, until, now)
        except ValueError:
            continue
        raise AssertionError(f"window {since}..{until} was accepted")
