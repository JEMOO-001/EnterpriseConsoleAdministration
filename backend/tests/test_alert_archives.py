"""Real migrated temp SQLite/ASGI/private sessions; saved synthetic jobs, never live I/O."""

import asyncio
import json
from datetime import timedelta

import pytest
from sqlalchemy import select, update

from app.alerts.rules.archive_store import ArchiveRepository
from app.operations.records import Actor
from app.storage.schema import alert_archives, alert_events, alert_heads, alert_previews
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
from tests.test_saved_health_alerts import apply, fill_policy, opened, preview, seed


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


async def archive_preview(client, revision, probe="portal"):
    response = await post(client, "/api/alerts/archive/preview", {"probe": probe, "revision": revision})
    assert response.status_code == 201, response.text
    return response.json()


async def archive_apply(client, ticket):
    return await post(client, "/api/alerts/archive/apply", {"preview_id": ticket["id"], "confirm": True})


async def small_history(app, client):
    _, opening = await opened(app, client)
    for revision in range(1, 4):
        app.state.operations.alerts.clock.advance(30)
        anchor = (await seed(app, ["down"], start=10))[-1]
        assert (await apply(client, await preview(client, anchor, revision))).status_code == 200
    return opening


async def snapshot(app):
    async with app.state.operations.database.transaction() as session:
        return [
            (await session.execute(select(table))).all()
            for table in (alert_heads, alert_events, alert_previews, alert_archives)
        ]


def test_archive_preserves_all_payloads_active_latest_receipts_and_reopens_full_history(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            native = len(peer.calls)
            opening = await fill_policy(app, client, "down")
            before = await snapshot(app)
            state = (await client.get("/api/alerts")).json()["rules"][0]
            latest = state["last_evaluation"]
            assert state["retained_evaluations"] == 100 and state["archived_evaluations"] == 0
            ticket = await archive_preview(client, 100)
            assert len(ticket["event_ids"]) == 98
            assert opening["id"] not in ticket["event_ids"] and latest["id"] not in ticket["event_ids"]
            assert (await client.get(f"/api/alerts/previews/{ticket['id']}")).status_code == 404
            assert (await apply(client, ticket)).status_code == 404
            responses = await asyncio.gather(archive_apply(client, ticket), archive_apply(client, ticket))
            assert sorted(response.status_code for response in responses) == [200, 409]
            result = next(response.json() for response in responses if response.status_code == 200)
            assert result["revision"] == 101 and result["moved_count"] == 98
            assert result["retained_evaluations"] == 2 and result["archived_evaluations"] == 98
            after = await snapshot(app)
            assert len(after[1]) == len(before[1]) == 100 and len(after[3]) == 1
            assert {row.id: row.payload for row in after[1]} == {row.id: row.payload for row in before[1]}
            assert {row.id: row.result for row in after[2] if row.kind == "evaluation"} == {
                row.id: row.result for row in before[2]
            }
            current = (await client.get("/api/alerts")).json()["rules"][0]
            for key in ("active_alert", "active_since", "active_evidence", "last_evaluation"):
                assert current[key] == state[key]
            assert current["revision"] == 101 and current["retained_evaluations"] == 2
            recent = (await client.get("/api/alerts/history")).json()
            assert recent["view"] == "recent"
            assert {event["id"] for event in recent["events"]} == {opening["id"], latest["id"]}
            archived = []
            start = 0
            while start != -1:
                page = (await client.get(f"/api/alerts/history?view=archived&start={start}")).json()
                assert page["view"] == "archived"
                archived.extend(page["events"])
                start = page["next_start"]
            assert {event["id"] for event in archived} == set(ticket["event_ids"])
            receipt = (await client.get(f"/api/alerts/archive/previews/{ticket['id']}")).json()
            assert receipt["state"] == "applied" and receipt["result"] == result
            assert (await client.get(f"/api/alerts/archive/records/{ticket['id']}")).json() == result
            stale = await post(
                client,
                "/api/alerts/preview",
                {
                    "probe": "portal",
                    "revision": 101,
                    "anchor_id": latest["evidence"]["anchor_id"],
                },
            )
            assert stale.status_code == 409 and stale.json()["code"] == "ALREADY_EVALUATED"
            clock.advance(30)
            anchor = (await seed(app, ["down"], start=10))[-1]
            added = await apply(client, await preview(client, anchor, 101))
            assert added.status_code == 200 and added.json()["revision"] == 102
            assert added.json()["outcome"] == "unchanged" and added.json()["inbox"] is False
            assert len(peer.calls) == native

    asyncio.run(run())


@pytest.mark.parametrize("drift", ["evaluation", "expiry", "rollback", "payload"])
def test_archive_preview_drift_refuses_without_membership_or_audit_changes(peer, drift):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            if drift == "evaluation":
                clock.advance(30)
                anchor = (await seed(app, ["down"], start=10))[-1]
                assert (await apply(client, await preview(client, anchor, 4))).status_code == 200
            elif drift == "payload":
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(alert_events)
                        .where(alert_events.c.id == ticket["event_ids"][0])
                        .values(payload="synthetic-changed-payload")
                    )
            else:
                clock.advance(120 if drift == "expiry" else -1)
            before = await snapshot(app)
            response = await archive_apply(client, ticket)
            assert response.status_code == 409
            assert await snapshot(app) == before

    asyncio.run(run())


