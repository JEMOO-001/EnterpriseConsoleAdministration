"""Permanent request evidence through actual synthetic ASGI and migrated SQLite."""

import asyncio
import json
from importlib import import_module
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, insert, inspect, select

from app.alerts.errors import refused
from app.alerts.notices.job_attempt_store import JobAttemptRepository
from app.alerts.notices.job_attempts import JobAttemptService
from app.alerts.notices.job_notice_store import JobNoticeRepository
from app.alerts.notices.job_notices import JobNoticeService
from app.storage.schema import alert_previews, job_failure_notices, job_notice_attempts
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, console, sign_in, sign_out
from tests.test_job_notices import BASE, failed_job, notice_apply, notice_preview
from tests.test_job_notices import peer as peer


def test_request_is_durable_owned_and_exactly_linked_only_to_matching_committed_notice(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            ticket = await notice_preview(client, job)
            assert (await notice_apply(client, ticket)).status_code == 200
            native = len(peer.calls)
            request = (await client.get(BASE + "/attempts/" + ticket["id"])).json()
            assert request["proposal"] == ticket and request["outcome"]["state"] == "applied"
            assert request["outcome"]["result"]["job"]["id"] == job["id"] and not request["limited"]
            assert (await client.get(BASE + "/attempts")).json()["records"] == [request]
            assert (await notice_apply(client, ticket)).status_code == 409
            await sign_in(other, "bob")
            assert (await other.get(BASE + "/attempts/" + ticket["id"])).status_code == 404
            assert (await other.get(BASE + "/attempts")).json()["records"] == []
            await sign_out(client)
            await sign_in(client)
            after_signin = len(peer.calls)
            assert (await client.get(BASE + "/attempts/" + ticket["id"])).json() == request
            assert len(peer.calls) == after_signin and after_signin > native
            assert (await client.get(BASE + "/attempts?start=1")).status_code == 422
            assert (await client.get(BASE + "/attempts?start=0&start=20")).status_code == 422

    asyncio.run(run())


def test_final_notice_rollback_keeps_request_unknown_after_cleanup_and_new_signin(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            ticket = await notice_preview(client, job)
            original = JobNoticeRepository.save

            async def expiry(self, *args):
                await original(self, *args)
                clock.advance(120)

            monkeypatch.setattr(JobNoticeRepository, "save", expiry)
            assert (await notice_apply(client, ticket)).status_code == 409
            request = (await client.get(BASE + "/attempts/" + ticket["id"])).json()
            assert request["proposal"] == ticket and request["outcome"] is None
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_failure_notices))).all() == []
                assert (await session.execute(select(job_notice_attempts))).one().payload
            monkeypatch.setattr(JobNoticeRepository, "save", original)
            clock.advance(90_000)
            await notice_preview(client, await failed_job(app, client))
            assert (await client.get(BASE + "/previews/" + ticket["id"])).status_code == 404
            await sign_out(client)
            await sign_in(client)
            native = len(peer.calls)
            assert (await client.get(BASE + "/attempts/" + ticket["id"])).json() == request
            assert len(peer.calls) == native
            assert (await notice_apply(client, ticket)).status_code == 404

    asyncio.run(run())


def test_existing_request_is_never_used_to_replay_an_interrupted_apply(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            saves = []

            async def interrupted(self, actor, session_ref, identifier, confirm):
                saves.append(identifier)
                raise refused()

            monkeypatch.setattr(JobNoticeService, "_apply", interrupted)
            assert (await notice_apply(client, ticket)).status_code == 409
            assert (await notice_apply(client, ticket)).status_code == 409
            assert saves == [ticket["id"]]
            assert (await client.get(BASE + "/attempts/" + ticket["id"])).json()["outcome"] is None

    asyncio.run(run())


def test_final_request_lease_loss_rolls_back_registration_without_starting_notice(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            store = app.state.auth_service._store
            identity = store.find(client.cookies.get(COOKIE))
            original = JobAttemptRepository.save

            async def expire(self, *args):
                await original(self, *args)
                store.expire(identity.key)

            monkeypatch.setattr(JobAttemptRepository, "save", expire)
            assert (await notice_apply(client, ticket)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_notice_attempts))).all() == []
                assert (await session.execute(select(job_failure_notices))).all() == []

    asyncio.run(run())


