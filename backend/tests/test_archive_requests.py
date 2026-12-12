"""Archive request identity, time and recovery tests; isolated migrated SQLite only."""

import asyncio
import json
from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, func, insert, inspect, select, update

from app.alerts.notices.archive_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.alerts.notices.archive_request_store import ArchiveRequestRepository
from app.alerts.notices.archive_requests import ArchiveRequestService
from app.alerts.rules.archive_store import ArchiveRepository
from app.operations.records import Actor
from app.storage.schema import (
    alert_archives,
    alert_events,
    alert_heads,
    alert_previews,
    archive_request_claims,
    archive_requests,
    jobs,
    maintenance_request_claims,
    maintenance_requests,
)
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, console, sign_in, sign_out
from tests.test_alert_archives import archive_apply, archive_preview, small_history
from tests.test_alert_archives import peer as peer
from tests.test_saved_health_alerts import apply, fill_policy, preview, seed


async def duties(app):
    async with app.state.operations.database.transaction() as session:
        return [
            (await session.execute(select(table))).all()
            for table in (alert_heads, alert_events, alert_archives)
        ]


@pytest.mark.parametrize("offset", [120, -1])
def test_final_archive_clock_loss_rolls_back_membership_head_audit_and_receipt(peer, monkeypatch, offset):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            before = await duties(app)
            original = ArchiveRepository.save

            async def moved_clock(self, *args):
                await original(self, *args)
                clock.advance(offset)

            monkeypatch.setattr(ArchiveRepository, "save", moved_clock)
            response = await archive_apply(client, ticket)
            assert response.status_code == 409, response.text
            assert await duties(app) == before
            recorded = (await client.get("/api/alerts/archive/requests/" + ticket["id"])).json()
            assert recorded["proposal"] == ticket and recorded["outcome"] is None
            assert (await archive_apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(
                        select(alert_previews.c.result).where(alert_previews.c.id == ticket["id"])
                    )
                ).scalar_one() is None

    asyncio.run(run())


@pytest.mark.parametrize(
    "field",
    [
        "id",
        "retained_evaluations",
        "archived_evaluations",
        "active_alert",
        "latest_event_id",
        "state",
        "created_at",
    ],
)
def test_saved_archive_original_must_match_ticket_and_current_selected_snapshot(peer, field):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            corrupt = {**ticket}
            corrupt[field] = {
                "id": "f" * 32,
                "retained_evaluations": 5,
                "archived_evaluations": 1,
                "active_alert": None,
                "latest_event_id": "e" * 32,
                "state": "expired",
                "created_at": "2026-01-01T00:00:00Z",
            }[field]
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_previews)
                    .where(alert_previews.c.id == ticket["id"])
                    .values(payload=json.dumps(corrupt))
                )
            before = await duties(app)
            response = await archive_apply(client, ticket)
            assert response.status_code == 409, response.text
            assert await duties(app) == before

    asyncio.run(run())


def test_archive_receipt_refuses_mismatched_positive_result(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            answer = await archive_apply(client, ticket)
            assert answer.status_code == 200
            result = answer.json()
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_previews)
                    .where(alert_previews.c.id == ticket["id"])
                    .values(result=json.dumps({**result, "id": "f" * 32}))
                )
            receipt = await client.get("/api/alerts/archive/previews/" + ticket["id"])
            assert receipt.status_code == 409, receipt.text

    asyncio.run(run())


BASE = "/api/alerts/archive"


def test_archive_request_is_exact_owned_and_survives_source_receipt_cleanup_new_signin(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            answer = await archive_apply(client, ticket)
            assert answer.status_code == 200
            path = BASE + "/requests/" + ticket["id"]
            record = (await client.get(path)).json()
            assert record["proposal"] == ticket and record["outcome"] == answer.json()
            assert (await client.get(BASE + "/requests")).json()["records"] == [record]
            async with app.state.operations.database.transaction() as session:
                original_payload = (await session.execute(select(archive_requests.c.payload))).scalar_one()
                await session.execute(delete(jobs))
            clock.advance(90_000)
            anchor = (await seed(app, ["down"], start=10))[-1]
            await preview(client, anchor, 5)
            assert (await client.get(BASE + "/previews/" + ticket["id"])).status_code == 404
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(archive_request_claims))).all() == []
                assert (
                    await session.execute(select(archive_requests.c.payload))
                ).scalar_one() == original_payload
            await sign_out(client)
            await sign_in(client)
            native = len(peer.calls)
            assert (await client.get(path)).json() == record
            assert (await archive_apply(client, ticket)).status_code == 404
            assert len(peer.calls) == native
            await sign_in(other, "bob")
            assert (await other.get(path)).status_code == 404
            assert (await other.get(BASE + "/requests")).json()["records"] == []
            for suffix in ("?start=1", "?start=0&start=20", "?owner=bob"):
                assert (await client.get(BASE + "/requests" + suffix)).status_code == 422

    asyncio.run(run())