def test_archive_and_evaluation_share_revision_fence_and_final_expiry_rolls_back(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            original = ArchiveRepository.save
            store = app.state.auth_service._store
            record = store.find(client.cookies.get(COOKIE))
            before = await snapshot(app)

            async def lose_authority(self, *args):
                await original(self, *args)
                store.expire(record.key)

            monkeypatch.setattr(ArchiveRepository, "save", lose_authority)
            assert (await archive_apply(client, ticket)).status_code == 401
            assert await snapshot(app) == before
            monkeypatch.setattr(ArchiveRepository, "save", original)
            await sign_in(client)
            assert (await client.get(f"/api/alerts/archive/previews/{ticket['id']}")).status_code == 404
            ticket = await archive_preview(client, 4)
            clock.advance(30)
            anchor = (await seed(app, ["down"], start=10))[-1]
            evaluation = await preview(client, anchor, 4)
            responses = await asyncio.gather(archive_apply(client, ticket), apply(client, evaluation))
            assert sorted(response.status_code for response in responses) == [200, 409]
            current = (await client.get("/api/alerts")).json()["rules"][0]
            assert current["revision"] == 5
            rows = await snapshot(app)
            assert len(rows[3]) == (1 if responses[0].status_code == 200 else 0)

    asyncio.run(run())


def test_archive_lost_reply_has_owned_receipt_and_durable_record_without_replay(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            service = app.state.operations.alerts.archives
            original = service.archive_repository.save
            entered, release = asyncio.Event(), asyncio.Event()

            async def hold(*args):
                await original(*args)
                entered.set()
                await release.wait()

            monkeypatch.setattr(service.archive_repository, "save", hold)
            store = app.state.auth_service._store
            lease = store.lease(store.find(client.cookies.get(COOKIE)))
            pending = asyncio.create_task(
                service.apply(
                    Actor.of(PORTAL, "alice"),
                    lease.session_reference(),
                    ticket["id"],
                    lease.confirm,
                )
            )
            try:
                await asyncio.wait_for(entered.wait(), 2)
                pending.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                receipt = (await client.get(f"/api/alerts/archive/previews/{ticket['id']}")).json()
                assert receipt["state"] == "applied"
                record = (await client.get(f"/api/alerts/archive/records/{ticket['id']}")).json()
                assert receipt["result"] == record and record["moved_count"] == 2
                assert (await archive_apply(client, ticket)).status_code == 409
                assert len((await snapshot(app))[3]) == 1
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_archive_audit_survives_receipt_cleanup_and_same_owner_new_session(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as bob:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            applied = await archive_apply(client, ticket)
            assert applied.status_code == 200
            result = applied.json()
            before = await snapshot(app)

            # Cleanup is invoked only by an explicit new preview, never by the record read.
            clock.advance(86401)
            await sign_in(client)
            anchor = (await seed(app, ["down"], start=10))[-1]
            await preview(client, anchor, 5)
            assert (await client.get(f"/api/alerts/archive/previews/{ticket['id']}")).status_code == 404
            assert (await client.get(f"/api/alerts/archive/records/{ticket['id']}")).json() == result
            after = await snapshot(app)
            assert ticket["id"] not in {row.id for row in after[2]}
            assert {row.id: row.payload for row in after[1]} == {row.id: row.payload for row in before[1]}
            assert after[3] == before[3]
            await sign_in(bob, "bob")
            assert (await bob.get(f"/api/alerts/archive/records/{ticket['id']}")).status_code == 404
            # Missing old-session receipt still does not authorize a second apply.
            assert (await archive_apply(client, ticket)).status_code == 404
            assert (await snapshot(app))[3] == before[3]

    asyncio.run(run())


def test_real_thousand_event_archive_cap_keeps_active_settlement_available(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            native = len(peer.calls)
            opening = await fill_policy(app, client, "down")
            state = (await client.get("/api/alerts")).json()["rules"][0]
            while state["archived_evaluations"] < 1000:
                while state["retained_evaluations"] < 100:
                    clock.advance(30)
                    anchor = (await seed(app, ["down"], start=10))[-1]
                    response = await apply(client, await preview(client, anchor, state["revision"]))
                    assert response.status_code == 200
                    state = (await client.get("/api/alerts")).json()["rules"][0]
                ticket = await archive_preview(client, state["revision"])
                assert opening["id"] not in ticket["event_ids"]
                response = await archive_apply(client, ticket)
                assert response.status_code == 200
                state = (await client.get("/api/alerts")).json()["rules"][0]
            while state["retained_evaluations"] < 100:
                clock.advance(30)
                anchor = (await seed(app, ["down"], start=10))[-1]
                assert (
                    await apply(client, await preview(client, anchor, state["revision"]))
                ).status_code == 200
                state = (await client.get("/api/alerts")).json()["rules"][0]
            assert state["archived_evaluations"] == 1000 and state["active_alert"] == opening["id"]
            refusal = await post(
                client,
                "/api/alerts/archive/preview",
                {
                    "probe": "portal",
                    "revision": state["revision"],
                },
            )
            assert refusal.status_code == 409 and refusal.json()["code"] == "ARCHIVE_CAPACITY"
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3, start=90))[-1]
            recovered = await apply(client, await preview(client, anchor, state["revision"]))
            assert recovered.status_code == 200 and recovered.json()["outcome"] == "recovered"
            current = (await client.get("/api/alerts")).json()["rules"][0]
            assert current["retained_evaluations"] == 101 and current["archived_evaluations"] == 1000
            assert current["active_alert"] is None and recovered.json()["alert_id"] == opening["id"]
            rows = await snapshot(app)
            assert len(rows[1]) == 1101 and sum(row.archive_id is not None for row in rows[1]) == 1000
            assert sum(len(json.loads(row.payload)["event_ids"]) for row in rows[3]) == 1000
            assert len(peer.calls) == native

    asyncio.run(run())


@pytest.mark.parametrize("intent", ["archive", "evaluation"])
def test_new_preview_refuses_clock_rollback_across_the_last_archive(peer, intent):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            clock.advance(60)
            ticket = await archive_preview(client, 4)
            assert (await archive_apply(client, ticket)).status_code == 200
            clock.advance(-30)
            before = await snapshot(app)
            if intent == "archive":
                response = await post(
                    client, "/api/alerts/archive/preview", {"probe": "portal", "revision": 5}
                )
                assert response.status_code == 409 and response.json()["code"] == "ARCHIVE_CHANGED"
            else:
                anchor = (await seed(app, ["down"], start=10))[-1]
                response = await post(
                    client,
                    "/api/alerts/preview",
                    {
                        "probe": "portal",
                        "revision": 5,
                        "anchor_id": anchor,
                    },
                )
                assert response.status_code == 409
            assert await snapshot(app) == before

    asyncio.run(run())


def test_global_pending_preview_cap_stays_bounded_without_discarding_applied_receipts(peer):
    from sqlalchemy import insert

    from app.operations.records import new_id

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            before = await snapshot(app)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(alert_previews),
                    [
                        dict(
                            id=new_id(),
                            portal=PORTAL,
                            actor_key=f"synthetic-pool-{number}",
                            actor=f"synthetic-pool-{number}",
                            session_ref="synthetic-digest",
                            kind="evaluation",
                            created_at=clock.now(),
                            expires_at=clock.now() + timedelta(seconds=120),
                            witness="f" * 64,
                            payload="synthetic-pending-only",
                            result=None,
                        )
                        for number in range(1000)
                    ],
                )
            response = await post(client, "/api/alerts/archive/preview", {"probe": "portal", "revision": 4})
            assert response.status_code == 409 and response.json()["code"] == "PREVIEW_CAPACITY"
            clock.advance(120)
            ticket = await archive_preview(client, 4)
            after = await snapshot(app)
            assert {row.id: row.result for row in after[2] if row.result is not None} == {
                row.id: row.result for row in before[2]
            }
            assert sum(row.result is None for row in after[2]) == 1
            assert ticket["state"] == "preview"

    asyncio.run(run())


def test_global_archived_event_cap_refuses_extra_archive_but_keeps_recovery_reserve(peer):
    from sqlalchemy import func, insert

    from app.operations.records import new_id

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            opening = await fill_policy(app, client, "down")
            # Count-boundary fixture for ten other owners, not ten thousand public action lifecycles.
            fixture_rows = []
            for number in range(10_000):
                identifier = new_id()
                payload = dict(
                    id=identifier,
                    probe="portal",
                    revision=number % 1000 + 1,
                    evaluated_at=clock.now().isoformat(),
                    evidence=dict(
                        anchor_id=identifier,
                        decision="unknown",
                        observations=[
                            dict(
                                job_id=identifier,
                                trace_id=None,
                                finished_at=clock.now().isoformat(),
                                observed_at=None,
                                state="unknown",
                            )
                        ],
                    ),
                    outcome="unknown",
                    inbox=False,
                    alert_id=None,
                    active_alert=None,
                    active_since=None,
                )
                fixture_rows.append(
                    dict(
                        id=identifier,
                        portal=PORTAL,
                        actor_key=f"synthetic-archive-{number // 1000}",
                        actor=f"synthetic-archive-{number // 1000}",
                        probe="portal",
                        revision=number % 1000 + 1,
                        evaluated_at=clock.now(),
                        payload=json.dumps(payload),
                        archive_id="f" * 32,
                    )
                )
            async with app.state.operations.database.transaction() as session:
                await session.execute(insert(alert_events), fixture_rows)
            response = await post(client, "/api/alerts/archive/preview", {"probe": "portal", "revision": 100})
            assert response.status_code == 409 and response.json()["code"] == "ARCHIVE_CAPACITY"
            current = (await client.get("/api/alerts")).json()["rules"][0]
            assert current["retained_evaluations"] == 100 and current["archived_evaluations"] == 0
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3, start=90))[-1]
            result = await apply(client, await preview(client, anchor, 100))
            assert result.status_code == 200 and result.json()["alert_id"] == opening["id"]
            assert result.json()["outcome"] == "recovered"
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(
                        select(func.count())
                        .select_from(alert_events)
                        .where(alert_events.c.archive_id.is_not(None))
                    )
                ).scalar_one() == 10_000

    asyncio.run(run())


