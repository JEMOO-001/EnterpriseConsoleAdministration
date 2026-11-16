"""Real migrated temp SQLite and ASGI; private operator assertions, no native I/O."""

import asyncio
import json
from datetime import timedelta

import pytest
from sqlalchemy import delete, insert, select, update

from app.incidents.store import IncidentRepository
from app.operations.records import Actor, new_id
from app.storage.schema import alert_events, alert_heads, alert_previews, incident_events, incident_heads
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
from tests.test_alert_archives import archive_apply, archive_preview
from tests.test_saved_health_alerts import apply as evaluate
from tests.test_saved_health_alerts import opened, seed
from tests.test_saved_health_alerts import preview as evaluation_preview


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


async def preview(client, member_ids=None, *, action="create", identifier=None, revision=0, note=None):
    body = dict(action=action, revision=revision)
    if action == "create":
        body.update(title="Operator investigation", member_ids=member_ids)
    else:
        body.update(incident_id=identifier, note=note or "Operator note")
    response = await post(client, "/api/incidents/preview", body)
    assert response.status_code == 201, response.text
    return response.json()


async def apply(client, ticket):
    return await post(client, "/api/incidents/apply", dict(preview_id=ticket["id"], confirm=True))


async def snapshot(app):
    async with app.state.operations.database.transaction() as session:
        return [
            (await session.execute(select(table))).all()
            for table in (alert_heads, alert_events, incident_heads, incident_events, alert_previews)
        ]


def test_group_note_and_operator_resolution_preserve_underlying_alerts_and_exact_audit(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            native = len(peer.calls)
            anchor = (await seed(app, ["down"] * 3, other="down"))[-1]
            portal = (await evaluate(client, await evaluation_preview(client, anchor))).json()
            sharing = (
                await evaluate(client, await evaluation_preview(client, anchor, probe="sharing"))
            ).json()
            before = await snapshot(app)
            # The sharing opening is a dependent duplicate of the portal root
            # alert, so it is not its own incident opening.
            assert sharing["deduplicated"] is True and sharing["root_alert_id"] == portal["id"]
            choices = (await client.get("/api/incidents/openings")).json()
            assert {item["id"] for item in choices["members"]} == {portal["id"]}
            assert choices["limited"] is False
            ticket = await preview(client, [portal["id"]])
            assert ticket["proposed_status"] == "open" and all(
                member["verified_opening"] for member in ticket["members"]
            )
            assert len((await snapshot(app))[2]) == 0
            created = await apply(client, ticket)
            assert created.status_code == 200 and created.json()["revision"] == 1
            identifier = created.json()["incident_id"]
            note = await preview(
                client,
                action="note",
                identifier=identifier,
                revision=1,
                note="<script>plain operator text</script>\nSecond line",
            )
            assert (await apply(client, note)).json()["note"] == note["note"]
            resolution = await preview(
                client,
                action="resolve",
                identifier=identifier,
                revision=2,
                note="Operator investigation complete; health remains separate.",
            )
            responses = await asyncio.gather(apply(client, resolution), apply(client, resolution))
            assert sorted(response.status_code for response in responses) == [200, 409]
            record = next(response.json() for response in responses if response.status_code == 200)
            assert record["revision"] == 3 and record["status"] == "resolved"
            detail = (await client.get(f"/api/incidents/{identifier}")).json()
            assert detail["incident"]["status"] == "resolved" and detail["incident"]["member_count"] == 1
            assert [event["action"] for event in detail["events"]] == ["resolve", "note", "create"]
            assert all(member["current_state"] == "active" for member in detail["members"])
            assert (await client.get(f"/api/incidents/previews/{resolution['id']}")).json()[
                "result"
            ] == record
            assert (await client.get(f"/api/incidents/records/{resolution['id']}")).json() == record
            after = await snapshot(app)
            assert after[:2] == before[:2] and len(after[2]) == 1 and len(after[3]) == 3
            assert len(peer.calls) == native

    asyncio.run(run())


def test_archived_opening_stays_selectable_without_inferred_health_and_missing_member_stays_unknown(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3, start=90))[-1]
            assert (await evaluate(client, await evaluation_preview(client, anchor, 1))).json()[
                "outcome"
            ] == "recovered"
            archive = await archive_preview(client, 2)
            assert opening["id"] in archive["event_ids"]
            assert (await archive_apply(client, archive)).status_code == 200
            choices = (await client.get("/api/incidents/openings")).json()
            member = next(item for item in choices["members"] if item["id"] == opening["id"])
            assert member["verified_opening"] and member["current_state"] == "not_current"
            created = (await apply(client, await preview(client, [opening["id"]]))).json()
            identifier = created["incident_id"]
            async with app.state.operations.database.transaction() as session:
                await session.execute(delete(alert_events).where(alert_events.c.id == opening["id"]))
            detail = (await client.get(f"/api/incidents/{identifier}")).json()
            assert detail["members"][0]["verified_opening"] is False
            assert detail["members"][0]["current_state"] == "unknown"
            assert detail["members"][0]["opened_at"] is None
            # Operator resolution can preserve an unknown member without inventing verified health.
            resolution = await preview(client, action="resolve", identifier=identifier, revision=1)
            assert resolution["members"][0]["verified_opening"] is False
            assert (await apply(client, resolution)).json()["status"] == "resolved"

    asyncio.run(run())


