"""Incident request original identity, final clock and bounded recovery; synthetic ASGI."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, func, insert, inspect, select, update

from app.incidents.request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.incidents.request_store import IncidentRequestRepository
from app.incidents.requests import IncidentRequestService
from app.incidents.store import IncidentRepository
from app.operations.records import Actor
from app.storage.schema import (
    alert_events,
    alert_heads,
    alert_previews,
    archive_request_claims,
    archive_requests,
    incident_events,
    incident_heads,
    incident_request_claims,
    incident_requests,
)
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, console, post, sign_in, sign_out
from tests.test_incidents import apply, preview
from tests.test_incidents import peer as peer
from tests.test_saved_health_alerts import opened


async def duties(app):
    async with app.state.operations.database.transaction() as session:
        return [
            (await session.execute(select(table))).all()
            for table in (alert_heads, alert_events, incident_heads, incident_events)
        ]


@pytest.mark.parametrize("offset", [120, -1])
def test_incident_final_clock_loss_rolls_back_health_incident_audit_and_receipt(peer, monkeypatch, offset):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            ticket = await preview(client, [opening["id"]])
            before = await duties(app)
            original = IncidentRepository.save

            async def moved_clock(self, *args):
                await original(self, *args)
                clock.advance(offset)

            monkeypatch.setattr(IncidentRepository, "save", moved_clock)
            answer = await apply(client, ticket)
            assert answer.status_code == 409, answer.text
            assert await duties(app) == before
            recorded = (await client.get("/api/incidents/requests/" + ticket["id"])).json()
            assert recorded["proposal"] == ticket and recorded["outcome"] is None
            assert (await apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(
                        select(alert_previews.c.result).where(alert_previews.c.id == ticket["id"])
                    )
                ).scalar_one() is None

    asyncio.run(run())


def test_incident_saved_original_state_cannot_bypass_its_preview_witness(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            ticket = await preview(client, [opening["id"]])
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_previews)
                    .where(alert_previews.c.id == ticket["id"])
                    .values(payload=json.dumps({**ticket, "state": "expired"}))
                )
            before = await duties(app)
            answer = await apply(client, ticket)
            assert answer.status_code == 409, answer.text
            assert await duties(app) == before

    asyncio.run(run())


def test_incident_receipt_refuses_mismatched_positive_result(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            _, opening = await opened(app, client)
            ticket = await preview(client, [opening["id"]])
            result = (await apply(client, ticket)).json()
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_previews)
                    .where(alert_previews.c.id == ticket["id"])
                    .values(result=json.dumps({**result, "incident_id": "f" * 32}))
                )
            answer = await client.get("/api/incidents/previews/" + ticket["id"])
            assert answer.status_code == 409, answer.text

    asyncio.run(run())


BASE = "/api/incidents"


@asynccontextmanager
async def scenario():
    async with console(worker_enabled=False) as app, browser(app) as client:
        clock = app.state.operations.alerts.clock = ManualClock()
        await sign_in(client)
        _, opening = await opened(app, client)
        yield app, client, clock, opening


def test_owned_original_outcome_survive_source_cleanup_receipt_cleanup_and_new_signin(peer):
    async def run():
        async with scenario() as (app, client, clock, opening), browser(app) as other:
            ticket = await preview(client, [opening["id"]])
            result = (await apply(client, ticket)).json()
            path = BASE + "/requests/" + ticket["id"]
            record = (await client.get(path)).json()
            assert record["proposal"] == ticket and record["outcome"] == result
            assert (await client.get(BASE + "/requests")).json()["records"] == [record]
            async with app.state.operations.database.transaction() as session:
                raw = (await session.execute(select(incident_requests.c.payload))).scalar_one()
                await session.execute(delete(alert_events))
                await session.execute(delete(alert_heads))
            clock.advance(90_000)
            await preview(client, action="note", identifier=ticket["incident_id"], revision=1)
            assert (await client.get(BASE + "/previews/" + ticket["id"])).status_code == 404
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(incident_request_claims))).all() == []
                assert (await session.execute(select(incident_requests.c.payload))).scalar_one() == raw
            await sign_out(client)
            await sign_in(client)
            native = len(peer.calls)
            assert (await client.get(path)).json() == record
            assert (await apply(client, ticket)).status_code == 404
            assert len(peer.calls) == native
            await sign_in(other, "bob")
            assert (await other.get(path)).status_code == 404
            assert (await other.get(BASE + "/requests")).json()["records"] == []
            for suffix in ("?start=1", "?start=0&start=20", "?owner=bob"):
                assert (await client.get(BASE + "/requests" + suffix)).status_code == 422

    asyncio.run(run())


@pytest.mark.parametrize("scope", ["owner", "global"])
def test_full_history_cannot_strand_create_notes_or101st_operator_close(peer, scope):
    async def run():
        async with scenario() as (app, client, clock, opening):
            before = await duties(app)
            bound = REQUEST_OWNER_LIMIT if scope == "owner" else REQUEST_GLOBAL_LIMIT
            # Count fixtures, not12500/125000 public request lifecycles.
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(incident_requests),
                    [
                        {
                            "id": "f" + f"{index:031x}",
                            "portal": PORTAL,
                            "actor": "alice"
                            if scope == "owner"
                            else f"fixture-{index // REQUEST_OWNER_LIMIT}",
                            "actor_key": "alice"
                            if scope == "owner"
                            else f"fixture-{index // REQUEST_OWNER_LIMIT}",
                            "requested_at": clock.now(),
                            "payload": "{}",
                        }
                        for index in range(bound)
                    ],
                )
            ticket = await preview(client, [opening["id"]])
            created = await apply(client, ticket)
            assert created.status_code == 200, created.text
            identifier = ticket["incident_id"]
            assert (await apply(client, ticket)).status_code == 409
            for revision in range(1, 100):
                ticket = await preview(client, action="note", identifier=identifier, revision=revision)
                assert (await apply(client, ticket)).status_code == 200
            refused = await post(
                client,
                BASE + "/preview",
                dict(action="note", incident_id=identifier, revision=100, note="No more ordinary notes"),
            )
            assert refused.status_code == 409
            closing = await preview(client, action="resolve", identifier=identifier, revision=100)
            answer = await apply(client, closing)
            assert answer.status_code == 200, answer.text
            result = answer.json()
            assert result["revision"] == 101 and result["status"] == "resolved"
            assert (await client.get(BASE + "/requests/" + closing["id"])).status_code == 404
            assert (await client.get(BASE + "/records/" + closing["id"])).json() == result
            assert (await apply(client, closing)).status_code == 409
            after = await duties(app)
            assert after[:2] == before[:2] and len(after[2]) == 1 and len(after[3]) == 101
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(select(func.count()).select_from(incident_requests))
                ).scalar_one() == bound
                assert len((await session.execute(select(incident_request_claims))).all()) == 101

    asyncio.run(run())


@pytest.mark.parametrize(
    "phase,loss", [("registration", "lease"), ("registration", "expiry"), ("save", "lease")]
)
def test_final_loss_preserves_unknown_only_after_committed_registration(peer, monkeypatch, phase, loss):
    async def run():
        async with scenario() as (app, client, clock, opening):
            ticket = await preview(client, [opening["id"]])
            before = await duties(app)
            store = app.state.auth_service._store
            identity = store.find(client.cookies.get(COOKIE))
            target = IncidentRequestRepository if phase == "registration" else IncidentRepository
            method = "consume" if phase == "registration" else "save"
            original = getattr(target, method)

            async def lose(self, *args):
                await original(self, *args)
                if loss == "lease":
                    store.expire(identity.key)
                else:
                    clock.advance(120)

            monkeypatch.setattr(target, method, lose)
            assert (await apply(client, ticket)).status_code == (401 if loss == "lease" else 409)
            assert await duties(app) == before
            async with app.state.operations.database.transaction() as session:
                for table in (incident_requests, incident_request_claims):
                    assert len((await session.execute(select(table))).all()) == (1 if phase == "save" else 0)
            if phase == "save":
                await sign_in(client)
                record = (await client.get(BASE + "/requests/" + ticket["id"])).json()
                assert record["proposal"] == ticket and record["outcome"] is None
                assert (await apply(client, ticket)).status_code == 404

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["parallel", "cancel"])
def test_same_id_race_and_cancelled_registration_leave_one_request_claim_result(peer, monkeypatch, mode):
    async def run():
        async with scenario() as (app, client, clock, opening):
            ticket = await preview(client, [opening["id"]])
            if mode == "parallel":
                answers = await asyncio.gather(apply(client, ticket), apply(client, ticket))
                assert sorted(answer.status_code for answer in answers) == [200, 409]
            else:
                entered, release = asyncio.Event(), asyncio.Event()
                original = IncidentRequestRepository.consume

                async def held(self, *args):
                    await original(self, *args)
                    entered.set()
                    await release.wait()

                monkeypatch.setattr(IncidentRequestRepository, "consume", held)
                store = app.state.auth_service._store
                lease = store.lease(store.find(client.cookies.get(COOKIE)))
                pending = asyncio.create_task(
                    app.state.operations.alerts.incidents.apply(
                        Actor.of(PORTAL, "alice"), lease.session_reference(), ticket["id"], lease.confirm
                    )
                )
                try:
                    await asyncio.wait_for(entered.wait(), 2)
                    pending.cancel()
                    release.set()
                    with pytest.raises(asyncio.CancelledError):
                        await pending
                finally:
                    release.set()
                    if not pending.done():
                        await pending
            assert (await client.get(BASE + "/requests/" + ticket["id"])).json()["outcome"]["id"] == ticket[
                "id"
            ]
            assert (await apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                for table in (incident_requests, incident_request_claims, incident_events):
                    assert len((await session.execute(select(table))).all()) == 1

    asyncio.run(run())


def test_corrupt_positive_is_unknown_and_delayed_read_loses_session_authority(peer, monkeypatch):
    async def run():
        async with scenario() as (app, client, clock, opening):
            ticket = await preview(client, [opening["id"]])
            result = (await apply(client, ticket)).json()
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(incident_events).values(payload=json.dumps({**result, "incident_id": "f" * 32}))
                )
            path = BASE + "/requests/" + ticket["id"]
            record = (await client.get(path)).json()
            assert record["proposal"] == ticket and record["outcome"] is None and record["limited"]
            entered, release = asyncio.Event(), asyncio.Event()
            original = IncidentRequestService.project

            async def held(self, *args):
                result = await original(self, *args)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(IncidentRequestService, "project", held)
            pending = asyncio.create_task(client.get(path))
            try:
                await asyncio.wait_for(entered.wait(), 2)
                await sign_out(client)
                release.set()
                assert (await pending).status_code == 401
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_empty_limited_request_page_keeps_continuation_without_source_read(peer):
    async def run():
        async with scenario() as (app, client, clock, opening):
            ticket = await preview(client, [opening["id"]])
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(incident_requests),
                    [
                        {
                            "id": f"{index:032x}",
                            "portal": PORTAL,
                            "actor": "alice",
                            "actor_key": "alice",
                            "requested_at": clock.now(),
                            "payload": json.dumps(
                                {**ticket, "id": f"{index:032x}", "incident_id": f"{index:032x}"}
                            )
                            if index == 1
                            else "{}",
                        }
                        for index in range(1, 22)
                    ],
                )
            native = len(peer.calls)
            first = (await client.get(BASE + "/requests")).json()
            assert first["records"] == [] and first["limited"] and first["next_start"] == 20
            last = (await client.get(BASE + "/requests?start=20")).json()
            assert len(last["records"]) == 1 and last["records"][0]["outcome"] is None
            assert len(peer.calls) == native

    asyncio.run(run())


def test_physical0023_archive_requests_claims_index_and_fk_survive_upgrade_and_refuse_downgrade(
    tmp_path, monkeypatch
):
    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0023_archive_requests"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "incident-requests.sqlite3")
        old = Database(location, migrator=Previous())
        assert await old.open()
        now, owner = ManualClock().now(), dict(portal=PORTAL, actor_key="alice", actor="alice")
        async with old.transaction() as session:
            await session.execute(
                insert(archive_requests).values(
                    id="a" * 32, **owner, requested_at=now, payload='{"physical0023":"preserved"}'
                )
            )
            await session.execute(
                insert(alert_previews).values(
                    id="b" * 32,
                    **owner,
                    kind="evaluation",
                    session_ref="synthetic-session-digest",
                    created_at=now,
                    expires_at=now + timedelta(minutes=2),
                    witness="c" * 64,
                    payload='{"physical0023-parent":"preserved"}',
                    result=None,
                )
            )
            await session.execute(
                insert(archive_request_claims).values(
                    id="b" * 32, **owner, requested_at=now, witness="d" * 64
                )
            )
            before = [
                (await session.execute(select(table))).all()
                for table in (archive_requests, archive_request_claims, alert_previews)
            ]
        await old.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert [
                (await session.execute(select(table))).all()
                for table in (archive_requests, archive_request_claims, alert_previews)
            ] == before
        async with upgraded._engine.begin() as connection:
            indexes = await connection.run_sync(lambda sync: inspect(sync).get_indexes("archive_requests"))
            keys = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("archive_request_claims")
            )
            assert any(item["name"] == "ix_archive_requests_owner" for item in indexes)
            assert (
                keys[0]["referred_table"] == "alert_previews" and keys[0]["options"]["ondelete"] == "CASCADE"
            )
            with pytest.raises(RuntimeError, match="archive request duties"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0023_archive_requests")
                )
            assert "incident_requests" in await connection.run_sync(
                lambda sync: inspect(sync).get_table_names()
            )
        await upgraded.close()

    asyncio.run(run())
    migration = import_module("migrations.versions.0024_incident_requests")
    monkeypatch.setattr(migration.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(migration.op, "get_bind", lambda: pytest.fail("Offline bind reached."))
    with pytest.raises(RuntimeError, match="online downgrade"):
        migration.downgrade()


@pytest.mark.parametrize("duty", ["history", "claim"])
def test_new_incident_duties_refuse_downgrade_before_first_ddl_when_older_duties_empty(peer, duty):
    from app.storage.migrations import SchemaMigrator

    async def run():
        async with console(worker_enabled=False) as app:
            database = app.state.operations.database
            now, owner = ManualClock().now(), dict(portal=PORTAL, actor_key="alice", actor="alice")
            async with database.transaction() as session:
                # Physical-duty preservation fixtures, not public operator actions.
                if duty == "history":
                    await session.execute(
                        insert(incident_requests).values(
                            id="a" * 32,
                            **owner,
                            requested_at=now,
                            payload='{"preserve-incident-request":true}',
                        )
                    )
                else:
                    await session.execute(
                        insert(alert_previews).values(
                            id="b" * 32,
                            **owner,
                            kind="evaluation",
                            session_ref="synthetic-session-digest",
                            created_at=now,
                            expires_at=now + timedelta(minutes=2),
                            witness="c" * 64,
                            payload="{}",
                            result=None,
                        )
                    )
                    await session.execute(
                        insert(incident_request_claims).values(
                            id="b" * 32, **owner, requested_at=now, witness="d" * 64
                        )
                    )
                table = incident_requests if duty == "history" else incident_request_claims
                before = (await session.execute(select(table))).all()
                assert len(before) == 1
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="incident request duties"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0023_archive_requests")
                    )
                assert table.name in await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            async with database.transaction() as session:
                assert (await session.execute(select(table))).all() == before

    asyncio.run(run())
