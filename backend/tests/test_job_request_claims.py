"""Nonblocking recording cannot add a business cap or permit replay."""

import asyncio
import json
from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace

import pytest
from sqlalchemy import delete, insert, inspect, select, update

from app.alerts.errors import refused
from app.alerts.notices.job_attempt_store import JobAttemptRepository
from app.alerts.notices.job_notices import JobNoticeService
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import (
    alert_previews,
    certificate_notice_claims,
    certificate_notice_requests,
    certificate_notices,
    job_failure_notices,
    job_notice_attempts,
    job_notice_claims,
)
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, console, sign_in
from tests.test_job_notices import BASE, failed_job, notice_apply, notice_preview
from tests.test_job_notices import peer as peer


@pytest.mark.parametrize("scope", ["owner", "global"])
def test_full_original_history_does_not_block_a_new_valid_notice(peer, scope):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            count = 1250 if scope == "owner" else 12500
            fixtures = []
            for number in range(count):
                identifier = "e" + f"{number:031x}"
                owner = "alice" if scope == "owner" else f"fixture-{number // 1250}"
                fixtures.append(
                    dict(
                        id=identifier,
                        portal=PORTAL,
                        actor_key=owner,
                        actor=owner,
                        requested_at=clock.now(),
                        payload=json.dumps({**ticket, "id": identifier}),
                    )
                )
            async with app.state.operations.database.transaction() as session:
                await session.execute(insert(job_notice_attempts), fixtures)
                before = (await session.execute(select(job_notice_attempts))).all()
            response = await notice_apply(client, ticket)
            assert response.status_code == 200, response.text
            assert (await notice_apply(client, ticket)).status_code == 409
            assert (await client.get(BASE + "/attempts/" + ticket["id"])).status_code == 404
            assert (await client.get(BASE + "/records/" + ticket["id"])).json()["result"] == response.json()
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_notice_attempts))).all() == before
                assert len((await session.execute(select(job_failure_notices))).all()) == 1
                assert (await session.execute(select(job_notice_claims.c.id))).scalar_one() == ticket["id"]
            native = len(peer.calls)
            last = (await client.get(BASE + "/attempts?start=1240")).json()
            assert last["start"] == 1240 and last["next_start"] == -1
            assert len(last["records"]) == (10 if scope == "owner" else 0)
            assert len(peer.calls) == native
            for query in ("start=1250", "start=1260", "start=1241", "start=0&start=20"):
                assert (await client.get(BASE + "/attempts?" + query)).status_code == 422
            assert (await client.get(BASE + "/history?start=1100")).status_code == 422

    asyncio.run(run())


async def full_recording(self, session, actor):
    return False


def test_interrupted_unrecorded_request_remains_consumed_until_receipt_cleanup(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            calls = []

            async def interrupted(self, actor, session_ref, identifier, confirm):
                calls.append(identifier)
                raise refused()

            monkeypatch.setattr(JobAttemptRepository, "capacity", full_recording)
            monkeypatch.setattr(JobNoticeService, "_apply", interrupted)
            assert (await notice_apply(client, ticket)).status_code == 409
            assert (await notice_apply(client, ticket)).status_code == 409
            assert calls == [ticket["id"]]
            assert (await client.get(BASE + "/attempts/" + ticket["id"])).status_code == 404
            receipt = (await client.get(BASE + "/previews/" + ticket["id"])).json()
            assert receipt["state"] == "preview" and receipt["result"] is None
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_notice_claims.c.id))).scalar_one() == ticket["id"]
                assert (await session.execute(select(job_notice_attempts))).all() == []
                await session.execute(delete(alert_previews).where(alert_previews.c.id == ticket["id"]))
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_notice_claims))).all() == []
            assert (await notice_apply(client, ticket)).status_code == 404
            assert calls == [ticket["id"]]

    asyncio.run(run())


def test_legacy_original_without_claim_still_refuses_replay(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(job_notice_attempts).values(
                        id=ticket["id"],
                        portal=PORTAL,
                        actor_key="alice",
                        actor="alice",
                        requested_at=app.state.operations.alerts.clock.now(),
                        payload=json.dumps(ticket),
                    )
                )
                before = (await session.execute(select(job_notice_attempts))).all()
            assert (await notice_apply(client, ticket)).status_code == 409
            original = (await client.get(BASE + "/attempts/" + ticket["id"])).json()
            assert original["proposal"] == ticket and original["outcome"] is None
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_notice_attempts))).all() == before
                assert (await session.execute(select(job_notice_claims))).all() == []
                assert (await session.execute(select(job_failure_notices))).all() == []

    asyncio.run(run())


def test_final_registration_authority_rolls_back_claim_when_recording_is_full(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            store = app.state.auth_service._store
            identity = store.find(client.cookies.get(COOKIE))
            original = JobAttemptRepository.consume

            async def expired(self, *args):
                await original(self, *args)
                store.expire(identity.key)

            monkeypatch.setattr(JobAttemptRepository, "capacity", full_recording)
            monkeypatch.setattr(JobAttemptRepository, "consume", expired)
            assert (await notice_apply(client, ticket)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                for table in (job_notice_claims, job_notice_attempts, job_failure_notices):
                    assert (await session.execute(select(table))).all() == []

    asyncio.run(run())


@pytest.mark.parametrize("field", ["witness", "future", "before"])
def test_full_proposal_and_request_time_claim_are_checked_before_business_save(peer, monkeypatch, field):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            original = JobNoticeService._apply

            async def changed(self, actor, session_ref, identifier, confirm):
                values = (
                    {"witness": "0" * 64}
                    if field == "witness"
                    else {"requested_at": clock.now() + timedelta(seconds=1 if field == "future" else -1)}
                )
                async with self.database.transaction() as session:
                    await session.execute(
                        update(job_notice_claims).where(job_notice_claims.c.id == identifier).values(**values)
                    )
                return await original(self, actor, session_ref, identifier, confirm)

            monkeypatch.setattr(JobAttemptRepository, "capacity", full_recording)
            monkeypatch.setattr(JobNoticeService, "_apply", changed)
            assert (await notice_apply(client, ticket)).status_code == 409
            assert (await notice_apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_failure_notices))).all() == []

    asyncio.run(run())


