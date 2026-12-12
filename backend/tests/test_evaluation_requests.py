"""Bounded tracking must never add a journal-capacity gate to settlement or archive."""

import asyncio
import json
from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, func, insert, inspect, select, update

from app.alerts.errors import refused
from app.alerts.notices.evaluation_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.alerts.notices.evaluation_request_store import EvaluationRequestRepository
from app.alerts.notices.evaluation_requests import EvaluationRequestService
from app.alerts.rules.store import AlertRepository
from app.alerts.service import AlertService
from app.storage.schema import (
    alert_events,
    alert_previews,
    evaluation_request_claims,
    evaluation_requests,
    job_notice_attempts,
    jobs,
)
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, console, post, sign_in, sign_out
from tests.test_saved_health_alerts import apply, fill_policy, opened, preview, seed
from tests.test_saved_health_alerts import peer as peer

BASE = "/api/alerts"


def test_recorded_request_is_exact_owned_and_survives_cleanup_and_new_signin(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, event = await opened(app, client)
            record = (await client.get(BASE + "/requests/" + ticket["id"])).json()
            assert record["proposal"] == ticket and record["outcome"] == {
                **ticket,
                "state": "applied",
                "result": event,
            }
            assert (await client.get(BASE + "/requests")).json()["records"] == [record]
            async with app.state.operations.database.transaction() as session:
                payload = (await session.execute(select(evaluation_requests.c.payload))).scalar_one()
            async with app.state.operations.database.transaction() as session:
                await session.execute(delete(jobs))
            assert (await client.get(BASE + "/requests/" + ticket["id"])).json() == record
            clock.advance(90_000)
            anchor = (await seed(app, ["healthy"] * 3))[-1]
            await preview(client, anchor, 1)
            assert (await client.get(BASE + "/previews/" + ticket["id"])).status_code == 404
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(evaluation_request_claims))).all() == []
                assert (await session.execute(select(evaluation_requests.c.payload))).scalar_one() == payload
            await sign_in(other, "bob")
            assert (await other.get(BASE + "/requests/" + ticket["id"])).status_code == 404
            assert (await other.get(BASE + "/requests")).json()["records"] == []
            await sign_out(client)
            await sign_in(client)
            native = len(peer.calls)
            assert (await client.get(BASE + "/requests/" + ticket["id"])).json() == record
            assert len(peer.calls) == native
            assert (await apply(client, ticket)).status_code == 404
            assert (await client.get(BASE + "/requests?start=1")).status_code == 422
            assert (await client.get(BASE + "/requests?start=0&start=20")).status_code == 422

    asyncio.run(run())


@pytest.mark.parametrize("boundary", ["expiry", "maintenance_start"])
def test_final_evaluation_time_rollback_retains_unknown_request_but_cannot_replay(
    peer, monkeypatch, boundary
):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            anchor = (await seed(app, ["down"] * 3))[-1]
            if boundary == "maintenance_start":
                starts = (clock.now() + timedelta(seconds=60)).isoformat()
                ends = (clock.now() + timedelta(seconds=180)).isoformat()
                window = await post(
                    client,
                    BASE + "/maintenance/preview",
                    {
                        "probe": "portal",
                        "revision": 0,
                        "maintenance_revision": 0,
                        "action": "schedule",
                        "starts_at": starts,
                        "ends_at": ends,
                        "reason": "planned_work",
                    },
                )
                assert window.status_code == 201
                saved = await post(
                    client, BASE + "/maintenance/apply", {"preview_id": window.json()["id"], "confirm": True}
                )
                assert saved.status_code == 200
            ticket = await preview(client, anchor)
            original = AlertRepository.save

            async def expiry(self, *args):
                await original(self, *args)
                clock.advance(120 if boundary == "expiry" else 60)

            monkeypatch.setattr(AlertRepository, "save", expiry)
            assert (await apply(client, ticket)).status_code == 409
            record = (await client.get(BASE + "/requests/" + ticket["id"])).json()
            assert record["proposal"] == ticket and record["outcome"] is None
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(alert_events))).all() == []
                assert (await session.execute(select(evaluation_request_claims))).one()
                assert (
                    await session.execute(
                        select(alert_previews.c.result).where(alert_previews.c.id == ticket["id"])
                    )
                ).scalar_one() is None
            assert (await apply(client, ticket)).status_code == 409
            clock.advance(90_000)
            await preview(client, (await seed(app, ["healthy"] * 3))[-1])
            await sign_out(client)
            await sign_in(client)
            assert (await client.get(BASE + "/requests/" + ticket["id"])).json() == record

    asyncio.run(run())