@pytest.mark.parametrize("scope", ["owner", "global"])
def test_full_request_history_preserves100_real_evaluations_then_archive_and_reopening(peer, scope):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            opening = await fill_policy(app, client, "down")
            before = await duties(app)
            latest = (await client.get("/api/alerts")).json()["rules"][0]["last_evaluation"]
            ticket = await archive_preview(client, 100)
            bound = REQUEST_OWNER_LIMIT if scope == "owner" else REQUEST_GLOBAL_LIMIT
            # Capacity rows are explicit synthetic count fixtures, not public request lifecycles.
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(archive_requests),
                    [
                        {
                            "id": "f" + f"{index:031x}",
                            "portal": PORTAL,
                            "actor": "alice" if scope == "owner" else f"fixture-{index // 2500}",
                            "actor_key": "alice" if scope == "owner" else f"fixture-{index // 2500}",
                            "requested_at": clock.now(),
                            "payload": "{}",
                        }
                        for index in range(bound)
                    ],
                )
            answer = await archive_apply(client, ticket)
            assert answer.status_code == 200, answer.text
            result = answer.json()
            assert result["moved_count"] == 98 and result["retained_evaluations"] == 2
            assert opening["id"] not in result["event_ids"] and latest["id"] not in result["event_ids"]
            assert (await client.get(BASE + "/requests/" + ticket["id"])).status_code == 404
            assert (await client.get(BASE + "/records/" + ticket["id"])).json() == result
            assert (await archive_apply(client, ticket)).status_code == 409
            after = await duties(app)
            assert {row.id: row.payload for row in after[1]} == {row.id: row.payload for row in before[1]}
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(select(func.count()).select_from(archive_requests))
                ).scalar_one() == bound
                assert (await session.execute(select(archive_request_claims))).one()
            clock.advance(30)
            anchor = (await seed(app, ["down"], start=10))[-1]
            added = await apply(client, await preview(client, anchor, 101))
            assert added.status_code == 200 and added.json()["revision"] == 102
            assert added.json()["outcome"] == "unchanged"

    asyncio.run(run())


@pytest.mark.parametrize("loss", ["lease", "expiry"])
def test_final_archive_registration_loss_rolls_back_claim_and_history(peer, monkeypatch, loss):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            before = await duties(app)
            store = app.state.auth_service._store
            identity = store.find(client.cookies.get(COOKIE))
            original = ArchiveRequestRepository.consume

            async def lost(self, *args):
                await original(self, *args)
                if loss == "lease":
                    store.expire(identity.key)
                else:
                    clock.advance(120)

            monkeypatch.setattr(ArchiveRequestRepository, "consume", lost)
            assert (await archive_apply(client, ticket)).status_code == (401 if loss == "lease" else 409)
            assert await duties(app) == before
            async with app.state.operations.database.transaction() as session:
                for table in (archive_requests, archive_request_claims):
                    assert (await session.execute(select(table))).all() == []

    asyncio.run(run())