def test_claim_alone_prevents_downgrade_before_any_ddl(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))

            async def interrupted(*args):
                raise refused()

            monkeypatch.setattr(JobAttemptRepository, "capacity", full_recording)
            monkeypatch.setattr(JobNoticeService, "_apply", interrupted)
            assert (await notice_apply(client, ticket)).status_code == 409
            database = app.state.operations.database
            async with database.transaction() as session:
                # Isolate the new claim duty from older receipt-family refusal checks.
                await session.execute(
                    update(alert_previews)
                    .where(alert_previews.c.id == ticket["id"])
                    .values(kind="evaluation")
                )
                before = (await session.execute(select(job_notice_claims))).all()
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="consumed job request claims"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0025_certificate_notices")
                    )
                assert "job_notice_claims" in await connection.run_sync(
                    lambda sync: inspect(sync).get_table_names()
                )
            async with database.transaction() as session:
                assert (await session.execute(select(job_notice_claims))).all() == before

    asyncio.run(run())


@pytest.mark.parametrize("duty", ["legacy", "certificate"])
def test_upgrade_preserves_physical0025_payloads_indexes_and_fk_before_duty_refusal(tmp_path, duty):
    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0025_certificate_notices"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "job-claims.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        tables = (
            (job_notice_attempts,)
            if duty == "legacy"
            else (certificate_notices, certificate_notice_requests, certificate_notice_claims, alert_previews)
        )
        owner = dict(portal=PORTAL, actor_key="alice", actor="alice")
        now = ManualClock().now()
        marker = '{"physical0025-preservation":true}'
        async with previous.transaction() as session:
            if duty == "legacy":
                await session.execute(
                    insert(job_notice_attempts).values(id="a" * 32, **owner, requested_at=now, payload=marker)
                )
            else:
                await session.execute(
                    insert(certificate_notices).values(
                        id="a" * 32, **owner, evaluated_at=now, payload=marker, dedupe_key="d" * 64
                    )
                )
                await session.execute(
                    insert(certificate_notice_requests).values(
                        id="b" * 32, **owner, requested_at=now, payload=marker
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
                        payload=marker,
                        result=None,
                    )
                )
                await session.execute(
                    insert(certificate_notice_claims).values(
                        id="b" * 32, **owner, requested_at=now, witness="c" * 64
                    )
                )
            before = [(await session.execute(select(table))).all() for table in tables]
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert [(await session.execute(select(table))).all() for table in tables] == before
            assert (await session.execute(select(job_notice_claims))).all() == []
        async with upgraded._engine.begin() as connection:
            index_table = "job_notice_attempts" if duty == "legacy" else "certificate_notice_requests"
            indexes = await connection.run_sync(lambda sync: inspect(sync).get_indexes(index_table))
            assert any(row["name"] == "ix_" + index_table + "_owner" for row in indexes)
            for table in ("job_notice_claims", "certificate_notice_claims"):
                keys = await connection.run_sync(
                    lambda sync, table=table: inspect(sync).get_foreign_keys(table)
                )
                assert keys[0]["referred_table"] == "alert_previews"
                assert keys[0]["options"]["ondelete"] == "CASCADE"
            message = "permanent job request duties" if duty == "legacy" else "certificate notice duties"
            with pytest.raises(RuntimeError, match=message):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0025_certificate_notices")
                )
            assert "job_notice_claims" in await connection.run_sync(
                lambda sync: inspect(sync).get_table_names()
            )
        async with upgraded.transaction() as session:
            assert [(await session.execute(select(table))).all() for table in tables] == before
        await upgraded.close()

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["concurrent", "cancel"])
def test_nonrecorded_claim_preserves_once_only_race_and_cancellation_drain(peer, monkeypatch, mode):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await notice_preview(client, await failed_job(app, client))
            monkeypatch.setattr(JobAttemptRepository, "capacity", full_recording)
            if mode == "concurrent":
                results = await asyncio.gather(notice_apply(client, ticket), notice_apply(client, ticket))
                assert sorted(row.status_code for row in results) == [200, 409]
            else:
                entered, release = asyncio.Event(), asyncio.Event()
                original = JobAttemptRepository.consume

                async def held(self, *args):
                    await original(self, *args)
                    entered.set()
                    await release.wait()

                monkeypatch.setattr(JobAttemptRepository, "consume", held)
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
                finally:
                    release.set()
                    if not pending.done():
                        await pending
            assert (await client.get(BASE + "/previews/" + ticket["id"])).json()["state"] == "applied"
            assert (await notice_apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_notice_claims.c.id))).scalar_one() == ticket["id"]
                assert len((await session.execute(select(job_failure_notices))).all()) == 1
                assert (await session.execute(select(job_notice_attempts))).all() == []

    asyncio.run(run())


def test_offline_claim_downgrade_refuses_before_bind(monkeypatch):
    module = import_module("migrations.versions.0026_job_request_claims")
    monkeypatch.setattr(module.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(module.op, "get_bind", lambda: pytest.fail("Offline downgrade reached a bind."))
    with pytest.raises(RuntimeError, match="online downgrade"):
        module.downgrade()
