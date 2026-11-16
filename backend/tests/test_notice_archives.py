"""Actual local archive/reopening over immutable saved positives and isolated SQLite."""

import asyncio
import json
from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from sqlalchemy import delete, func, insert, inspect, select, update

from app.alerts.notices.notice_archive_requests import NoticeArchiveRequests
from app.alerts.notices.notice_archive_store import NoticeArchiveRepository
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.migrations import SchemaMigrator
from app.storage.schema import (
    alert_previews,
    certificate_notice_archive_members,
    certificate_notices,
    inventory_snapshots,
    job_failure_notices,
    job_notice_archive_members,
    job_notice_attempts,
    job_notice_claims,
    jobs,
    notice_archive_claims,
    notice_archive_requests,
    notice_archives,
)
from tests import test_alert_certificates as certificate_support
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, console, post, sign_in, sign_out
from tests.test_alert_certificates import gateway, seed
from tests.test_certificate_notices import apply as cert_apply
from tests.test_certificate_notices import cancel as cert_cancel
from tests.test_certificate_notices import preview as cert_preview
from tests.test_certificate_notices import schedule as cert_schedule
from tests.test_job_notices import (
    failed_job,
    maintenance_apply,
    maintenance_preview,
    notice_apply,
    notice_preview,
)
from tests.test_job_notices import peer as peer

BASE = "/api/alerts/notice-archives/"


async def source(app, client, family, number):
    previous = app.state.operations.alerts.clock.now()
    if family == "job":
        job = await failed_job(app, client)
        app.state.operations.alerts.clock.advance(1)
        return job
    # Strictly ordered retained snapshots avoid a new same-second random ID pruning itself.
    clock = ManualClock(previous + timedelta(seconds=2))
    with patch.object(certificate_support, "ManualClock", return_value=clock):
        identifier, snapshot, _ = await seed(app, [gateway(clock.now(), target=f"edge-{number}")])
    async with app.state.operations.database.transaction() as session:
        assert (
            await session.execute(
                select(inventory_snapshots.c.id).where(inventory_snapshots.c.id == snapshot.id)
            )
        ).scalar_one() == snapshot.id
    return (identifier, f"edge-{number}")


async def saved(app, client, family, number):
    selected = await source(app, client, family, number)
    ticket = (
        await notice_preview(client, selected) if family == "job" else await cert_preview(client, *selected)
    )
    answer = await notice_apply(client, ticket) if family == "job" else await cert_apply(client, ticket)
    assert answer.status_code == 200, answer.text
    return ticket, selected


async def archive_preview(client, family, identifiers, revision=0):
    answer = await post(client, BASE + family + "/preview", dict(notice_ids=identifiers, revision=revision))
    assert answer.status_code == 201, answer.text
    return answer.json()


async def apply(client, family, ticket):
    return await post(client, BASE + family + "/apply", dict(preview_id=ticket["id"], confirm=True))