def test_final_save_session_loss_retains_recorded_unknown_and_forbids_resend(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            before = await duties(app)
            store = app.state.auth_service._store
            identity = store.find(client.cookies.get(COOKIE))
            original = ArchiveRepository.save

            async def lost(self, *args):
                await original(self, *args)
                store.expire(identity.key)

            monkeypatch.setattr(ArchiveRepository, "save", lost)
            assert (await archive_apply(client, ticket)).status_code == 401
            assert await duties(app) == before
            await sign_in(client)
            record = (await client.get(BASE + "/requests/" + ticket["id"])).json()
            assert record["proposal"] == ticket and record["outcome"] is None
            assert (await archive_apply(client, ticket)).status_code == 404

    asyncio.run(run())


def test_parallel_archive_saves_and_cancelled_registration_keep_one_claim_result(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            entered, release = asyncio.Event(), asyncio.Event()
            original = ArchiveRequestRepository.consume

            async def held(self, *args):
                await original(self, *args)
                entered.set()
                await release.wait()

            monkeypatch.setattr(ArchiveRequestRepository, "consume", held)
            store = app.state.auth_service._store
            lease = store.lease(store.find(client.cookies.get(COOKIE)))
            pending = asyncio.create_task(
                app.state.operations.alerts.archives.apply(
                    Actor.of(PORTAL, "alice"), lease.session_reference(), ticket["id"], lease.confirm
                )
            )
            try:
                await asyncio.wait_for(entered.wait(), 2)
                pending.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                record = (await client.get(BASE + "/requests/" + ticket["id"])).json()
                assert record["outcome"]["id"] == ticket["id"]
                responses = await asyncio.gather(archive_apply(client, ticket), archive_apply(client, ticket))
                assert all(answer.status_code == 409 for answer in responses)
                async with app.state.operations.database.transaction() as session:
                    for table in (archive_requests, archive_request_claims, alert_archives):
                        assert len((await session.execute(select(table))).all()) == 1
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_corrupt_saved_result_stays_unknown_and_delayed_read_revokes_on_signout(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            answer = await archive_apply(client, ticket)
            result = answer.json()
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_archives).values(payload=json.dumps({**result, "id": "f" * 32}))
                )
            path = BASE + "/requests/" + ticket["id"]
            record = (await client.get(path)).json()
            assert record["proposal"] == ticket and record["outcome"] is None and record["limited"]
            entered, release = asyncio.Event(), asyncio.Event()
            original = ArchiveRequestService.project

            async def held(self, *args):
                result = await original(self, *args)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(ArchiveRequestService, "project", held)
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


def test_empty_limited_archive_request_page_can_continue_without_source_read(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(archive_requests),
                    [
                        {
                            "id": f"{index:032x}",
                            "portal": PORTAL,
                            "actor_key": "alice",
                            "actor": "alice",
                            "requested_at": clock.now(),
                            "payload": json.dumps({**ticket, "id": f"{index:032x}"}) if index == 1 else "{}",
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


def test_upgrade0022_preserves_request_parent_claim_index_and_fk_before_any_ddl(tmp_path, monkeypatch):
    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0022_maintenance_requests"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "archive-requests.sqlite3")
        old = Database(location, migrator=Previous())
        assert await old.open()
        now, owner = ManualClock().now(), dict(portal=PORTAL, actor_key="alice", actor="alice")
        async with old.transaction() as session:
            await session.execute(
                insert(maintenance_requests).values(
                    id="a" * 32,
                    **owner,
                    family="maintenance",
                    requested_at=now,
                    payload='{"physical0022":"preserved"}',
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
                    payload='{"physical0022-parent":"preserved"}',
                    result=None,
                )
            )
            await session.execute(
                insert(maintenance_request_claims).values(
                    id="b" * 32, **owner, family="maintenance", requested_at=now, witness="d" * 64
                )
            )
            before = [
                (await session.execute(select(table))).all()
                for table in (maintenance_requests, maintenance_request_claims, alert_previews)
            ]
        await old.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert [
                (await session.execute(select(table))).all()
                for table in (maintenance_requests, maintenance_request_claims, alert_previews)
            ] == before
            assert (await session.execute(select(archive_requests))).all() == []
        async with upgraded._engine.begin() as connection:
            indexes = await connection.run_sync(
                lambda sync: inspect(sync).get_indexes("maintenance_requests")
            )
            keys = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("maintenance_request_claims")
            )
            assert any(item["name"] == "ix_maintenance_requests_owner" for item in indexes)
            assert (
                keys[0]["referred_table"] == "alert_previews" and keys[0]["options"]["ondelete"] == "CASCADE"
            )
            with pytest.raises(RuntimeError, match="maintenance request duties"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0022_maintenance_requests")
                )
            assert "archive_requests" in await connection.run_sync(
                lambda sync: inspect(sync).get_table_names()
            )
        await upgraded.close()

    asyncio.run(run())
    migration = import_module("migrations.versions.0023_archive_requests")
    monkeypatch.setattr(migration.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(migration.op, "get_bind", lambda: pytest.fail("Offline bind reached."))
    with pytest.raises(RuntimeError, match="online downgrade"):
        migration.downgrade()


def test_fresh_parallel_archive_apply_commits_one_request_claim_and_archive(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await small_history(app, client)
            ticket = await archive_preview(client, 4)
            answers = await asyncio.gather(archive_apply(client, ticket), archive_apply(client, ticket))
            assert sorted(answer.status_code for answer in answers) == [200, 409]
            async with app.state.operations.database.transaction() as session:
                for table in (archive_requests, archive_request_claims, alert_archives):
                    assert len((await session.execute(select(table))).all()) == 1

    asyncio.run(run())


@pytest.mark.parametrize("duty", ["history", "claim"])
def test_new_archive_duty_refuses_before_ddl_when_older_tables_have_no_duties(peer, duty):
    from app.storage.migrations import SchemaMigrator

    async def run():
        async with console(worker_enabled=False) as app:
            database = app.state.operations.database
            now, owner = ManualClock().now(), dict(portal=PORTAL, actor_key="alice", actor="alice")
            async with database.transaction() as session:
                # Isolated physical-duty fixtures, not accepted public archive requests.
                if duty == "history":
                    await session.execute(
                        insert(archive_requests).values(
                            id="a" * 32,
                            **owner,
                            requested_at=now,
                            payload='{"preserve-archive-history":true}',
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
                        insert(archive_request_claims).values(
                            id="b" * 32, **owner, requested_at=now, witness="d" * 64
                        )
                    )
                table = archive_requests if duty == "history" else archive_request_claims
                before = (await session.execute(select(table))).all()
                assert len(before) == 1
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="archive request duties"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0022_maintenance_requests")
                    )
                assert table.name in await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            async with database.transaction() as session:
                assert (await session.execute(select(table))).all() == before

    asyncio.run(run())