def test_unreadable_current_head_preserves_verified_opening_and_unknown_current_state(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_heads).values(last_evaluation="synthetic-incomplete-current-head")
                )
            page = (await client.get("/api/incidents/openings")).json()
            member = next(member for member in page["members"] if member["id"] == opening["id"])
            assert member["verified_opening"] is True
            assert member["opened_at"] == opening["evaluated_at"]
            assert member["anchor_id"] == opening["evidence"]["anchor_id"]
            assert member["current_state"] == "unknown" and member["policy_revision"] is None
            ticket = await preview(client, [opening["id"]])
            assert ticket["members"][0] == member
            assert (await apply(client, ticket)).status_code == 200

    asyncio.run(run())


@pytest.mark.parametrize("drift", ["source", "proposal", "target", "expiry", "rollback"])
def test_changed_incident_proposal_or_source_refuses_without_partial_writes(peer, drift):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            ticket = await preview(client, [opening["id"]])
            if drift == "source":
                clock.advance(30)
                anchor = (await seed(app, ["healthy"] * 3, start=90))[-1]
                assert (
                    await evaluate(client, await evaluation_preview(client, anchor, 1))
                ).status_code == 200
            elif drift in ("proposal", "target"):
                payload = {
                    **ticket,
                    **(
                        {"title": "Unconfirmed replacement"}
                        if drift == "proposal"
                        else {"incident_id": new_id()}
                    ),
                }
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(alert_previews)
                        .where(alert_previews.c.id == ticket["id"])
                        .values(payload=json.dumps(payload))
                    )
            else:
                clock.advance(120 if drift == "expiry" else -1)
            before = await snapshot(app)
            response = await apply(client, ticket)
            assert response.status_code == 409
            assert await snapshot(app) == before

    asyncio.run(run())