@pytest.mark.parametrize("scope", ["owner", "global"])
def test_request_capacity_preserves_unknown_recovery_without_blocking_notice(peer, monkeypatch, scope):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            first = await notice_preview(client, await failed_job(app, client))

            async def interrupted(*args):
                raise refused()

            original_apply = JobNoticeService._apply
            monkeypatch.setattr(JobNoticeService, "_apply", interrupted)
            assert (await notice_apply(client, first)).status_code == 409
            saved = (await client.get(BASE + "/attempts/" + first["id"])).json()
            async with app.state.operations.database.transaction() as session:
                row = dict((await session.execute(select(job_notice_attempts))).one()._mapping)
                fixtures = []
                for index in range(1249 if scope == "owner" else 12499):
                    identifier = "e" + f"{index:031x}"
                    payload = {**first, "id": identifier}
                    owner = "alice" if scope == "owner" else f"fixture-{index // 100}"
                    fixtures.append(
                        {
                            **row,
                            "id": identifier,
                            "actor": owner,
                            "actor_key": owner,
                            "payload": json.dumps(payload),
                        }
                    )
                await session.execute(insert(job_notice_attempts), fixtures)
            monkeypatch.setattr(JobNoticeService, "_apply", original_apply)
            second = await notice_preview(client, await failed_job(app, client))
            response = await notice_apply(client, second)
            assert response.status_code == 200
            assert (await client.get(BASE + "/attempts/" + second["id"])).status_code == 404
            assert (await notice_apply(client, second)).status_code == 409
            assert (await client.get(BASE + "/attempts/" + first["id"])).json() == saved
            async with app.state.operations.database.transaction() as session:
                assert len((await session.execute(select(job_failure_notices))).all()) == 1

    asyncio.run(run())


def test_unverifiable_page_can_be_empty_with_next_and_exact_corrupt_request_stays_unknown(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            async with app.state.operations.database.transaction() as session:
                for index in range(1, 22):
                    identifier = f"{index:032x}"
                    await session.execute(
                        insert(job_notice_attempts).values(
                            id=identifier,
                            portal=PORTAL,
                            actor_key="alice",
                            actor="alice",
                            requested_at=clock.now(),
                            payload=json.dumps({**ticket, "id": identifier}) if index == 1 else "{}",
                        )
                    )
            first = (await client.get(BASE + "/attempts")).json()
            assert first["records"] == [] and first["limited"] and first["next_start"] == 20
            last = (await client.get(BASE + "/attempts?start=20")).json()
            assert len(last["records"]) == 1 and last["records"][0]["outcome"] is None
            assert (await client.get(BASE + "/attempts/" + f"{2:032x}")).status_code == 409
            assert (await client.get(BASE + "/attempts/" + "f" * 32)).status_code == 404

    asyncio.run(run())


def test_request_read_is_revoked_by_real_signout_before_final_response(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            assert (await notice_apply(client, ticket)).status_code == 200
            entered, release = asyncio.Event(), asyncio.Event()
            original = JobAttemptService.project

            async def held(self, *args):
                value = await original(self, *args)
                entered.set()
                await release.wait()
                return value

            monkeypatch.setattr(JobAttemptService, "project", held)
            request = asyncio.create_task(client.get(BASE + "/attempts/" + ticket["id"]))
            try:
                await asyncio.wait_for(entered.wait(), 2)
                await sign_out(client)
                release.set()
                assert (await request).status_code == 401
            finally:
                release.set()
                if not request.done():
                    await request

    asyncio.run(run())


def test_upgrade0019_preserves_notice_payload_and_unique_index_before_duty_refusal(tmp_path):
    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0019_job_failure_notices"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "request-upgrade.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        async with previous.transaction() as session:
            await session.execute(
                insert(job_failure_notices).values(
                    id="a" * 32,
                    portal=PORTAL,
                    actor_key="alice",
                    actor="alice",
                    job_id="b" * 32,
                    kind="portal_health",
                    evaluated_at=ManualClock().now(),
                    payload='{"synthetic":"physical0019-preservation"}',
                )
            )
            before = (await session.execute(select(job_failure_notices))).all()
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert (await session.execute(select(job_failure_notices))).all() == before
            assert (await session.execute(select(job_notice_attempts))).all() == []
        async with upgraded._engine.begin() as connection:
            constraints = await connection.run_sync(
                lambda sync: inspect(sync).get_unique_constraints("job_failure_notices")
            )
            assert any(item["column_names"] == ["portal", "actor_key", "job_id"] for item in constraints)
            with pytest.raises(RuntimeError, match="job notice duties"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0018_alert_outcome_recovery")
                )
            assert "job_notice_attempts" in await connection.run_sync(
                lambda sync: inspect(sync).get_table_names()
            )
        async with upgraded.transaction() as session:
            assert (await session.execute(select(job_failure_notices))).all() == before
        await upgraded.close()

    asyncio.run(run())


def test_journal_alone_prevents_downgrade_before_first_ddl(peer, monkeypatch):
    from app.storage.migrations import SchemaMigrator

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))

            async def interrupted(*args):
                raise refused()

            monkeypatch.setattr(JobNoticeService, "_apply", interrupted)
            assert (await notice_apply(client, ticket)).status_code == 409
            database = app.state.operations.database
            async with database.transaction() as session:
                await session.execute(delete(alert_previews))
                before = (await session.execute(select(job_notice_attempts))).all()
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="permanent job request duties"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0019_job_failure_notices")
                    )
                assert "job_notice_attempts" in await connection.run_sync(
                    lambda sync: inspect(sync).get_table_names()
                )
            async with database.transaction() as session:
                assert (await session.execute(select(job_notice_attempts))).all() == before

    asyncio.run(run())