@pytest.mark.parametrize("family", ["job", "certificate"])
def test_actual100_saves_archive_latest_reopens101_without_payload_or_dedupe_loss(peer, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            source_table = job_failure_notices if family == "job" else certificate_notices
            member_table = (
                job_notice_archive_members if family == "job" else certificate_notice_archive_members
            )
            for number in range(100):
                ticket, selected = await saved(app, client, family, number)
            target = ticket["id"]
            async with app.state.operations.database.transaction() as session:
                before = (await session.execute(select(source_table))).all()
            policy_path = (
                "/api/alerts/job-notices/policies/portal_health"
                if family == "job"
                else "/api/alerts/certificate-notices/policy"
            )
            policy = (await client.get(policy_path)).json()
            assert policy["revision"] == 100 and policy["recent_notice_count"] == 100
            native = len(peer.calls)
            proposal = await archive_preview(client, family, [target])
            assert proposal["records"][0]["id"] == target and proposal["before"]["recent_count"] == 100
            answer = await apply(client, family, proposal)
            assert answer.status_code == 200, answer.text
            result = answer.json()
            assert result["after"]["notice_count"] == 100 and result["after"]["recent_count"] == 99
            assert result["after"]["archived_count"] == 1
            assert (await apply(client, family, proposal)).status_code == 409
            assert (await client.get(BASE + family + "/previews/" + proposal["id"])).json()[
                "result"
            ] == result
            assert (await client.get(BASE + family + "/records/" + proposal["id"])).json()["result"] == result
            request = (await client.get(BASE + family + "/requests/" + proposal["id"])).json()
            assert request["proposal"] == proposal and request["outcome"]["result"] == result
            assert (await client.get(BASE + family + "/candidates?view=archived")).json()["records"][0][
                "id"
            ] == target
            assert len(peer.calls) == native
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(source_table))).all() == before
                assert (await session.execute(select(member_table.c.notice_id))).scalar_one() == target
            policy = (await client.get(policy_path)).json()
            assert policy["revision"] == 100 and policy["archived_notice_count"] == 1
            _, _ = await saved(app, client, family, 101)
            policy = (await client.get(policy_path)).json()
            assert policy["revision"] == 101 and policy["recent_notice_count"] == 100
            if family == "job":
                duplicate = await post(
                    client,
                    "/api/alerts/job-notices/preview",
                    dict(job_id=selected["id"], maintenance_revision=0),
                )
            else:
                duplicate = await post(
                    client,
                    "/api/alerts/certificate-notices/preview",
                    dict(job_id=selected[0], target=selected[1], revision=101, maintenance_revision=0),
                )
            assert duplicate.status_code == 409 and duplicate.json()["code"].endswith("NOTICE_EXISTS")
            assert (await client.get(policy_path)).json()["revision"] == 101
            async with app.state.operations.database.transaction() as session:
                assert len((await session.execute(select(source_table))).all()) == 101
                await session.execute(delete(jobs))
                await session.execute(delete(inventory_snapshots))
            # Exercise the existing real receipt cleanup, not a source-only inference.
            app.state.operations.alerts.clock.advance(90000)
            now = app.state.operations.alerts.clock.now()
            cleanup = await post(
                client,
                "/api/alerts/maintenance/preview",
                dict(
                    probe="portal",
                    revision=0,
                    maintenance_revision=0,
                    action="schedule",
                    starts_at=now.isoformat(),
                    ends_at=(now + timedelta(minutes=2)).isoformat(),
                    reason="planned_work",
                ),
            )
            assert cleanup.status_code == 201, cleanup.text
            assert (await client.get(BASE + family + "/previews/" + proposal["id"])).status_code == 404
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(notice_archive_claims))).all() == []
            await sign_out(client)
            await sign_in(client)
            native = len(peer.calls)
            assert (await client.get(BASE + family + "/records/" + proposal["id"])).json()["result"] == result
            assert (await client.get(BASE + family + "/requests/" + proposal["id"])).json() == request
            assert len(peer.calls) == native

    asyncio.run(run())


@pytest.mark.parametrize("family", ["job", "certificate"])
@pytest.mark.parametrize("boundary", ["expiry", "backwards", "source"])
def test_final_archive_rollback_preserves_recorded_unknown_and_original_positive(
    peer, monkeypatch, family, boundary
):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, _ = await saved(app, client, family, 1)
            proposal = await archive_preview(client, family, [ticket["id"]])
            clock = app.state.operations.alerts.clock
            original = NoticeArchiveRepository.save
            source_table = job_failure_notices if family == "job" else certificate_notices

            async def changed(self, session, actor, preview, result):
                await original(self, session, actor, preview, result)
                if boundary == "source":
                    await session.execute(
                        update(source_table).where(source_table.c.id == ticket["id"]).values(payload="{}")
                    )
                else:
                    clock.advance(120 if boundary == "expiry" else -1)

            monkeypatch.setattr(NoticeArchiveRepository, "save", changed)
            assert (await apply(client, family, proposal)).status_code == 409
            clock.advance(2 if boundary == "backwards" else 0)
            record = (await client.get(BASE + family + "/requests/" + proposal["id"])).json()
            assert record["proposal"] == proposal and record["outcome"] is None
            assert (await apply(client, family, proposal)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(notice_archives))).all() == []
                assert (await session.execute(select(source_table.c.payload))).scalar_one() != "{}"

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["registration", "save"])
def test_real_session_expiry_rolls_back_correct_stage(peer, monkeypatch, stage):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, _ = await saved(app, client, "job", 1)
            proposal = await archive_preview(client, "job", [ticket["id"]])
            store = app.state.auth_service._store
            identity = store.find(client.cookies.get(COOKIE))
            method = "consume" if stage == "registration" else "save"
            original = getattr(NoticeArchiveRepository, method)

            async def expire(self, *args):
                await original(self, *args)
                store.expire(identity.key)

            monkeypatch.setattr(NoticeArchiveRepository, method, expire)
            assert (await apply(client, "job", proposal)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(notice_archives))).all() == []
                assert len((await session.execute(select(notice_archive_requests))).all()) == (
                    stage == "save"
                )
                assert len((await session.execute(select(notice_archive_claims))).all()) == (stage == "save")

    asyncio.run(run())