def test_incident_revision_race_and_reserved_resolution_after100_entries(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            created = (await apply(client, await preview(client, [opening["id"]]))).json()
            identifier = created["incident_id"]
            first = await preview(client, action="note", identifier=identifier, revision=1)
            second = await preview(client, action="note", identifier=identifier, revision=1)
            responses = await asyncio.gather(apply(client, first), apply(client, second))
            assert sorted(response.status_code for response in responses) == [200, 409]
            for revision in range(2, 100):
                note = await preview(
                    client,
                    action="note",
                    identifier=identifier,
                    revision=revision,
                    note=f"Operator entry {revision}",
                )
                assert (await apply(client, note)).status_code == 200
            before = await snapshot(app)
            refusal = await post(
                client,
                "/api/incidents/preview",
                dict(
                    action="note",
                    incident_id=identifier,
                    revision=100,
                    note="Cannot spend reserved close slot",
                ),
            )
            assert refusal.status_code == 409
            resolution = await preview(client, action="resolve", identifier=identifier, revision=100)
            assert (await apply(client, resolution)).json()["revision"] == 101
            after = await snapshot(app)
            assert after[:2] == before[:2] and len(after[3]) == 101
            assert {row.id: row.payload for row in before[3]}.items() <= {
                row.id: row.payload for row in after[3]
            }.items()
            pages, start = [], 0
            while start != -1:
                detail = (await client.get(f"/api/incidents/{identifier}?start={start}")).json()
                pages.extend(detail["events"])
                start = detail["next_start"]
            assert [item["revision"] for item in pages] == list(range(101, 0, -1))

    asyncio.run(run())


def test_creation_caps_do_not_block_existing_operator_resolution(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as bob:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            first = None
            for _ in range(100):
                created = (await apply(client, await preview(client, [opening["id"]]))).json()
                first = first or created["incident_id"]
            response = await post(
                client,
                "/api/incidents/preview",
                dict(action="create", revision=0, title="Over cap", member_ids=[opening["id"]]),
            )
            assert response.status_code == 409 and response.json()["code"] == "INCIDENT_CAPACITY"
            # Direct global-count fixture, not900 public lifecycles or another operator's verified members.
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(incident_heads),
                    [
                        dict(
                            id=new_id(),
                            portal=PORTAL,
                            actor_key=f"synthetic-{number // 100}",
                            actor=f"synthetic-{number // 100}",
                            title="Synthetic capacity duty",
                            revision=1,
                            status="open",
                            member_ids=json.dumps([new_id()]),
                            created_at=clock.now(),
                            updated_at=clock.now(),
                        )
                        for number in range(900)
                    ],
                )
            await sign_in(bob, "bob")
            response = await post(
                bob,
                "/api/incidents/preview",
                dict(action="create", revision=0, title="Global cap", member_ids=[new_id()]),
            )
            assert response.status_code == 409 and response.json()["code"] == "INCIDENT_CAPACITY"
            resolution = await preview(client, action="resolve", identifier=first, revision=1)
            assert (await apply(client, resolution)).status_code == 200

    asyncio.run(run())


def test_private_members_closed_inputs_csrf_kind_and_read_pages(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as bob:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            await sign_in(bob, "bob")
            body = dict(action="create", revision=0, title="Private", member_ids=[opening["id"]])
            assert (await post(bob, "/api/incidents/preview", body)).status_code == 404
            for patch in (
                {"member_ids": [opening["id"], opening["id"]]},
                {"title": "x\u202ey"},
                {"title": 12},
                {"note": "unexpected"},
                {"extra": "reject"},
                {"revision": True},
            ):
                assert (await post(client, "/api/incidents/preview", {**body, **patch})).status_code == 422
            assert (await client.post("/api/incidents/preview", json=body)).status_code == 403
            ticket = await preview(client, [opening["id"]])
            assert (await evaluate(client, ticket)).status_code == 404
            assert (await client.get(f"/api/alerts/previews/{ticket['id']}")).status_code == 404
            assert (await apply(bob, ticket)).status_code == 404
            assert (await apply(client, ticket)).status_code == 200
            identifier = ticket["incident_id"]
            assert (await bob.get(f"/api/incidents/{identifier}")).status_code == 404
            assert (await bob.get(f"/api/incidents/records/{ticket['id']}")).status_code == 404
            assert (await bob.get("/api/incidents")).json()["incidents"] == []
            for path in (
                "/api/incidents?start=120",
                "/api/incidents?start=0&start=20",
                "/api/incidents/openings?start=2220",
                f"/api/incidents/{identifier}?start=1",
            ):
                assert (await client.get(path)).status_code == 422

    asyncio.run(run())


def test_empty_opening_page_requires_explicit_next_and_malformed_evidence_stays_limited(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            for revision in range(1, 21):
                clock.advance(30)
                anchor = (await seed(app, ["unknown"], start=10))[-1]
                assert (
                    await evaluate(client, await evaluation_preview(client, anchor, revision))
                ).status_code == 200
            first = (await client.get("/api/incidents/openings")).json()
            assert first["members"] == [] and first["next_start"] == 20 and first["limited"] is False
            last = (await client.get("/api/incidents/openings?start=20")).json()
            assert [member["id"] for member in last["members"]] == [opening["id"]]
            assert last["next_start"] == -1
            async with app.state.operations.database.transaction() as session:
                latest = (
                    await session.execute(
                        select(alert_events.c.id).where(alert_events.c.id != opening["id"]).limit(1)
                    )
                ).scalar_one()
                await session.execute(
                    update(alert_events)
                    .where(alert_events.c.id == latest)
                    .values(payload="synthetic-incomplete")
                )
            limited = (await client.get("/api/incidents/openings")).json()
            assert limited["limited"] is True and limited["members"] == [] and limited["next_start"] == 20

    asyncio.run(run())


def test_upgrade0016_preserves_private_maintenance_heads_audit_and_applied_receipt(tmp_path):
    from app.alerts.models import MaintenanceWindow
    from app.alerts.rules.maintenance_models import MaintenancePreview, MaintenanceResult
    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator
    from app.storage.schema import alert_maintenance_events, alert_maintenance_heads

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0016_alert_maintenance"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        now = ManualClock().now()
        owner = dict(portal=PORTAL, actor_key="alice", actor="alice")
        identifier = "a" * 32
        window = MaintenanceWindow(
            id=identifier,
            starts_at=now + timedelta(minutes=2),
            ends_at=now + timedelta(minutes=3),
            reason="investigation",
        )
        preview = MaintenancePreview(
            id=identifier,
            probe="portal",
            revision=0,
            maintenance_revision=0,
            action="schedule",
            created_at=now,
            expires_at=now + timedelta(minutes=2),
            window=window,
        )
        result = MaintenanceResult(
            id=identifier,
            probe="portal",
            revision=0,
            maintenance_revision=1,
            action="schedule",
            changed_at=now,
            window=window,
        )
        location = DatabaseLocation.sqlite_file(tmp_path / "previous-maintenance.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        tables = (alert_maintenance_heads, alert_maintenance_events, alert_previews)
        async with previous.transaction() as session:
            await session.execute(
                insert(alert_maintenance_heads).values(
                    **owner, probe="portal", revision=1, changed_at=now, window=window.model_dump_json()
                )
            )
            await session.execute(
                insert(alert_maintenance_events).values(
                    id=identifier,
                    **owner,
                    probe="portal",
                    revision=1,
                    action="schedule",
                    changed_at=now,
                    payload=result.model_dump_json(),
                )
            )
            await session.execute(
                insert(alert_previews).values(
                    id=identifier,
                    **owner,
                    session_ref="synthetic-session",
                    kind="maintenance",
                    created_at=now,
                    expires_at=preview.expires_at,
                    witness="f" * 64,
                    payload=preview.model_dump_json(),
                    result=result.model_dump_json(),
                )
            )
            before = [(await session.execute(select(table))).all() for table in tables]
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert [(await session.execute(select(table))).all() for table in tables] == before
            assert (await session.execute(select(incident_heads))).all() == []
            assert (await session.execute(select(incident_events))).all() == []
        async with upgraded._engine.begin() as connection:
            with pytest.raises(RuntimeError, match="maintenance"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0016_alert_maintenance")
                )
        # The refused downgrade drops the 0033 approvals table, the 0032 webhook-secret column and the diagnostics-only 0031 snapshots first,
        # then the guard refuses: the revision stops at 0030, data intact (same
        # convention as test_downgrade_drops_diagnostics_then_refuses_older_duties).
        # Read the revision on the raw connection: status() would mark the
        # below-head database not-ready and block the data checks below.
        async with upgraded._engine.begin() as connection:
            assert await connection.run_sync(SchemaMigrator.current) == "0030_alert_quiet_hours_notifications"
        async with upgraded.transaction() as session:
            assert (await session.execute(select(incident_heads))).all() == []
        await upgraded.close()

    asyncio.run(run())


def test_final_real_session_expiry_rolls_back_incident_head_event_and_receipt(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            ticket = await preview(client, [opening["id"]])
            original = IncidentRepository.save
            store = app.state.auth_service._store
            record = store.find(client.cookies.get(COOKIE))
            before = await snapshot(app)

            async def expire(self, *args):
                await original(self, *args)
                store.expire(record.key)

            monkeypatch.setattr(IncidentRepository, "save", expire)
            assert (await apply(client, ticket)).status_code == 401
            assert await snapshot(app) == before
            monkeypatch.setattr(IncidentRepository, "save", original)
            await sign_in(client)
            assert (await client.get(f"/api/incidents/previews/{ticket['id']}")).status_code == 404
            assert (await apply(client, await preview(client, [opening["id"]]))).status_code == 200

    asyncio.run(run())


def test_cancelled_apply_drains_to_exact_durable_receipt_after_cleanup_and_new_session(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            ticket = await preview(client, [opening["id"]])
            service = app.state.operations.alerts.incidents
            original = service.repository.save
            entered, release = asyncio.Event(), asyncio.Event()

            async def hold(*args):
                await original(*args)
                entered.set()
                await release.wait()

            monkeypatch.setattr(service.repository, "save", hold)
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
                receipt = (await client.get(f"/api/incidents/previews/{ticket['id']}")).json()
                assert receipt["state"] == "applied"
                assert (await apply(client, ticket)).status_code == 409
                clock.advance(86401)
                await sign_in(client)
                await preview(client, action="note", identifier=ticket["incident_id"], revision=1)
                assert (await client.get(f"/api/incidents/previews/{ticket['id']}")).status_code == 404
                assert (await client.get(f"/api/incidents/records/{ticket['id']}")).json() == receipt[
                    "result"
                ]
                assert len((await snapshot(app))[3]) == 1
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())