def test_upgrade_from0014_preserves_full_active_history_and_both_ticket_kinds_of_duty(tmp_path):
    from datetime import timedelta

    from sqlalchemy import insert

    from app.alerts.models import Evaluation, Evidence, Observation, Preview
    from app.alerts.service import AlertService
    from app.operations.records import new_id
    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0014_saved_health_alerts"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        clock = ManualClock()
        owner = dict(portal=PORTAL, actor_key="alice", actor="alice")
        location = DatabaseLocation.sqlite_file(tmp_path / "prior-alerts.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        first = latest = None
        old_columns = {
            alert_heads: list(alert_heads.c),
            alert_events: [
                column
                for column in alert_events.c
                if column.name not in ("archive_id", "preview_id", "preview_payload")
            ],
            alert_previews: [column for column in alert_previews.c if column.name != "kind"],
        }
        async with previous.transaction() as session:
            for number in range(100):
                at = clock.now() - timedelta(seconds=3600 - number * 30)
                observations = [
                    Observation(
                        job_id=new_id(),
                        trace_id=new_id(),
                        observed_at=at - timedelta(seconds=index * 10),
                        finished_at=at - timedelta(seconds=index * 10) + timedelta(seconds=1),
                        state="down",
                    )
                    for index in range(3)
                ]
                facts = Evidence(anchor_id=observations[0].job_id, decision="down", observations=observations)
                event = Evaluation(
                    id=new_id(),
                    probe="portal",
                    revision=number + 1,
                    evaluated_at=at + timedelta(seconds=2),
                    evidence=facts,
                    outcome="opened" if number == 0 else "unchanged",
                    inbox=number == 0,
                    alert_id=first.id if first else None,
                    active_alert=first.id if first else None,
                    active_since=first.active_since if first else at + timedelta(seconds=2),
                )
                if first is None:
                    event = event.model_copy(update={"alert_id": event.id, "active_alert": event.id})
                    first = event
                latest = event
                await session.execute(
                    insert(alert_events).values(
                        id=event.id,
                        **owner,
                        probe="portal",
                        revision=event.revision,
                        evaluated_at=event.evaluated_at,
                        payload=event.model_dump_json(),
                    )
                )
            await session.execute(
                insert(alert_heads).values(
                    **owner,
                    probe="portal",
                    revision=100,
                    active_alert=first.id,
                    active_since=first.active_since,
                    active_evidence=first.evidence.model_dump_json(),
                    last_evaluation=latest.model_dump_json(),
                )
            )
            for applied in (False, True):
                ticket = Preview(
                    id=new_id(),
                    probe="portal",
                    revision=99,
                    created_at=clock.now() - timedelta(seconds=10),
                    expires_at=clock.now() + timedelta(seconds=110),
                    evidence=latest.evidence,
                    proposed="unchanged",
                    state="preview",
                )
                await session.execute(
                    insert(alert_previews).values(
                        id=ticket.id,
                        **owner,
                        session_ref="synthetic-session-digest",
                        created_at=ticket.created_at,
                        expires_at=ticket.expires_at,
                        witness="f" * 64,
                        payload=ticket.model_dump_json(),
                        result=latest.model_dump_json() if applied else None,
                    )
                )
            before = [(await session.execute(select(*columns))).all() for columns in old_columns.values()]
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        assert (await upgraded.status()).schema_version == "0033_group_sharing_approvals"
        async with upgraded.transaction() as session:
            assert [
                (await session.execute(select(*columns))).all() for columns in old_columns.values()
            ] == before
            assert all(
                value is None
                for value in (await session.execute(select(alert_events.c.archive_id))).scalars()
            )
            assert (await session.execute(select(alert_previews.c.kind))).scalars().all() == [
                "evaluation",
                "evaluation",
            ]
            assert (await session.execute(select(alert_archives))).all() == []
        status = await AlertService(upgraded, clock).status(Actor.of(PORTAL, "alice"), lambda: None)
        assert status.rules[0].revision == 100 and status.rules[0].retained_evaluations == 100
        assert status.rules[0].active_evidence == first.evidence and status.rules[0].last_evaluation == latest
        async with upgraded._engine.begin() as connection:
            with pytest.raises(RuntimeError, match="active private alerts"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0014_saved_health_alerts")
                )
        # The refused downgrade drops the 0033 approvals table, the 0032 webhook-secret column and the diagnostics-only 0031 snapshots first,
        # then 0030 refuses: the revision stops at 0030, data intact (same
        # convention as test_downgrade_drops_diagnostics_then_refuses_older_duties).
        assert (await upgraded.status()).schema_version == "0030_alert_quiet_hours_notifications"
        await upgraded.close()

    asyncio.run(run())


def test_archive_ownership_kind_confirm_csrf_closed_query_and_downgrade_guards(peer):
    async def run():
        from app.storage.migrations import SchemaMigrator

        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as bob:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            await sign_in(bob, "bob")
            assert (await bob.get(f"/api/alerts/archive/previews/{ticket['id']}")).status_code == 404
            assert (await archive_apply(bob, ticket)).status_code == 404
            for value in (False, 1, "true", None):
                response = await post(
                    client,
                    "/api/alerts/archive/apply",
                    {
                        "preview_id": ticket["id"],
                        "confirm": value,
                    },
                )
                assert response.status_code == 422
            response = await client.post(
                "/api/alerts/archive/apply",
                json={
                    "preview_id": ticket["id"],
                    "confirm": True,
                },
            )
            assert response.status_code == 403
            for query in ("view=other", "view=recent&view=archived", "start=220", "view=archived&start=2020"):
                assert (await client.get(f"/api/alerts/history?{query}")).status_code == 422
            async with app.state.operations.database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="active private alerts"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0014_saved_health_alerts")
                    )
            assert (await archive_apply(client, ticket)).status_code == 200
            assert (await bob.get(f"/api/alerts/archive/records/{ticket['id']}")).status_code == 404
            assert (await bob.get("/api/alerts/history?view=archived")).json()["events"] == []

    asyncio.run(run())