def test_selection_owner_family_csrf_time_and_revision_races_are_closed(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            await sign_in(other, "bob")
            ticket, _ = await saved(app, client, "job", 1)
            identifier = ticket["id"]
            for body in (
                dict(notice_ids=[], revision=0),
                dict(notice_ids=[identifier, identifier], revision=0),
                dict(notice_ids=[identifier], revision=True),
                dict(notice_ids=[identifier], revision=0, url="https://private.invalid"),
            ):
                assert (await post(client, BASE + "job/preview", body)).status_code == 422
            assert (
                await post(other, BASE + "job/preview", dict(notice_ids=[identifier], revision=0))
            ).status_code == 409
            proposal = await archive_preview(client, "job", [identifier])
            assert (
                await client.post(BASE + "job/apply", json=dict(preview_id=proposal["id"], confirm=True))
            ).status_code == 403
            assert (
                await post(client, BASE + "job/apply", dict(preview_id=proposal["id"], confirm=1))
            ).status_code == 422
            assert (await other.get(BASE + "job/records/" + proposal["id"])).status_code == 404
            assert (await client.get(BASE + "certificate/previews/" + proposal["id"])).status_code == 404
            # A second notice changes the full count snapshot and consumes this old request without replay.
            await saved(app, client, "job", 2)
            assert (await apply(client, "job", proposal)).status_code == 409
            assert (await client.get(BASE + "job/requests/" + proposal["id"])).json()["outcome"] is None
            fresh = await archive_preview(client, "job", [identifier])
            assert (await apply(client, "job", fresh)).status_code == 200
            assert (
                await post(client, BASE + "job/preview", dict(notice_ids=[identifier], revision=1))
            ).status_code == 409
            for query in ("start=1", "start=1000", "start=0&start=20", "view=all", "private=1"):
                assert (await client.get(BASE + "job/candidates?" + query)).status_code == 422

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["concurrent", "cancel"])
def test_once_only_race_and_cancellation_drain(peer, monkeypatch, mode):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, _ = await saved(app, client, "job", 1)
            proposal = await archive_preview(client, "job", [ticket["id"]])
            if mode == "concurrent":
                answers = await asyncio.gather(apply(client, "job", proposal), apply(client, "job", proposal))
                assert sorted(row.status_code for row in answers) == [200, 409]
            else:
                entered, release = asyncio.Event(), asyncio.Event()
                original = NoticeArchiveRepository.consume

                async def held(self, *args):
                    await original(self, *args)
                    entered.set()
                    await release.wait()

                monkeypatch.setattr(NoticeArchiveRepository, "consume", held)
                store = app.state.auth_service._store
                lease = store.lease(store.find(client.cookies.get(COOKIE)))
                pending = asyncio.create_task(
                    app.state.operations.alerts.notice_archives.apply(
                        Actor.of(PORTAL, "alice"),
                        lease.session_reference(),
                        "job",
                        proposal["id"],
                        lease.confirm,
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
            assert (await client.get(BASE + "job/requests/" + proposal["id"])).json()["outcome"][
                "state"
            ] == "applied"
            async with app.state.operations.database.transaction() as session:
                assert len((await session.execute(select(notice_archives))).all()) == 1

    asyncio.run(run())


@pytest.mark.parametrize("scope", ["owner", "global"])
def test_full_optional_request_history_does_not_block_archive_or_allow_replay(peer, scope):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            notice, _ = await saved(app, client, "job", 1)
            proposal = await archive_preview(client, "job", [notice["id"]])
            rows = []
            for number in range(2500 if scope == "owner" else 25000):
                identifier = "d" + f"{number:031x}"
                actor = "alice" if scope == "owner" else f"fixture-{number // 2500}"
                rows.append(
                    dict(
                        id=identifier,
                        portal=PORTAL,
                        actor_key=actor,
                        actor=actor,
                        family="job",
                        requested_at=app.state.operations.alerts.clock.now(),
                        payload=json.dumps({**proposal, "id": identifier}),
                    )
                )
            async with app.state.operations.database.transaction() as session:
                await session.execute(insert(notice_archive_requests), rows)
                count = (
                    await session.execute(select(func.count()).select_from(notice_archive_requests))
                ).scalar_one()
            answer = await apply(client, "job", proposal)
            assert answer.status_code == 200, answer.text
            assert (await client.get(BASE + "job/requests/" + proposal["id"])).status_code == 404
            assert (await client.get(BASE + "job/records/" + proposal["id"])).json()[
                "result"
            ] == answer.json()
            assert (await apply(client, "job", proposal)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(select(func.count()).select_from(notice_archive_requests))
                ).scalar_one() == count

    asyncio.run(run())


@pytest.mark.parametrize("family", ["job", "certificate"])
def test_full_archive_count_refuses_new_archive_without_stranding_maintenance_cancel(peer, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            original, _ = await saved(app, client, family, 1)
            latest, _ = await saved(app, client, family, 2)
            source_table = job_failure_notices if family == "job" else certificate_notices
            member_table = (
                job_notice_archive_members if family == "job" else certificate_notice_archive_members
            )
            async with app.state.operations.database.transaction() as session:
                first = (
                    await session.execute(select(source_table).where(source_table.c.id == original["id"]))
                ).one()
                marker = "f" * 32
                await session.execute(
                    insert(notice_archives).values(
                        id=marker,
                        portal=PORTAL,
                        actor_key="alice",
                        actor="alice",
                        family=family,
                        revision=1000,
                        archived_at=first.evaluated_at,
                        payload='{"count-fixture":true}',
                    )
                )
                rows, members = [], []
                for number in range(1000):
                    identifier = "0" + f"{number:031x}"
                    payload = json.loads(first.payload)
                    payload["id"] = identifier
                    payload["result"]["id"] = identifier
                    row = {**first._mapping, "id": identifier, "payload": json.dumps(payload)}
                    if family == "job":
                        payload["job"]["id"] = identifier
                        payload["result"]["job"]["id"] = identifier
                        row.update(job_id=identifier, payload=json.dumps(payload))
                    else:
                        row["dedupe_key"] = f"{number:064x}"
                    rows.append(row)
                    members.append(dict(notice_id=identifier, archive_id=marker))
                await session.execute(insert(source_table), rows)
                await session.execute(insert(member_table), members)
            state = (await client.get(BASE + family + "/state")).json()
            assert state["recent_count"] == 2 and state["archived_count"] == 1000
            refused = await post(
                client, BASE + family + "/preview", dict(notice_ids=[latest["id"]], revision=1000)
            )
            assert refused.status_code == 409
            if family == "job":
                window = await maintenance_preview(app, client, revision=1002)
                result = await maintenance_apply(client, window)
                assert result.status_code == 200, result.text
                cancel = await maintenance_preview(
                    app,
                    client,
                    revision=1002,
                    maintenance_revision=1,
                    action="cancel",
                    window_id=result.json()["window"]["id"],
                )
                assert (await maintenance_apply(client, cancel)).status_code == 200
            else:
                _, window = await cert_schedule(client, app.state.operations.alerts.clock)
                assert (await cert_cancel(client))["window"]["cancelled_at"] is not None

    asyncio.run(run())


def test_corrupt_empty_pages_and_late_private_reads_stay_unknown(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            notice, _ = await saved(app, client, "job", 1)
            proposal = await archive_preview(client, "job", [notice["id"]])
            assert (await apply(client, "job", proposal)).status_code == 200
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(notice_archives).where(notice_archives.c.id == proposal["id"]).values(payload="{}")
                )
            recorded = (await client.get(BASE + "job/requests/" + proposal["id"])).json()
            assert recorded["proposal"] == proposal and recorded["outcome"] is None and recorded["limited"]
            async with app.state.operations.database.transaction() as session:
                for number in range(21):
                    await session.execute(
                        insert(notice_archive_requests).values(
                            id="e" + f"{number:031x}",
                            portal=PORTAL,
                            actor_key="alice",
                            actor="alice",
                            family="job",
                            requested_at=app.state.operations.alerts.clock.now() + timedelta(seconds=1),
                            payload="{}",
                        )
                    )
            page = (await client.get(BASE + "job/requests")).json()
            assert page["records"] == [] and page["limited"] and page["next_start"] == 20
            async with app.state.operations.database.transaction() as session:
                # Request projection remains valid Unknown even while its positive is corrupt.
                assert (await session.execute(select(job_failure_notices.c.payload))).scalar_one()
            entered, release = asyncio.Event(), asyncio.Event()
            original = NoticeArchiveRequests.project

            async def held(self, *args):
                value = await original(self, *args)
                entered.set()
                await release.wait()
                return value

            monkeypatch.setattr(NoticeArchiveRequests, "project", held)
            pending = asyncio.create_task(client.get(BASE + "job/requests/" + proposal["id"]))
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


def test_upgrade0026_preserves_claim_and_original_index_fk_before_old_duty_refusal(tmp_path):
    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0026_job_request_claims"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "notice-archive-upgrade.sqlite3")
        old = Database(location, migrator=Previous())
        assert await old.open()
        owner = dict(portal=PORTAL, actor_key="alice", actor="alice")
        now = ManualClock().now()
        tables = (job_notice_attempts, job_notice_claims, alert_previews)
        async with old.transaction() as session:
            await session.execute(
                insert(job_notice_attempts).values(
                    id="a" * 32, **owner, requested_at=now, payload='{"physical0026-original":true}'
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
                    payload='{"physical0026-parent":true}',
                    result=None,
                )
            )
            await session.execute(
                insert(job_notice_claims).values(id="b" * 32, **owner, requested_at=now, witness="c" * 64)
            )
            before = [(await session.execute(select(table))).all() for table in tables]
        await old.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert [(await session.execute(select(table))).all() for table in tables] == before
        async with upgraded._engine.begin() as connection:
            keys = await connection.run_sync(lambda sync: inspect(sync).get_foreign_keys("job_notice_claims"))
            assert keys[0]["options"]["ondelete"] == "CASCADE"
            indexes = await connection.run_sync(lambda sync: inspect(sync).get_indexes("job_notice_attempts"))
            assert any(row["name"] == "ix_job_notice_attempts_owner" for row in indexes)
            with pytest.raises(RuntimeError, match="permanent job request duties"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0026_job_request_claims")
                )
            assert "notice_archives" in await connection.run_sync(
                lambda sync: inspect(sync).get_table_names()
            )
        async with upgraded.transaction() as session:
            assert [(await session.execute(select(table))).all() for table in tables] == before
        await upgraded.close()

    asyncio.run(run())


def test_new_duty_and_offline_downgrade_precede_any_ddl(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            notice, _ = await saved(app, client, "job", 1)
            proposal = await archive_preview(client, "job", [notice["id"]])
            database = app.state.operations.database
            async with database.transaction() as session:
                # Isolate the new pending receipt from older job notice/original duties.
                await session.execute(delete(alert_previews).where(alert_previews.c.kind == "job_notice"))
                await session.execute(delete(job_notice_attempts))
                await session.execute(delete(job_failure_notices))
            async with database._engine.begin() as connection:
                module = import_module("migrations.versions.0027_notice_archives")

                class Bound:
                    @staticmethod
                    def get_context():
                        return SimpleNamespace(as_sql=False)

                    @staticmethod
                    def get_bind():
                        return connection.sync_connection

                    @staticmethod
                    def drop_table(*args, **kwargs):
                        pytest.fail("DDL before notice archive duty refusal.")

                    drop_index = drop_table

                monkeypatch.setattr(module, "op", Bound)
                with pytest.raises(RuntimeError, match="notice archive receipts"):
                    await connection.run_sync(lambda sync: module.downgrade())
            assert proposal["state"] == "preview"

    asyncio.run(run())
    module = import_module("migrations.versions.0027_notice_archives")

    class Offline:
        @staticmethod
        def get_context():
            return SimpleNamespace(as_sql=True)

        @staticmethod
        def get_bind():
            pytest.fail("Offline downgrade reached a bind.")

    monkeypatch.setattr(module, "op", Offline)
    with pytest.raises(RuntimeError, match="online downgrade"):
        module.downgrade()


@pytest.mark.parametrize("family", ["job", "certificate"])
def test_owner_archive_never_reopens_exhausted_global_physical_storage(peer, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            first, _ = await saved(app, client, family, 1)
            table = job_failure_notices if family == "job" else certificate_notices
            async with app.state.operations.database.transaction() as session:
                template = dict((await session.execute(select(table))).one()._mapping)
                rows = []
                for number in range(9999):
                    identifier = "e" + f"{number:031x}"
                    owner = f"fixture-{number // 100}"
                    row = {**template, "id": identifier, "actor_key": owner, "actor": owner, "payload": "{}"}
                    if family == "job":
                        row["job_id"] = identifier
                    else:
                        row["dedupe_key"] = f"{number:064x}"
                    rows.append(row)
                await session.execute(insert(table), rows)
            proposal = await archive_preview(client, family, [first["id"]])
            assert (await apply(client, family, proposal)).status_code == 200
            current = await source(app, client, family, 2)
            if family == "job":
                reply = await post(
                    client,
                    "/api/alerts/job-notices/preview",
                    dict(job_id=current["id"], maintenance_revision=0),
                )
            else:
                reply = await post(
                    client,
                    "/api/alerts/certificate-notices/preview",
                    dict(job_id=current[0], target=current[1], revision=1, maintenance_revision=0),
                )
            assert reply.status_code == 409 and reply.json()["code"].endswith("NOTICE_CAPACITY")
            assert "fixture-" not in reply.text
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(func.count()).select_from(table))).scalar_one() == 10000

    asyncio.run(run())


@pytest.mark.parametrize("duty", ["audit", "requests", "claims"])
def test_new_archive_duties_alone_refuse_before_ddl(peer, monkeypatch, duty):
    async def run():
        async with console(worker_enabled=False) as app:
            database = app.state.operations.database
            owner = dict(portal=PORTAL, actor_key="alice", actor="alice")
            now = ManualClock().now()
            async with database.transaction() as session:
                if duty == "audit":
                    table = notice_archives
                    await session.execute(
                        insert(table).values(
                            id="a" * 32,
                            **owner,
                            family="job",
                            revision=1,
                            archived_at=now,
                            payload='{"duty-fixture":true}',
                        )
                    )
                elif duty == "requests":
                    table = notice_archive_requests
                    await session.execute(
                        insert(table).values(
                            id="a" * 32,
                            **owner,
                            family="job",
                            requested_at=now,
                            payload='{"duty-fixture":true}',
                        )
                    )
                else:
                    table = notice_archive_claims
                    await session.execute(
                        insert(alert_previews).values(
                            id="a" * 32,
                            **owner,
                            kind="evaluation",
                            session_ref="synthetic-session-digest",
                            created_at=now,
                            expires_at=now + timedelta(minutes=2),
                            witness="b" * 64,
                            payload='{"parent-fixture":true}',
                            result=None,
                        )
                    )
                    await session.execute(
                        insert(table).values(id="a" * 32, **owner, requested_at=now, witness="b" * 64)
                    )
                before = (await session.execute(select(table))).all()
            async with database._engine.begin() as connection:
                module = import_module("migrations.versions.0027_notice_archives")

                class Bound:
                    @staticmethod
                    def get_context():
                        return SimpleNamespace(as_sql=False)

                    @staticmethod
                    def get_bind():
                        return connection.sync_connection

                    @staticmethod
                    def drop_table(*args, **kwargs):
                        pytest.fail("DDL before owned duty refusal.")

                    drop_index = drop_table

                monkeypatch.setattr(module, "op", Bound)
                with pytest.raises(RuntimeError, match="notice archive duties"):
                    await connection.run_sync(lambda sync: module.downgrade())
            async with database.transaction() as session:
                assert (await session.execute(select(table))).all() == before

    asyncio.run(run())


def test_unknown_archive_without_permanent_record_at_capacity_is_still_consumed_once(peer, monkeypatch):
    from app.alerts.notices.notice_archive_source import changed
    from app.alerts.notices.notice_archives import NoticeArchiveService

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            notice, _ = await saved(app, client, "job", 1)
            proposal = await archive_preview(client, "job", [notice["id"]])
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(notice_archive_requests),
                    [
                        dict(
                            id="d" + f"{number:031x}",
                            portal=PORTAL,
                            actor_key="alice",
                            actor="alice",
                            family="job",
                            requested_at=app.state.operations.alerts.clock.now(),
                            payload=json.dumps({**proposal, "id": "d" + f"{number:031x}"}),
                        )
                        for number in range(2500)
                    ],
                )
            dispatches = []

            async def interrupted(self, actor, session_ref, family, identifier, confirm):
                dispatches.append(identifier)
                raise changed()

            monkeypatch.setattr(NoticeArchiveService, "_apply", interrupted)
            assert (await apply(client, "job", proposal)).status_code == 409
            assert (await apply(client, "job", proposal)).status_code == 409
            assert dispatches == [proposal["id"]]
            assert (await client.get(BASE + "job/requests/" + proposal["id"])).status_code == 404
            assert (await client.get(BASE + "job/previews/" + proposal["id"])).json()["state"] == "preview"
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(notice_archive_claims.c.id))).scalar_one() == proposal[
                    "id"
                ]
                assert (await session.execute(select(notice_archives))).all() == []
                assert (await session.execute(select(job_notice_archive_members))).all() == []

    asyncio.run(run())