@pytest.mark.parametrize("scope", ["owner", "global"])
def test_full_journal_never_strands_actual100_policy_settlement_or_archive_reopening(peer, scope):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            opening = await fill_policy(app, client, "down")
            async with app.state.operations.database.transaction() as session:
                before = (await session.execute(select(alert_events))).all()
                count = (
                    await session.execute(select(func.count()).select_from(evaluation_requests))
                ).scalar_one()
                sample = dict((await session.execute(select(evaluation_requests).limit(1))).one()._mapping)
                fixtures = []
                for index in range(
                    (REQUEST_OWNER_LIMIT if scope == "owner" else REQUEST_GLOBAL_LIMIT) - count
                ):
                    owner = "alice" if scope == "owner" else f"fixture-{index // REQUEST_OWNER_LIMIT}"
                    fixtures.append(
                        {
                            **sample,
                            "id": "e" + f"{index:031x}",
                            "actor": owner,
                            "actor_key": owner,
                            "payload": "{}",
                        }
                    )
                await session.execute(insert(evaluation_requests), fixtures)
                full_count = (
                    await session.execute(select(func.count()).select_from(evaluation_requests))
                ).scalar_one()
            clock.advance(120)
            anchor = (await seed(app, ["healthy"] * 3, start=90))[-1]
            ticket = await preview(client, anchor, 100)
            answer = await apply(client, ticket)
            assert answer.status_code == 200, answer.text
            event = answer.json()
            assert event["revision"] == 101 and event["outcome"] == "recovered"
            assert event["alert_id"] == opening["id"] and event["active_alert"] is None
            assert (await client.get(BASE + "/requests/" + ticket["id"])).status_code == 404
            assert (await client.get(BASE + "/records/" + ticket["id"])).json()["preview"]["result"] == event
            assert (await apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                after = (await session.execute(select(alert_events))).all()
                assert {row.id: row for row in after if row.id != event["id"]} == {
                    row.id: row for row in before
                }
                assert (
                    await session.execute(select(func.count()).select_from(evaluation_requests))
                ).scalar_one() == full_count
            archive = await post(client, BASE + "/archive/preview", {"probe": "portal", "revision": 101})
            assert archive.status_code == 201, archive.text
            archived = await post(
                client, BASE + "/archive/apply", {"preview_id": archive.json()["id"], "confirm": True}
            )
            assert archived.status_code == 200, archived.text
            archived_request = await client.get(BASE + "/requests/" + sample["id"])
            assert (
                archived_request.status_code == 200
                and archived_request.json()["outcome"]["state"] == "applied"
            )
            clock.advance(120)
            anchor = (await seed(app, ["down"] * 3, start=90))[-1]
            later = await apply(client, await preview(client, anchor, 102))
            assert later.status_code == 200 and later.json()["outcome"] == "opened"

    asyncio.run(run())


@pytest.mark.parametrize("loss", ["lease", "expiry"])
def test_final_registration_loss_rolls_back_claim_and_request_before_evaluation(peer, monkeypatch, loss):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, ["down"] * 3))[-1])
            store = app.state.auth_service._store
            identity = store.find(client.cookies.get(COOKIE))
            original = EvaluationRequestRepository.consume

            async def lose(self, *args):
                await original(self, *args)
                if loss == "lease":
                    store.expire(identity.key)
                else:
                    clock.advance(120)

            monkeypatch.setattr(EvaluationRequestRepository, "consume", lose)
            assert (await apply(client, ticket)).status_code == (401 if loss == "lease" else 409)
            async with app.state.operations.database.transaction() as session:
                for table in (evaluation_requests, evaluation_request_claims, alert_events):
                    assert (await session.execute(select(table))).all() == []

    asyncio.run(run())


