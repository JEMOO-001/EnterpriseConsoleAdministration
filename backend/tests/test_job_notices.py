"""Job notices through real synthetic collectors, ASGI and migrated isolated SQLite."""

import asyncio
import json
from datetime import timedelta

import pytest
from sqlalchemy import delete, select, update

from app.alerts.notices.job_notice_store import JobNoticeRepository
from app.storage.schema import (
    alert_events,
    alert_maintenance_events,
    alert_previews,
    job_failure_notices,
    jobs,
)
from tests.operations_support import (
    FakePortal,
    ManualClock,
    browser,
    console,
    mutation,
    post,
    route_outbound,
    sign_in,
    sign_out,
)
from tests.test_alert_job_failures import failed_job

BASE = "/api/alerts/job-notices"


@pytest.fixture
def peer(monkeypatch):
    from app.health.collector import HealthCollector
    from tests.operations_support import ok

    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    monkeypatch.setattr(HealthCollector, "BACKOFF_SECONDS", 0.001)
    peer.overrides["sharing/rest/info"] = lambda request: ok({"error": {"code": 403}})
    return peer


async def notice_preview(client, job, maintenance_revision=0):
    answer = await post(
        client,
        BASE + "/preview",
        {
            "job_id": job["id"],
            "maintenance_revision": maintenance_revision,
        },
    )
    assert answer.status_code == 201, answer.text
    return answer.json()


async def notice_apply(client, preview):
    return await post(client, BASE + "/apply", {"preview_id": preview["id"], "confirm": True})


async def maintenance_preview(
    app, client, revision=0, maintenance_revision=0, *, action="schedule", window_id=None
):
    clock = app.state.operations.alerts.clock
    body = dict(
        probe="job_health", revision=revision, maintenance_revision=maintenance_revision, action=action
    )
    if action == "schedule":
        body.update(
            starts_at=(clock.now() + timedelta(seconds=60)).isoformat(),
            ends_at=(clock.now() + timedelta(seconds=120)).isoformat(),
            reason="planned_work",
        )
    else:
        body["window_id"] = window_id
    answer = await post(client, BASE + "/maintenance/preview", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


async def maintenance_apply(client, preview):
    return await post(client, BASE + "/maintenance/apply", {"preview_id": preview["id"], "confirm": True})


def test_owned_notice_is_atomic_deduplicated_and_recovers_after_source_receipt_cleanup_new_signin(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            native = len(peer.calls)
            policy = (await client.get(BASE + "/policies/portal_health")).json()
            assert policy["probe"] == "job_health" and policy["revision"] == policy["notice_count"] == 0
            first, second = await notice_preview(client, job), await notice_preview(client, job)
            answers = await asyncio.gather(notice_apply(client, first), notice_apply(client, second))
            assert sorted(answer.status_code for answer in answers) == [200, 409]
            event = next(answer.json() for answer in answers if answer.status_code == 200)
            ticket = first if event["id"] == first["id"] else second
            assert event["inbox"] is True and event["suppressed"] is False
            assert event["job"]["id"] == job["id"] and event["job"]["trace_evidence"] == "matched_failed"
            receipt = (await client.get(BASE + "/previews/" + ticket["id"])).json()
            assert receipt == {**ticket, "state": "applied", "result": event}
            assert (await notice_apply(client, ticket)).status_code == 409
            assert (
                await post(client, BASE + "/preview", {"job_id": job["id"], "maintenance_revision": 0})
            ).status_code == 409
            async with app.state.operations.database.transaction() as session:
                before = (await session.execute(select(job_failure_notices))).one()
                immutable = before.payload
                assert (await session.execute(select(alert_events))).all() == []
                await session.execute(delete(jobs).where(jobs.c.id == job["id"]))
            clock.advance(90_000)
            # A new explicit preview runs existing shared receipt cleanup.
            next_job = await failed_job(app, client)
            await notice_preview(client, next_job)
            assert (await client.get(BASE + "/previews/" + ticket["id"])).status_code == 404
            await sign_in(other, "bob")
            assert (await other.get(BASE + "/records/" + ticket["id"])).status_code == 404
            assert (await other.get(BASE + "/history")).json()["records"] == []
            await sign_out(client)
            await sign_in(client)
            after_signin = len(peer.calls)
            assert (await client.get(BASE + "/previews/" + ticket["id"])).status_code == 404
            saved = await client.get(BASE + "/records/" + ticket["id"])
            assert saved.status_code == 200 and saved.json() == receipt
            history = (await client.get(BASE + "/history")).json()
            assert history["records"] == [receipt] and history["limited"] is False
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(select(job_failure_notices.c.payload))
                ).scalar_one() == immutable
            assert len(peer.calls) == after_signin and after_signin > native

    asyncio.run(run())


def test_job_maintenance_is_separate_and_half_open_suppression_never_changes_health(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            config = await maintenance_preview(app, client)
            saved_config = await maintenance_apply(client, config)
            assert saved_config.status_code == 200, saved_config.text
            public = (await client.get("/api/alerts")).json()
            assert all(rule["maintenance"]["revision"] == 0 for rule in public["rules"])
            assert (await client.get("/api/alerts/maintenance/records/" + config["id"])).status_code == 404
            before_window = await notice_preview(client, job, 1)
            clock.advance(60)
            assert (await notice_apply(client, before_window)).status_code == 409
            suppressed = await notice_preview(client, job, 1)
            assert (
                suppressed["suppressed"] is True
                and suppressed["maintenance_window_id"] == config["window"]["id"]
            )
            answer = await notice_apply(client, suppressed)
            assert answer.status_code == 200, answer.text
            assert answer.json()["inbox"] is False and answer.json()["suppressed"] is True
            assert answer.json()["job"]["id"] == job["id"]
            clock.advance(1)
            cancel = await maintenance_preview(
                app, client, 1, 1, action="cancel", window_id=config["window"]["id"]
            )
            assert (await maintenance_apply(client, cancel)).status_code == 200
            next_job = await failed_job(app, client)
            ticket = await notice_preview(client, next_job, 2)
            assert ticket["suppressed"] is False
            assert (await notice_apply(client, ticket)).json()["inbox"] is True
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(alert_events))).all() == []
                assert len((await session.execute(select(alert_maintenance_events))).all()) == 2
            assert (await client.get(BASE + "/maintenance/records/" + cancel["id"])).json()[
                "action"
            ] == "cancel"

    asyncio.run(run())


