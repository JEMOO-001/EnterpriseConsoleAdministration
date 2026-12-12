"""Private maintenance through migrated temp SQLite/ASGI; synthetic peers only."""

import asyncio
import json
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.alerts.rules.maintenance_store import MaintenanceRepository
from app.operations.records import Actor
from app.storage.schema import alert_events, alert_maintenance_events, alert_maintenance_heads, alert_previews
from tests.operations_support import (
    COOKIE,
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    post,
    route_outbound,
    sign_in,
)
from tests.test_alert_archives import archive_apply, archive_preview, small_history
from tests.test_saved_health_alerts import apply, preview, seed


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


async def schedule(app, client, revision=0, maintenance_revision=0, start=120, duration=60):
    now = app.state.operations.alerts.clock.now()
    response = await post(
        client,
        "/api/alerts/maintenance/preview",
        dict(
            probe="portal",
            revision=revision,
            maintenance_revision=maintenance_revision,
            action="schedule",
            starts_at=(now + timedelta(seconds=start)).isoformat(),
            ends_at=(now + timedelta(seconds=start + duration)).isoformat(),
            reason="planned_work",
        ),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def change(client, ticket):
    return await post(client, "/api/alerts/maintenance/apply", dict(preview_id=ticket["id"], confirm=True))


async def cancel(client, revision, maintenance_revision, window_id):
    response = await post(
        client,
        "/api/alerts/maintenance/preview",
        dict(
            probe="portal",
            revision=revision,
            maintenance_revision=maintenance_revision,
            action="cancel",
            window_id=window_id,
        ),
    )
    assert response.status_code == 201, response.text
    return response.json()


async def rows(app):
    async with app.state.operations.database.transaction() as session:
        return [
            (await session.execute(select(table))).all()
            for table in (alert_events, alert_previews, alert_maintenance_heads, alert_maintenance_events)
        ]


@pytest.mark.parametrize("offset,suppressed", [(119, False), (120, True), (179, True), (180, False)])
def test_half_open_evaluation_time_window_keeps_open_alert_evidence(peer, offset, suppressed):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            native = len(peer.calls)
            window = await schedule(app, client)
            assert (await change(client, window)).status_code == 200
            clock.advance(offset)
            anchor = (await seed(app, ["down"] * 3))[-1]
            ticket = await preview(client, anchor)
            assert ticket["proposed"] == "opened" and ticket["suppressed"] is suppressed
            response = await apply(client, ticket)
            assert response.status_code == 200
            event = response.json()
            assert event["outcome"] == "opened" and event["active_alert"] == event["id"]
            assert event["suppressed"] is suppressed and event["inbox"] is not suppressed
            assert event["maintenance_window_id"] == (window["id"] if suppressed else None)
            assert event["evidence"]["decision"] == "down"
            state = (await client.get("/api/alerts")).json()["rules"][0]
            assert state["maintenance"]["revision"] == 1 and state["active_alert"] == event["id"]
            assert len(peer.calls) == native

    asyncio.run(run())


def test_boundary_drift_cancel_and_new_evidence_never_replay_suppressed_opening(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            window = await schedule(app, client, start=10, duration=600)
            assert (await change(client, window)).status_code == 200
            anchor = (await seed(app, ["down"] * 3))[-1]
            before_start = await preview(client, anchor)
            assert before_start["suppressed"] is False
            clock.advance(10)
            assert (await apply(client, before_start)).status_code == 409
            opening = (await apply(client, await preview(client, anchor))).json()
            assert opening["suppressed"] is True and opening["inbox"] is False
            intent = await cancel(client, 1, 1, window["id"])
            result = await change(client, intent)
            assert result.status_code == 200 and result.json()["window"]["cancelled_at"] is not None
            assert (
                await client.get(f"/api/alerts/maintenance/records/{intent['id']}")
            ).json() == result.json()
            repeated = await post(
                client, "/api/alerts/preview", dict(probe="portal", revision=1, anchor_id=anchor)
            )
            assert repeated.status_code == 409 and repeated.json()["code"] == "ALREADY_EVALUATED"
            clock.advance(120)
            unknown = (await seed(app, ["unknown"], start=10))[-1]
            event = (await apply(client, await preview(client, unknown, 1))).json()
            assert event["outcome"] == "unknown" and event["active_alert"] == opening["id"]
            assert event["suppressed"] is False and event["maintenance_window_id"] is None
            clock.advance(120)
            healthy = (await seed(app, ["healthy"] * 3, start=90))[-1]
            recovered = (await apply(client, await preview(client, healthy, 2))).json()
            assert recovered["outcome"] == "recovered" and recovered["inbox"] is True
            assert recovered["alert_id"] == opening["id"]
            history = (await client.get("/api/alerts/history")).json()["events"]
            assert len(history) == 3 and sum(item["inbox"] for item in history) == 1

    asyncio.run(run())


def test_configuration_fences_evaluation_and_archive_and_parallel_edits(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            archive = await archive_preview(client, 4)
            maintenance = await schedule(app, client, revision=4)
            assert (await change(client, maintenance)).status_code == 200
            assert (await archive_apply(client, archive)).status_code == 409
            clock.advance(30)
            anchor = (await seed(app, ["down"], start=10))[-1]
            evaluation = await preview(client, anchor, 4)
            cancellation = await cancel(client, 4, 1, maintenance["id"])
            responses = await asyncio.gather(apply(client, evaluation), change(client, cancellation))
            assert sorted(item.status_code for item in responses) == [200, 409]
            before = await rows(app)
            assert (await change(client, maintenance)).status_code == 409
            assert await rows(app) == before

    asyncio.run(run())


def test_maintenance_final_session_expiry_rolls_back_every_saved_duty(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await schedule(app, client)
            original = MaintenanceRepository.save
            store = app.state.auth_service._store
            record = store.find(client.cookies.get(COOKIE))
            before = await rows(app)

            async def expire(self, *args):
                await original(self, *args)
                store.expire(record.key)

            monkeypatch.setattr(MaintenanceRepository, "save", expire)
            assert (await change(client, ticket)).status_code == 401
            assert await rows(app) == before
            monkeypatch.setattr(MaintenanceRepository, "save", original)
            await sign_in(client)
            assert (await client.get(f"/api/alerts/maintenance/previews/{ticket['id']}")).status_code == 404
            fresh = await schedule(app, client)
            assert (await change(client, fresh)).status_code == 200

    asyncio.run(run())


def test_cancelled_caller_has_exact_maintenance_receipt_without_replay(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await schedule(app, client)
            service = app.state.operations.alerts.maintenance
            original = service.maintenance_repository.save
            entered, release = asyncio.Event(), asyncio.Event()

            async def hold(*args):
                await original(*args)
                entered.set()
                await release.wait()

            monkeypatch.setattr(service.maintenance_repository, "save", hold)
            store = app.state.auth_service._store
            lease = store.lease(store.find(client.cookies.get(COOKIE)))
            pending = asyncio.create_task(
                service.apply(
                    Actor.of(PORTAL, "alice"), lease.session_reference(), ticket["id"], lease.confirm
                )
            )
            try:
                await asyncio.wait_for(entered.wait(), 2)
                pending.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                receipt = (await client.get(f"/api/alerts/maintenance/previews/{ticket['id']}")).json()
                assert receipt["state"] == "applied"
                assert (
                    await client.get(f"/api/alerts/maintenance/records/{ticket['id']}")
                ).json() == receipt["result"]
                assert (await change(client, ticket)).status_code == 409
                assert len((await rows(app))[3]) == 1
                # The durable owned audit survives both receipt cleanup and a new session.
                app.state.operations.alerts.clock.advance(86401)
                await sign_in(client)
                await schedule(app, client, maintenance_revision=1)
                assert (
                    await client.get(f"/api/alerts/maintenance/previews/{ticket['id']}")
                ).status_code == 404
                assert (
                    await client.get(f"/api/alerts/maintenance/records/{ticket['id']}")
                ).json() == receipt["result"]
                assert len((await rows(app))[3]) == 1
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_upgrade0015_preserves_archived_payloads_and_same_session_applied_ticket(tmp_path):
    from sqlalchemy import insert

    from app.alerts.models import Evaluation, Evidence
    from app.alerts.rules.archive_models import ArchivePreview, ArchiveResult
    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator
    from app.storage.schema import alert_archives, alert_heads

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0015_alert_archive"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        now = ManualClock().now()
        owner = dict(portal=PORTAL, actor_key="alice", actor="alice")
        batch, first, latest = "a" * 32, "b" * 32, "c" * 32
        facts = Evidence(anchor_id="d" * 32, decision="unknown", observations=[])
        event = Evaluation(
            id=first,
            probe="portal",
            revision=1,
            evaluated_at=now,
            evidence=facts,
            outcome="unknown",
            inbox=False,
        )
        last = event.model_copy(update={"id": latest, "revision": 2})
        archived = ArchiveResult(
            id=batch,
            probe="portal",
            revision=3,
            archived_at=now,
            event_ids=[first],
            moved_count=1,
            retained_evaluations=1,
            archived_evaluations=1,
        )
        ticket = ArchivePreview(
            id=batch,
            probe="portal",
            revision=2,
            created_at=now - timedelta(seconds=1),
            expires_at=now + timedelta(seconds=119),
            event_ids=[first],
            retained_evaluations=2,
            archived_evaluations=0,
            active_alert=None,
            latest_event_id=latest,
        )
        location = DatabaseLocation.sqlite_file(tmp_path / "previous-archive.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        tables = (alert_heads, alert_events, alert_archives, alert_previews)
        old_columns = {
            table: [column for column in table.c if column.name not in ("preview_id", "preview_payload")]
            for table in tables
        }
        async with previous.transaction() as session:
            await session.execute(
                insert(alert_heads).values(
                    **owner,
                    probe="portal",
                    revision=3,
                    active_alert=None,
                    active_since=None,
                    active_evidence=None,
                    last_evaluation=last.model_dump_json(exclude={"suppressed", "maintenance_window_id"}),
                )
            )
            for item, membership in ((event, batch), (last, None)):
                await session.execute(
                    insert(alert_events).values(
                        id=item.id,
                        **owner,
                        probe="portal",
                        revision=item.revision,
                        evaluated_at=now,
                        archive_id=membership,
                        payload=item.model_dump_json(exclude={"suppressed", "maintenance_window_id"}),
                    )
                )
            await session.execute(
                insert(alert_archives).values(
                    id=batch,
                    **owner,
                    probe="portal",
                    revision=3,
                    archived_at=now,
                    payload=archived.model_dump_json(),
                )
            )
            await session.execute(
                insert(alert_previews).values(
                    id=batch,
                    **owner,
                    session_ref="synthetic-session-digest",
                    kind="archive",
                    created_at=ticket.created_at,
                    expires_at=ticket.expires_at,
                    witness="f" * 64,
                    payload=ticket.model_dump_json(),
                    result=archived.model_dump_json(),
                )
            )
            before = [(await session.execute(select(*old_columns[table]))).all() for table in tables]
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert [(await session.execute(select(*old_columns[table]))).all() for table in tables] == before
            assert (await session.execute(select(alert_maintenance_heads))).all() == []
            assert (await session.execute(select(alert_maintenance_events))).all() == []
        async with upgraded._engine.begin() as connection:
            with pytest.raises(RuntimeError, match="archive duties"):
                await connection.run_sync(lambda sync: SchemaMigrator().downgrade(sync, "0015_alert_archive"))
        # The refused downgrade drops the 0033 approvals table, the 0032 webhook-secret column and the diagnostics-only 0031 snapshots first,
        # then 0030 refuses: the revision stops at 0030, data intact (same
        # convention as test_downgrade_drops_diagnostics_then_refuses_older_duties).
        # Read the revision on the raw connection: status() would mark the
        # below-head database not-ready and block the data checks below.
        async with upgraded._engine.begin() as connection:
            assert await connection.run_sync(SchemaMigrator.current) == "0030_alert_quiet_hours_notifications"
        async with upgraded.transaction() as session:
            assert [(await session.execute(select(*old_columns[table]))).all() for table in tables] == before
        await upgraded.close()

    asyncio.run(run())


def test_creation_cap_preserves_one_last_cancellation_and_every_immutable_record(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            native = len(peer.calls)
            last = None
            for number in range(100):
                ticket = await schedule(app, client, maintenance_revision=number * 2)
                assert (await change(client, ticket)).status_code == 200
                if number < 99:
                    cancellation = await cancel(client, 0, number * 2 + 1, ticket["id"])
                    assert (await change(client, cancellation)).status_code == 200
                last = ticket
            before = await rows(app)
            state = (await client.get("/api/alerts")).json()["rules"][0]["maintenance"]
            assert state["scheduled_windows"] == 100 and state["revision"] == 199
            cancellation = await cancel(client, 0, 199, last["id"])
            assert (await change(client, cancellation)).status_code == 200
            current = (await client.get("/api/alerts")).json()["rules"][0]["maintenance"]
            assert current["revision"] == 200 and current["window"]["cancelled_at"] is not None
            now = app.state.operations.alerts.clock.now()
            refusal = await post(
                client,
                "/api/alerts/maintenance/preview",
                dict(
                    probe="portal",
                    revision=0,
                    maintenance_revision=200,
                    action="schedule",
                    starts_at=(now + timedelta(seconds=120)).isoformat(),
                    ends_at=(now + timedelta(seconds=180)).isoformat(),
                    reason="upgrade",
                ),
            )
            assert refusal.status_code == 409 and refusal.json()["code"] == "MAINTENANCE_CAPACITY"
            after = await rows(app)
            assert len(after[3]) == 200 and after[0] == before[0] == []
            assert {row.id: row.payload for row in before[3]}.items() <= {
                row.id: row.payload for row in after[3]
            }.items()
            assert len(peer.calls) == native

    asyncio.run(run())


def test_global_creation_cap_does_not_prevent_canceling_an_existing_window(peer):
    from sqlalchemy import insert

    from app.operations.records import new_id

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await schedule(app, client)
            result = (await change(client, ticket)).json()
            # Direct global-count fixture; not 9999 public schedule lifecycles.
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(alert_maintenance_events),
                    [
                        dict(
                            id=new_id(),
                            portal=PORTAL,
                            actor_key=f"pool-{number // 100}",
                            actor=f"pool-{number // 100}",
                            probe="portal",
                            revision=number % 100 * 2 + 1,
                            action="schedule",
                            changed_at=clock.now(),
                            payload=json.dumps(result),
                        )
                        for number in range(9999)
                    ],
                )
            cancellation = await cancel(client, 0, 1, ticket["id"])
            assert (await change(client, cancellation)).status_code == 200
            now = clock.now()
            refusal = await post(
                client,
                "/api/alerts/maintenance/preview",
                dict(
                    probe="portal",
                    revision=0,
                    maintenance_revision=2,
                    action="schedule",
                    starts_at=(now + timedelta(seconds=120)).isoformat(),
                    ends_at=(now + timedelta(seconds=180)).isoformat(),
                    reason="upgrade",
                ),
            )
            assert refusal.status_code == 409 and refusal.json()["code"] == "MAINTENANCE_CAPACITY"
            assert (await client.get("/api/alerts")).json()["rules"][0]["maintenance"][
                "scheduled_windows"
            ] == 1

    asyncio.run(run())


def test_maintenance_does_not_spend_or_block_the_active_recovery_reserve(peer):
    from tests.test_saved_health_alerts import fill_policy

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            opening = await fill_policy(app, client, "down")
            ticket = await schedule(app, client, revision=100, start=0, duration=600)
            assert (await change(client, ticket)).status_code == 200
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3, start=90))[-1]
            evaluation = await preview(client, anchor, 100)
            assert evaluation["proposed"] == "recovered" and evaluation["suppressed"] is True
            result = (await apply(client, evaluation)).json()
            assert result["revision"] == 101 and result["active_alert"] is None
            assert result["alert_id"] == opening["id"] and result["inbox"] is False
            assert result["suppressed"] is True and result["maintenance_window_id"] == ticket["id"]
            current = (await client.get("/api/alerts")).json()["rules"][0]
            assert current["retained_evaluations"] == 101 and current["maintenance"]["revision"] == 1

    asyncio.run(run())


def test_closed_schedule_inputs_and_backwards_configuration_time_never_change_duties(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            now = clock.now()
            body = dict(
                probe="portal",
                revision=0,
                maintenance_revision=0,
                action="schedule",
                starts_at=(now + timedelta(seconds=120)).isoformat(),
                ends_at=(now + timedelta(seconds=180)).isoformat(),
                reason="planned_work",
            )
            before = await rows(app)
            for patch in (
                {"starts_at": now.timestamp()},
                {"starts_at": "2026-10-24T01:00:00"},
                {"starts_at": (now - timedelta(seconds=1)).isoformat()},
                {
                    "starts_at": (now + timedelta(days=7, seconds=1)).isoformat(),
                    "ends_at": (now + timedelta(days=7, seconds=61)).isoformat(),
                },
                {"ends_at": (now + timedelta(seconds=179)).isoformat()},
                {"ends_at": (now + timedelta(seconds=120, days=1, microseconds=1)).isoformat()},
                {"reason": "<script>"},
                {"revision": True},
                {"extra": "not accepted"},
            ):
                response = await post(client, "/api/alerts/maintenance/preview", {**body, **patch})
                assert response.status_code == 422, response.text
                assert await rows(app) == before
            clock.advance(60)
            ticket = await schedule(app, client)
            assert (await change(client, ticket)).status_code == 200
            clock.advance(-30)
            before = await rows(app)
            response = await post(
                client, "/api/alerts/maintenance/preview", {**body, "maintenance_revision": 1}
            )
            assert response.status_code == 409 and response.json()["code"] == "MAINTENANCE_CHANGED"
            anchor = (await seed(app, ["down"] * 3))[-1]
            response = await post(
                client, "/api/alerts/preview", dict(probe="portal", revision=0, anchor_id=anchor)
            )
            assert response.status_code == 409
            assert await rows(app) == before

    asyncio.run(run())


@pytest.mark.parametrize("field", ["reason", "duration", "suppression"])
def test_saved_proposal_drift_cannot_change_confirmed_window_or_inbox_policy(peer, field):
    from sqlalchemy import update

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await schedule(app, client, start=0, duration=600)
            if field == "suppression":
                assert (await change(client, ticket)).status_code == 200
                anchor = (await seed(app, ["down"] * 3))[-1]
                ticket = await preview(client, anchor)
                assert ticket["suppressed"] is True
                payload = {**ticket, "suppressed": False}
            else:
                window = {**ticket["window"]}
                if field == "reason":
                    window["reason"] = "upgrade"
                else:
                    window["ends_at"] = (
                        app.state.operations.alerts.clock.now() + timedelta(days=2)
                    ).isoformat()
                payload = {**ticket, "window": window}
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_previews)
                    .where(alert_previews.c.id == ticket["id"])
                    .values(payload=json.dumps(payload))
                )
            before = await rows(app)
            response = await (apply(client, ticket) if field == "suppression" else change(client, ticket))
            assert response.status_code == 409
            assert await rows(app) == before

    asyncio.run(run())


def test_input_ownership_kind_expiry_and_clock_refusals_preserve_history(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as bob:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await schedule(app, client)
            await sign_in(bob, "bob")
            assert (await change(bob, ticket)).status_code == 404
            assert (await client.get(f"/api/alerts/previews/{ticket['id']}")).status_code == 404
            assert (await client.get(f"/api/alerts/archive/previews/{ticket['id']}")).status_code == 404
            for value in (False, 1, "true", None):
                response = await post(
                    client, "/api/alerts/maintenance/apply", dict(preview_id=ticket["id"], confirm=value)
                )
                assert response.status_code == 422
            assert (
                await client.post(
                    "/api/alerts/maintenance/apply", json=dict(preview_id=ticket["id"], confirm=True)
                )
            ).status_code == 403
            before = await rows(app)
            clock.advance(-1)
            assert (await change(client, ticket)).status_code == 409
            assert await rows(app) == before
            clock.advance(121)
            assert (await change(client, ticket)).status_code == 409
            assert (await client.get(f"/api/alerts/maintenance/previews/{ticket['id']}")).json()[
                "state"
            ] == "expired"
            fresh = await schedule(app, client)
            assert (await change(client, fresh)).status_code == 200
            assert (await bob.get(f"/api/alerts/maintenance/records/{fresh['id']}")).status_code == 404

    asyncio.run(run())