def test_job_request_offline_downgrade_refuses_before_bind(monkeypatch):
    migration = import_module("migrations.versions.0020_job_notice_attempts")
    monkeypatch.setattr(migration.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(migration.op, "get_bind", lambda: pytest.fail("Offline downgrade reached a bind."))
    with pytest.raises(RuntimeError, match="online downgrade"):
        migration.downgrade()


def test_same_request_concurrent_apply_has_one_registration_and_one_notice(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            results = await asyncio.gather(notice_apply(client, ticket), notice_apply(client, ticket))
            assert sorted(result.status_code for result in results) == [200, 409]
            async with app.state.operations.database.transaction() as session:
                assert len((await session.execute(select(job_notice_attempts))).all()) == 1
                assert len((await session.execute(select(job_failure_notices))).all()) == 1

    asyncio.run(run())


def test_cancellation_during_registration_drains_both_stages_without_replay(peer, monkeypatch):
    from app.operations.records import Actor

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            entered, release = asyncio.Event(), asyncio.Event()
            original = JobAttemptRepository.save

            async def held(self, *args):
                await original(self, *args)
                entered.set()
                await release.wait()

            monkeypatch.setattr(JobAttemptRepository, "save", held)
            store = app.state.auth_service._store
            lease = store.lease(store.find(client.cookies.get(COOKIE)))
            pending = asyncio.create_task(
                app.state.operations.alerts.notices.apply(
                    Actor.of(PORTAL, "alice"), lease.session_reference(), ticket["id"], lease.confirm
                )
            )
            try:
                await asyncio.wait_for(entered.wait(), 2)
                pending.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                request = (await client.get(BASE + "/attempts/" + ticket["id"])).json()
                assert request["outcome"]["state"] == "applied"
                assert (await notice_apply(client, ticket)).status_code == 409
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_corrupt_positive_correlation_keeps_original_request_known_but_commit_unverified(peer):
    from sqlalchemy import update

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            assert (await notice_apply(client, ticket)).status_code == 200
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(job_failure_notices)
                    .where(job_failure_notices.c.id == ticket["id"])
                    .values(payload='{"private-corruption-marker":true}')
                )
            response = await client.get(BASE + "/attempts/" + ticket["id"])
            record = response.json()
            assert response.status_code == 200 and record["proposal"] == ticket
            assert record["outcome"] is None and record["limited"] is True
            assert "private-corruption-marker" not in response.text
            assert (await client.get(BASE + "/attempts")).json()["limited"] is True
            assert (await notice_apply(client, ticket)).status_code == 409

    asyncio.run(run())