def test_source_configuration_and_notice_races_withdraw_unused_consent(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            old_notice = await notice_preview(client, job)
            schedule = await maintenance_preview(app, client)
            assert (await maintenance_apply(client, schedule)).status_code == 200
            assert (await notice_apply(client, old_notice)).status_code == 409
            stale_cancel = await maintenance_preview(
                app, client, 0, 1, action="cancel", window_id=schedule["window"]["id"]
            )
            ticket = await notice_preview(client, job, 1)
            assert (await notice_apply(client, ticket)).status_code == 200
            assert (await maintenance_apply(client, stale_cancel)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert len((await session.execute(select(job_failure_notices))).all()) == 1

    asyncio.run(run())


def test_changed_source_or_stored_proposal_cannot_save_and_strict_consent_is_required(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            ticket = await notice_preview(client, job)
            for consent in (False, 1, "true"):
                response = await post(
                    client, BASE + "/apply", {"preview_id": ticket["id"], "confirm": consent}
                )
                assert response.status_code == 422
            response = await client.post(
                BASE + "/apply", json={"preview_id": ticket["id"], "confirm": True}, headers=mutation(None)
            )
            assert response.status_code == 403
            async with app.state.operations.database.transaction() as session:
                await session.execute(update(jobs).where(jobs.c.id == job["id"]).values(attempt=2))
            assert (await notice_apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                await session.execute(update(jobs).where(jobs.c.id == job["id"]).values(attempt=1))
            for change in ("id", "time", "maintenance_revision"):
                fresh = await notice_preview(client, job)
                payload = dict(fresh)
                if change == "id":
                    payload["id"] = "f" * 32
                elif change == "time":
                    payload["created_at"] = (
                        app.state.operations.alerts.clock.now() + timedelta(seconds=1)
                    ).isoformat()
                    payload["expires_at"] = (
                        app.state.operations.alerts.clock.now() + timedelta(seconds=121)
                    ).isoformat()
                else:
                    payload["maintenance_revision"] = 1
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(alert_previews)
                        .where(alert_previews.c.id == fresh["id"])
                        .values(payload=json.dumps(payload))
                    )
                assert (await notice_apply(client, fresh)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_failure_notices))).all() == []

    asyncio.run(run())


def test_new_session_cannot_apply_or_read_old_receipt_but_can_read_owned_durable_result(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as same_owner:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            ticket = await notice_preview(client, job)
            await sign_in(same_owner)
            assert (await notice_apply(same_owner, ticket)).status_code == 404
            assert (await same_owner.get(BASE + "/previews/" + ticket["id"])).status_code == 404
            assert (await notice_apply(client, ticket)).status_code == 200
            assert (await same_owner.get(BASE + "/records/" + ticket["id"])).json()["state"] == "applied"
            assert (await client.get(BASE + "/history?start=1")).status_code == 422
            assert (await client.get(BASE + "/history?start=0&start=20")).status_code == 422

    asyncio.run(run())


@pytest.mark.parametrize("scope", ["owner", "global"])
def test_notice_capacity_refuses_new_entries_but_preserves_existing_recovery(peer, scope):
    from sqlalchemy import insert

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            first_job = await failed_job(app, client)
            first = await notice_preview(client, first_job)
            assert (await notice_apply(client, first)).status_code == 200
            saved = (await client.get(BASE + "/records/" + first["id"])).json()
            async with app.state.operations.database.transaction() as session:
                original = dict((await session.execute(select(job_failure_notices))).one()._mapping)
                count = 98 if scope == "owner" else 9998
                fixtures = []
                for index in range(count):
                    identifier = "e" + f"{index:031x}"
                    job = {
                        **saved["job"],
                        "id": "d" + f"{index:031x}",
                        "trace_id": None,
                        "trace_evidence": "missing",
                    }
                    result = {**saved["result"], "id": identifier, "job": job}
                    payload = {**saved, "id": identifier, "job": job, "result": result}
                    owner = "alice" if scope == "owner" else f"fixture-{index // 100}"
                    fixtures.append(
                        {
                            **original,
                            "id": identifier,
                            "job_id": job["id"],
                            "actor": owner,
                            "actor_key": owner,
                            "payload": json.dumps(payload),
                        }
                    )
                await session.execute(insert(job_failure_notices), fixtures)
            second = await failed_job(app, client)
            last = await notice_preview(client, second)
            assert (await notice_apply(client, last)).status_code == 200
            third = await failed_job(app, client)
            refusal = await post(
                client, BASE + "/preview", {"job_id": third["id"], "maintenance_revision": 0}
            )
            assert refusal.status_code == 409 and refusal.json()["code"] == "JOB_NOTICE_CAPACITY"
            assert (await client.get(BASE + "/records/" + first["id"])).json() == saved
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(
                        select(job_failure_notices.c.payload).where(job_failure_notices.c.id == first["id"])
                    )
                ).scalar_one() == original["payload"]

    asyncio.run(run())


def test_final_real_session_expiry_rolls_back_notice_and_receipt(peer, monkeypatch):
    from tests.operations_support import COOKIE

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            ticket = await notice_preview(client, job)
            store = app.state.auth_service._store
            record = store.find(client.cookies.get(COOKIE))
            original = JobNoticeRepository.save

            async def expire(self, *args):
                await original(self, *args)
                store.expire(record.key)

            monkeypatch.setattr(JobNoticeRepository, "save", expire)
            assert (await notice_apply(client, ticket)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_failure_notices))).all() == []
                assert (
                    await session.execute(
                        select(alert_previews.c.result).where(alert_previews.c.id == ticket["id"])
                    )
                ).scalar_one() is None
            monkeypatch.setattr(JobNoticeRepository, "save", original)
            await sign_in(client)
            fresh = await notice_preview(client, job)
            assert (await notice_apply(client, fresh)).status_code == 200

    asyncio.run(run())