def test_same_id_concurrency_and_registration_cancellation_have_one_consumed_request(peer, monkeypatch):
    from app.operations.records import Actor

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, ["down"] * 3))[-1])
            entered, release = asyncio.Event(), asyncio.Event()
            original = EvaluationRequestRepository.consume

            async def held(self, *args):
                await original(self, *args)
                entered.set()
                await release.wait()

            monkeypatch.setattr(EvaluationRequestRepository, "consume", held)
            store = app.state.auth_service._store
            lease = store.lease(store.find(client.cookies.get(COOKIE)))
            pending = asyncio.create_task(
                app.state.operations.alerts.apply(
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
                assert record["outcome"]["state"] == "applied"
                responses = await asyncio.gather(apply(client, ticket), apply(client, ticket))
                assert all(response.status_code == 409 for response in responses)
                async with app.state.operations.database.transaction() as session:
                    for table in (evaluation_requests, evaluation_request_claims, alert_events):
                        assert len((await session.execute(select(table))).all()) == 1
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_corrupt_link_is_unknown_and_request_read_is_revoked_before_final_response(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, event = await opened(app, client)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_events)
                    .where(alert_events.c.id == event["id"])
                    .values(payload='{"private-corruption-marker":true}')
                )
            response = await client.get(BASE + "/requests/" + ticket["id"])
            assert response.json()["outcome"] is None and response.json()["limited"] is True
            assert "private-corruption-marker" not in response.text
            entered, release = asyncio.Event(), asyncio.Event()
            original = EvaluationRequestService.project

            async def held(self, *args):
                result = await original(self, *args)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(EvaluationRequestService, "project", held)
            pending = asyncio.create_task(client.get(BASE + "/requests/" + ticket["id"]))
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


def test_empty_limited_request_page_has_continuation_without_source_read(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, ["down"] * 3))[-1])
            async with app.state.operations.database.transaction() as session:
                for index in range(1, 22):
                    identifier = f"{index:032x}"
                    await session.execute(
                        insert(evaluation_requests).values(
                            id=identifier,
                            portal=PORTAL,
                            actor_key="alice",
                            actor="alice",
                            requested_at=clock.now(),
                            payload=json.dumps({**ticket, "id": identifier}) if index == 1 else "{}",
                        )
                    )
            native = len(peer.calls)
            first = (await client.get(BASE + "/requests")).json()
            assert first["records"] == [] and first["limited"] and first["next_start"] == 20
            last = (await client.get(BASE + "/requests?start=20")).json()
            assert len(last["records"]) == 1 and last["records"][0]["outcome"] is None
            assert len(peer.calls) == native

    asyncio.run(run())


def test_upgrade0020_preserves_permanent_job_request_payload_index_before_first_ddl(tmp_path):
    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0020_job_notice_attempts"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "previous-evaluation-requests.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        async with previous.transaction() as session:
            await session.execute(
                insert(job_notice_attempts).values(
                    id="a" * 32,
                    portal=PORTAL,
                    actor_key="alice",
                    actor="alice",
                    requested_at=ManualClock().now(),
                    payload='{"synthetic":"physical0020-preservation"}',
                )
            )
            before = (await session.execute(select(job_notice_attempts))).all()
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert (await session.execute(select(job_notice_attempts))).all() == before
            assert (await session.execute(select(evaluation_requests))).all() == []
        async with upgraded._engine.begin() as connection:
            indexes = await connection.run_sync(lambda sync: inspect(sync).get_indexes("job_notice_attempts"))
            assert any(item["name"] == "ix_job_notice_attempts_owner" for item in indexes)
            with pytest.raises(RuntimeError, match="permanent job request duties"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0019_job_failure_notices")
                )
            assert "evaluation_requests" in await connection.run_sync(
                lambda sync: inspect(sync).get_table_names()
            )
        async with upgraded.transaction() as session:
            assert (await session.execute(select(job_notice_attempts))).all() == before
        await upgraded.close()

    asyncio.run(run())


def test_parallel_first_use_has_one_claim_and_one_committed_evaluation(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, ["down"] * 3))[-1])
            answers = await asyncio.gather(apply(client, ticket), apply(client, ticket))
            assert sorted(answer.status_code for answer in answers) == [200, 409]
            async with app.state.operations.database.transaction() as session:
                for table in (evaluation_request_claims, evaluation_requests, alert_events):
                    assert len((await session.execute(select(table))).all()) == 1

    asyncio.run(run())


def test_claim_alone_refuses_downgrade_and_offline_guard_precedes_bind(peer, monkeypatch):
    from app.storage.migrations import SchemaMigrator

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(client, (await seed(app, ["down"] * 3))[-1])

            async def interrupted(*args):
                raise refused()

            monkeypatch.setattr(AlertService, "_apply", interrupted)
            assert (await apply(client, ticket)).status_code == 409
            database = app.state.operations.database
            async with database.transaction() as session:
                await session.execute(delete(evaluation_requests))
                before = (await session.execute(select(evaluation_request_claims))).all()
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="evaluation request duties"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0020_job_notice_attempts")
                    )
                assert "evaluation_request_claims" in await connection.run_sync(
                    lambda sync: inspect(sync).get_table_names()
                )
            async with database.transaction() as session:
                assert (await session.execute(select(evaluation_request_claims))).all() == before

    asyncio.run(run())
    migration = import_module("migrations.versions.0021_evaluation_requests")
    monkeypatch.setattr(migration.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(migration.op, "get_bind", lambda: pytest.fail("Offline downgrade reached a bind."))
    with pytest.raises(RuntimeError, match="online downgrade"):
        migration.downgrade()