def test_cancelled_notice_caller_drains_into_exact_owned_receipt_without_replay(peer, monkeypatch):
    from app.operations.records import Actor
    from tests.operations_support import COOKIE, PORTAL

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            ticket = await notice_preview(client, job)
            service = app.state.operations.alerts.notices
            original = service.repository.save
            entered, release = asyncio.Event(), asyncio.Event()

            async def held(*args):
                await original(*args)
                entered.set()
                await release.wait()

            monkeypatch.setattr(service.repository, "save", held)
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
                receipt = (await client.get(BASE + "/previews/" + ticket["id"])).json()
                assert receipt["state"] == "applied"
                assert (await client.get(BASE + "/records/" + ticket["id"])).json() == receipt
                assert (await notice_apply(client, ticket)).status_code == 409
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_maintenance_receipt_refuses_result_that_no_longer_matches_original_preview(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await maintenance_preview(app, client)
            applied = await maintenance_apply(client, ticket)
            assert applied.status_code == 200
            original = applied.json()
            for field in ("id", "changed_at", "window"):
                result = dict(original)
                if field == "id":
                    result["id"] = "f" * 32
                elif field == "changed_at":
                    result["changed_at"] = (clock.now() + timedelta(seconds=120)).isoformat()
                else:
                    result["window"] = {**original["window"], "reason": "upgrade"}
                async with app.state.operations.database.transaction() as session:
                    await session.execute(
                        update(alert_previews)
                        .where(alert_previews.c.id == ticket["id"])
                        .values(result=json.dumps(result))
                    )
                response = await client.get(BASE + "/maintenance/previews/" + ticket["id"])
                assert response.status_code == 409

    asyncio.run(run())


def test_upgrade0018_preserves_correlated_payload_index_and_drops_diagnostics_then_refuses(tmp_path):
    from sqlalchemy import insert, inspect

    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator
    from tests.operations_support import PORTAL

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0018_alert_outcome_recovery"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "previous-notices.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        async with previous.transaction() as session:
            await session.execute(
                insert(alert_events).values(
                    id="e" * 32,
                    portal=PORTAL,
                    actor_key="alice",
                    actor="alice",
                    probe="portal",
                    revision=1,
                    evaluated_at=ManualClock().now(),
                    payload='{"legacy":"synthetic-preservation"}',
                    preview_id="f" * 32,
                    preview_payload='{"synthetic":"correlation-duty"}',
                )
            )
            before = (await session.execute(select(alert_events))).all()
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert (await session.execute(select(alert_events))).all() == before
            assert (await session.execute(select(job_failure_notices))).all() == []
        async with upgraded._engine.begin() as connection:
            indexes = await connection.run_sync(lambda sync: inspect(sync).get_indexes("alert_events"))
            assert any(index["name"] == "uq_alert_events_preview_id" and index["unique"] for index in indexes)
            with pytest.raises(RuntimeError, match="outcome correlations"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0017_private_incidents")
                )
            assert "job_failure_notices" in await connection.run_sync(
                lambda sync: inspect(sync).get_table_names()
            )
        # The refused downgrade drops the 0033 approvals table, the 0032 webhook-secret column and the diagnostics-only 0031 snapshots first,
        # then the guard refuses: the revision stops at 0030, data intact (same
        # convention as test_downgrade_drops_diagnostics_then_refuses_older_duties).
        # Read the revision on the raw connection: status() would mark the
        # below-head database not-ready and block the data checks below.
        async with upgraded._engine.begin() as connection:
            assert await connection.run_sync(SchemaMigrator.current) == "0030_alert_quiet_hours_notifications"
        async with upgraded.transaction() as session:
            assert (await session.execute(select(alert_events))).all() == before
        await upgraded.close()

    asyncio.run(run())


def test_job_notice_offline_downgrade_refuses_before_bind(monkeypatch):
    from importlib import import_module
    from types import SimpleNamespace

    migration = import_module("migrations.versions.0019_job_failure_notices")
    monkeypatch.setattr(migration.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(migration.op, "get_bind", lambda: pytest.fail("Offline downgrade reached a bind."))
    with pytest.raises(RuntimeError, match="online downgrade"):
        migration.downgrade()


@pytest.mark.parametrize("boundary", ["ticket_expiry", "window_start"])
def test_final_clock_boundary_rolls_back_notice_and_receipt(peer, monkeypatch, boundary):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            revision = 0
            if boundary == "window_start":
                config = await maintenance_preview(app, client)
                assert (await maintenance_apply(client, config)).status_code == 200
                revision = 1
            ticket = await notice_preview(client, job, revision)
            original = JobNoticeRepository.save

            async def drift(self, *args):
                await original(self, *args)
                clock.advance(120 if boundary == "ticket_expiry" else 60)

            monkeypatch.setattr(JobNoticeRepository, "save", drift)
            assert (await notice_apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(job_failure_notices))).all() == []
                assert (
                    await session.execute(
                        select(alert_previews.c.result).where(alert_previews.c.id == ticket["id"])
                    )
                ).scalar_one() is None

    asyncio.run(run())


def test_new_notice_duty_refuses_downgrade_before_table_or_payload_loss(peer):
    from sqlalchemy import inspect

    from app.storage.migrations import SchemaMigrator

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            job = await failed_job(app, client)
            ticket = await notice_preview(client, job)
            assert (await notice_apply(client, ticket)).status_code == 200
            database = app.state.operations.database
            async with database.transaction() as session:
                before = (await session.execute(select(job_failure_notices))).all()
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="job notice duties"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0018_alert_outcome_recovery")
                    )
                assert "job_failure_notices" in await connection.run_sync(
                    lambda sync: inspect(sync).get_table_names()
                )
            async with database.transaction() as session:
                assert (await session.execute(select(job_failure_notices))).all() == before

    asyncio.run(run())
