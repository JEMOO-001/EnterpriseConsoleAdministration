"""Private certificate notices over seeded historical jobs/real snapshots and isolated ASGI storage."""

import asyncio
import json
from datetime import timedelta

import pytest
from sqlalchemy import delete, insert, select, update

from app.alerts.notices.certificate_notice_store import CertificateNoticeRepository
from app.operations.records import Actor
from app.storage.schema import (
    alert_maintenance_events,
    alert_previews,
    certificate_notice_claims,
    certificate_notice_requests,
    certificate_notices,
    inventory_snapshots,
    jobs,
    maintenance_requests,
)
from tests.operations_support import (
    COOKIE,
    PORTAL,
    FakePortal,
    browser,
    console,
    post,
    route_outbound,
    sign_in,
    sign_out,
)
from tests.test_alert_certificates import ManualClock, gateway, seed

BASE = "/api/alerts/certificate-notices"


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


async def preview(client, identifier, target="edge"):
    policy = (await client.get(BASE + "/policy")).json()
    response = await post(
        client,
        BASE + "/preview",
        {
            "job_id": identifier,
            "target": target,
            "revision": policy["revision"],
            "maintenance_revision": policy["maintenance"]["revision"],
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


async def apply(client, ticket, *, maintenance=False):
    return await post(
        client,
        BASE + ("/maintenance/apply" if maintenance else "/apply"),
        {"preview_id": ticket["id"], "confirm": True},
    )


async def schedule(client, clock, *, start=0, duration=120):
    policy = (await client.get(BASE + "/policy")).json()
    response = await post(
        client,
        BASE + "/maintenance/preview",
        {
            "probe": "cert_expiry",
            "revision": policy["revision"],
            "maintenance_revision": policy["maintenance"]["revision"],
            "action": "schedule",
            "starts_at": (clock.now() + timedelta(seconds=start)).isoformat(),
            "ends_at": (clock.now() + timedelta(seconds=start + duration)).isoformat(),
            "reason": "planned_work",
        },
    )
    assert response.status_code == 201, response.text
    ticket = response.json()
    response = await apply(client, ticket, maintenance=True)
    assert response.status_code == 200, response.text
    return ticket, response.json()


async def cancel(client):
    policy = (await client.get(BASE + "/policy")).json()
    response = await post(
        client,
        BASE + "/maintenance/preview",
        {
            "probe": "cert_expiry",
            "revision": policy["revision"],
            "maintenance_revision": policy["maintenance"]["revision"],
            "action": "cancel",
            "window_id": policy["maintenance"]["window"]["id"],
        },
    )
    assert response.status_code == 201, response.text
    response = await apply(client, response.json(), maintenance=True)
    assert response.status_code == 200, response.text
    return response.json()


def test_notice_full_flow_exact_dedupe_and_cleanup_new_session_recovery(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            await sign_in(client)
            await sign_in(other, "bob")
            identifier, saved, clock = await seed(app)
            calls = len(peer.calls)
            ticket = await preview(client, identifier)
            assert ticket["source"]["threshold"] == "critical" and ticket["state"] == "preview"
            assert (await client.get(BASE + "/history")).json()["records"] == []
            response = await apply(client, ticket)
            assert response.status_code == 200, response.text
            result = response.json()
            assert result["inbox"] is True and result["suppressed"] is False
            assert result["source"] == ticket["source"] and result["revision"] == 1
            assert "secret-marker" not in response.text and "Configured base" not in response.text
            assert (await apply(client, ticket)).status_code == 409
            assert (await client.get(BASE + "/previews/" + ticket["id"])).json()["result"] == result
            assert (await client.get(BASE + "/records/" + ticket["id"])).json()["result"] == result
            assert (await client.get(BASE + "/requests/" + ticket["id"])).json()["outcome"] == result
            policy = (await client.get(BASE + "/policy")).json()
            duplicate = await post(
                client,
                BASE + "/preview",
                {
                    "job_id": identifier,
                    "target": "edge",
                    "revision": policy["revision"],
                    "maintenance_revision": 0,
                },
            )
            assert duplicate.status_code == 409 and duplicate.json()["code"] == "CERTIFICATE_NOTICE_EXISTS"
            assert (await other.get(BASE + "/history")).json()["records"] == []
            assert (await other.get(BASE + "/records/" + ticket["id"])).status_code == 404
            async with app.state.operations.database.transaction() as session:
                await session.execute(delete(inventory_snapshots).where(inventory_snapshots.c.id == saved.id))
                await session.execute(delete(jobs).where(jobs.c.id == identifier))
            clock.advance(90000)
            # Existing explicit endpoint maintenance preview invokes shared receipt cleanup.
            response = await post(
                client,
                "/api/alerts/maintenance/preview",
                {
                    "probe": "portal",
                    "revision": 0,
                    "maintenance_revision": 0,
                    "action": "schedule",
                    "starts_at": clock.now().isoformat(),
                    "ends_at": (clock.now() + timedelta(minutes=2)).isoformat(),
                    "reason": "planned_work",
                },
            )
            assert response.status_code == 201, response.text
            assert (await client.get(BASE + "/previews/" + ticket["id"])).status_code == 404
            await sign_out(client)
            await sign_in(client)
            assert (await client.get(BASE + "/records/" + ticket["id"])).json()["result"] == result
            request = (await client.get(BASE + "/requests/" + ticket["id"])).json()
            assert request["proposal"] == ticket and request["outcome"] == result
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(certificate_notice_claims))).all() == []
                assert len((await session.execute(select(certificate_notices))).all()) == 1
            # Only explicit sign-out/sign-in contact the synthetic Portal after the initial observation.
            assert len(peer.calls) == calls + 2

    asyncio.run(run())


def test_original_observation_7_14_30day_thresholds_are_not_live_certificate_health(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            for days, expected in [
                (29, "warning"),
                (14, "warning"),
                (13, "elevated"),
                (7, "elevated"),
                (6, "critical"),
            ]:
                now = ManualClock().now()
                identifier, _, _ = await seed(app, [gateway(now, days)])
                ticket = await preview(client, identifier)
                assert ticket["source"]["threshold"] == expected
                assert (await apply(client, ticket)).status_code == 200
            identifier, _, _ = await seed(app, [gateway(ManualClock().now(), 30)])
            state = (await client.get(BASE + "/policy")).json()
            response = await post(
                client,
                BASE + "/preview",
                {
                    "job_id": identifier,
                    "target": "edge",
                    "revision": state["revision"],
                    "maintenance_revision": 0,
                },
            )
            assert response.status_code == 409

    asyncio.run(run())


def test_separate_maintenance_suppresses_only_entry_and_boundaries_refuse_old_proposal(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, _, clock = await seed(app)
            scheduled, window = await schedule(client, clock, start=10)
            ticket = await preview(client, identifier)
            assert ticket["suppressed"] is False
            clock.advance(11)
            assert (await apply(client, ticket)).status_code == 409
            assert (await client.get(BASE + "/requests/" + ticket["id"])).json()["outcome"] is None
            ticket = await preview(client, identifier)
            assert ticket["suppressed"] and ticket["maintenance_window_id"] == window["window"]["id"]
            saved = (await apply(client, ticket)).json()
            assert saved["suppressed"] and not saved["inbox"]
            assert (await client.get(BASE + "/maintenance/requests/" + scheduled["id"])).json()[
                "outcome"
            ] == window
            assert (await client.get(BASE + "/maintenance/records/" + scheduled["id"])).json() == window
            assert (await client.get("/api/alerts")).json()["rules"][0]["active_alert"] is None
            assert all(
                record["maintenance"]["revision"] == 0
                for record in (await client.get("/api/alerts")).json()["rules"]
            )
            cancelled = await cancel(client)
            assert cancelled["window"]["cancelled_at"] is not None
            assert (await client.get(BASE + "/policy")).json()["maintenance"]["revision"] == 2

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["expiry", "backward", "source", "window_end"])
def test_final_save_rollback_preserves_unknown_original_and_blocks_replay(peer, monkeypatch, mode):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, saved, clock = await seed(app)
            if mode == "window_end":
                await schedule(client, clock, duration=60)
            ticket = await preview(client, identifier)
            original = CertificateNoticeRepository.save

            async def lost(self, session, *args):
                await original(self, session, *args)
                if mode == "source":
                    await session.execute(
                        update(inventory_snapshots)
                        .where(inventory_snapshots.c.id == saved.id)
                        .values(report=saved.model_dump_json().replace("private-name-marker", "changed-name"))
                    )
                else:
                    clock.advance(121 if mode == "expiry" else 60.000001 if mode == "window_end" else -1)

            monkeypatch.setattr(CertificateNoticeRepository, "save", lost)
            response = await apply(client, ticket)
            assert response.status_code == 409, response.text
            request = (await client.get(BASE + "/requests/" + ticket["id"])).json()
            assert request["proposal"] == ticket and request["outcome"] is None
            assert (await apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(certificate_notices))).all() == []
                assert len((await session.execute(select(certificate_notice_claims))).all()) == 1
                assert (
                    await session.execute(
                        select(alert_previews.c.result).where(alert_previews.c.id == ticket["id"])
                    )
                ).scalar_one() is None

    asyncio.run(run())


@pytest.mark.parametrize("phase", ["registration", "save"])
def test_real_session_authority_loss_rolls_back_correct_stage(peer, monkeypatch, phase):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, _, _ = await seed(app)
            ticket = await preview(client, identifier)
            store = app.state.auth_service._store
            method = "consume" if phase == "registration" else "save"
            original = getattr(CertificateNoticeRepository, method)

            async def expired(self, *args):
                await original(self, *args)
                store.expire(store.find(client.cookies.get(COOKIE)).key)

            monkeypatch.setattr(CertificateNoticeRepository, method, expired)
            assert (await apply(client, ticket)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(certificate_notices))).all() == []
                for table in (certificate_notice_requests, certificate_notice_claims):
                    assert len((await session.execute(select(table))).all()) == (1 if phase == "save" else 0)
            if phase == "save":
                await sign_in(client)
                assert (await client.get(BASE + "/requests/" + ticket["id"])).json()["outcome"] is None

    asyncio.run(run())


def test_nonblocking_request_history_caps_preserve_positive_save_and_exact_record(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, _, clock = await seed(app)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(certificate_notice_requests),
                    [
                        dict(
                            id=f"{i:032x}",
                            portal=PORTAL,
                            actor_key="alice" if i < 125 else "bob",
                            actor="alice" if i < 125 else "bob",
                            requested_at=clock.now(),
                            payload="{}",
                        )
                        for i in range(12500)
                    ],
                )
            ticket = await preview(client, identifier)
            result = await apply(client, ticket)
            assert result.status_code == 200, result.text
            assert (await client.get(BASE + "/requests/" + ticket["id"])).status_code == 404
            assert (await client.get(BASE + "/records/" + ticket["id"])).json()["result"] == result.json()
            assert (await apply(client, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert len((await session.execute(select(certificate_notice_requests))).all()) == 12500

    asyncio.run(run())


@pytest.mark.parametrize("mode", ["race", "cancel"])
def test_once_only_race_and_cancellation_drain_do_not_duplicate_notice(peer, monkeypatch, mode):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, _, _ = await seed(app)
            ticket = await preview(client, identifier)
            if mode == "race":
                responses = await asyncio.gather(apply(client, ticket), apply(client, ticket))
                assert sorted(row.status_code for row in responses) == [200, 409]
            else:
                entered, release = asyncio.Event(), asyncio.Event()
                original = CertificateNoticeRepository.consume

                async def held(self, *args):
                    await original(self, *args)
                    entered.set()
                    await release.wait()

                monkeypatch.setattr(CertificateNoticeRepository, "consume", held)
                store = app.state.auth_service._store
                lease = store.lease(store.find(client.cookies.get(COOKIE)))
                pending = asyncio.create_task(
                    app.state.operations.alerts.certificate_notices.apply(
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
            async with app.state.operations.database.transaction() as session:
                for table in (certificate_notices, certificate_notice_requests, certificate_notice_claims):
                    assert len((await session.execute(select(table))).all()) == 1

    asyncio.run(run())


def test_strict_inputs_source_freshness_and_corrupt_positive_remain_unknown(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, _, clock = await seed(app)
            body = {"job_id": identifier, "target": "edge", "revision": 0, "maintenance_revision": 0}
            for patch in (
                {"target": "../outside"},
                {"job_id": "bad"},
                {"revision": True},
                {"maintenance_revision": True},
                {"destination": "https://private.invalid"},
            ):
                assert (await post(client, BASE + "/preview", {**body, **patch})).status_code == 422
            assert (await client.post(BASE + "/preview", json=body)).status_code == 403
            ticket = await preview(client, identifier)
            assert (
                await post(client, BASE + "/apply", {"preview_id": ticket["id"], "confirm": 1})
            ).status_code == 422
            result = await apply(client, ticket)
            assert result.status_code == 200
            applied = (await client.get(BASE + "/records/" + ticket["id"])).json()
            applied["result"]["id"] = "f" * 32
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(certificate_notices)
                    .where(certificate_notices.c.id == ticket["id"])
                    .values(payload=json.dumps(applied))
                )
            record = (await client.get(BASE + "/requests/" + ticket["id"])).json()
            assert record["outcome"] is None and record["limited"]
            assert (await client.get(BASE + "/records/" + ticket["id"])).status_code == 409
            clock.advance(1801)
            assert (await post(client, BASE + "/preview", body)).status_code == 409

    asyncio.run(run())


def test_destination_validity_dedupe_survives_new_jobs_but_not_reused_target_destination(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, saved, _ = await seed(app)
            assert (await apply(client, await preview(client, identifier))).status_code == 200
            resource = saved.resources[0].model_copy(deep=True)
            for observation in resource.observations:
                observation.checked_at = ManualClock().now().replace(microsecond=0)
            another, _, _ = await seed(app, [resource])
            policy = (await client.get(BASE + "/policy")).json()
            response = await post(
                client,
                BASE + "/preview",
                {
                    "job_id": another,
                    "target": "edge",
                    "revision": policy["revision"],
                    "maintenance_revision": 0,
                },
            )
            assert response.status_code == 409 and response.json()["code"] == "CERTIFICATE_NOTICE_EXISTS"
            resource.facts["Configured base"] = "https://changed-destination.invalid/gateway"
            for observation in resource.observations:
                observation.checked_at = ManualClock().now().replace(microsecond=0)
            another, _, _ = await seed(app, [resource])
            ticket = await preview(client, another)
            response = await apply(client, ticket)
            assert response.status_code == 200 and "changed-destination" not in response.text

    asyncio.run(run())


def test_final_maintenance_cancellation_survives_notice_and_shared_history_caps(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, _, clock = await seed(app)
            ticket = await preview(client, identifier)
            result = (await apply(client, ticket)).json()
            positive = {**ticket, "state": "applied", "result": result}
            async with app.state.operations.database.transaction() as session:
                fixtures = []
                for index in range(1, 10000):
                    own = index < 100
                    row_id = f"{100000 + index:032x}"
                    payload = {
                        **positive,
                        "id": row_id,
                        "revision": index if own else 0,
                        "result": {**result, "id": row_id, "revision": index + 1 if own else 1},
                    }
                    fixtures.append(
                        dict(
                            id=row_id,
                            portal=PORTAL,
                            actor_key="alice" if own else "bob",
                            actor="alice" if own else "bob",
                            dedupe_key=f"{index:064x}",
                            evaluated_at=clock.now(),
                            payload=json.dumps(payload) if own else "{}",
                        )
                    )
                await session.execute(insert(certificate_notices), fixtures)
            assert (await client.get(BASE + "/policy")).json()["revision"] == 100
            for index in range(100):
                await schedule(client, clock)
                if index < 99:
                    await cancel(client)
            policy = (await client.get(BASE + "/policy")).json()
            assert (
                policy["maintenance"]["revision"] == 199 and policy["maintenance"]["scheduled_windows"] == 100
            )
            async with app.state.operations.database.transaction() as session:
                before = (await session.execute(select(alert_maintenance_events))).all()
                assert len(before) == 199
                await session.execute(
                    insert(maintenance_requests),
                    [
                        dict(
                            id=f"{200000 + index:032x}",
                            portal=PORTAL,
                            actor_key="alice" if index < 1301 else "bob",
                            actor="alice" if index < 1301 else "bob",
                            family="maintenance",
                            requested_at=clock.now(),
                            payload="{}",
                        )
                        for index in range(24801)
                    ],
                )
            final = await cancel(client)
            assert final["maintenance_revision"] == 200
            assert (await client.get(BASE + "/maintenance/requests/" + final["id"])).status_code == 404
            assert (await client.get(BASE + "/maintenance/records/" + final["id"])).json() == final
            async with app.state.operations.database.transaction() as session:
                assert (
                    await session.execute(
                        select(alert_maintenance_events).where(alert_maintenance_events.c.id != final["id"])
                    )
                ).all() == before
                assert len((await session.execute(select(maintenance_requests))).all()) == 25000

    asyncio.run(run())


def test_physical0024_request_state_survives_and_new_migration_refuses_duty_loss(tmp_path, monkeypatch):
    from importlib import import_module
    from types import SimpleNamespace

    from sqlalchemy import inspect

    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator
    from app.storage.schema import incident_request_claims, incident_requests

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0024_incident_requests"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "certificate-notice-migration.sqlite3")
        old = Database(location, migrator=Previous())
        assert await old.open()
        now, owner = ManualClock().now(), dict(portal=PORTAL, actor_key="alice", actor="alice")
        async with old.transaction() as session:
            await session.execute(
                insert(incident_requests).values(
                    id="a" * 32, **owner, requested_at=now, payload='{"physical0024":"preserved"}'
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
                    payload='{"physical0024-parent":"preserved"}',
                    result=None,
                )
            )
            await session.execute(
                insert(incident_request_claims).values(
                    id="b" * 32, **owner, requested_at=now, witness="d" * 64
                )
            )
            before = [
                (await session.execute(select(table))).all()
                for table in (incident_requests, incident_request_claims, alert_previews)
            ]
        await old.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert [
                (await session.execute(select(table))).all()
                for table in (incident_requests, incident_request_claims, alert_previews)
            ] == before
        async with upgraded._engine.begin() as connection:
            indexes = await connection.run_sync(lambda sync: inspect(sync).get_indexes("incident_requests"))
            keys = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("incident_request_claims")
            )
            assert any(row["name"] == "ix_incident_requests_owner" for row in indexes)
            assert (
                keys[0]["referred_table"] == "alert_previews" and keys[0]["options"]["ondelete"] == "CASCADE"
            )
            module = import_module("migrations.versions.0025_certificate_notices")

            class Bound:
                @staticmethod
                def get_context():
                    return SimpleNamespace(as_sql=False)

                @staticmethod
                def get_bind():
                    return connection.sync_connection

                @staticmethod
                def drop_index(*args, **kwargs):
                    raise AssertionError("No DDL before duty refusal.")

                drop_table = drop_index

            monkeypatch.setattr(module, "op", Bound)
            with pytest.raises(RuntimeError, match="incident request duties"):
                await connection.run_sync(lambda sync: module.downgrade())
            assert await connection.run_sync(lambda sync: inspect(sync).has_table("certificate_notices"))
        await upgraded.close()

    asyncio.run(run())
    module = import_module("migrations.versions.0025_certificate_notices")

    class Offline:
        @staticmethod
        def get_context():
            return SimpleNamespace(as_sql=True)

        @staticmethod
        def get_bind():
            raise AssertionError("Offline refusal precedes bind access.")

    monkeypatch.setattr(module, "op", Offline)
    with pytest.raises(RuntimeError, match="inspected online"):
        module.downgrade()


def test_empty_limited_request_page_and_real_signout_withhold_late_private_original(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            await sign_in(client)
            identifier, _, clock = await seed(app)
            ticket = await preview(client, identifier)
            assert (await apply(client, ticket)).status_code == 200
            clock.advance(1)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    insert(certificate_notice_requests),
                    [
                        dict(
                            id=f"{index:032x}",
                            portal=PORTAL,
                            actor_key="alice",
                            actor="alice",
                            requested_at=clock.now(),
                            payload="{}",
                        )
                        for index in range(20)
                    ],
                )
            record = app.state.auth_service._store.find(client.cookies.get(COOKIE))
            last_seen, calls = record.last_seen, len(peer.calls)
            first = await client.get(BASE + "/requests")
            assert first.status_code == 200
            assert (
                first.json()["records"] == [] and first.json()["limited"] and first.json()["next_start"] == 20
            )
            last = (await client.get(BASE + "/requests?start=20")).json()
            assert (
                last["records"][0]["proposal"] == ticket
                and last["records"][0]["outcome"]["id"] == ticket["id"]
            )
            assert record.last_seen == last_seen and len(peer.calls) == calls
            entered, release = asyncio.Event(), asyncio.Event()
            original = CertificateNoticeRepository.request

            async def held(self, *args):
                result = await original(self, *args)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(CertificateNoticeRepository, "request", held)
            read = asyncio.create_task(client.get(BASE + "/requests/" + ticket["id"]))
            try:
                await asyncio.wait_for(entered.wait(), 2)
                await sign_out(client)
                release.set()
                response = await read
                assert response.status_code == 401 and ticket["source"]["snapshot_id"] not in response.text
            finally:
                release.set()
                if not read.done():
                    await read

    asyncio.run(run())


@pytest.mark.parametrize("duty", ["notice", "request", "claim"])
def test_new_certificate_duties_refuse_downgrade_before_any_ddl(tmp_path, monkeypatch, duty):
    from importlib import import_module
    from types import SimpleNamespace

    from sqlalchemy import inspect

    from app.storage.database import Database
    from app.storage.location import DatabaseLocation

    async def run():
        database = Database(DatabaseLocation.sqlite_file(tmp_path / ("cert-duty-" + duty + ".sqlite3")))
        assert await database.open()
        owner, now, identifier = (
            dict(portal=PORTAL, actor="alice", actor_key="alice"),
            ManualClock().now(),
            "a" * 32,
        )
        table = {
            "notice": certificate_notices,
            "request": certificate_notice_requests,
            "claim": certificate_notice_claims,
        }[duty]
        async with database.transaction() as session:
            if duty == "notice":
                values = dict(dedupe_key="b" * 64, evaluated_at=now, payload="{}")
            elif duty == "request":
                values = dict(requested_at=now, payload="{}")
            else:
                await session.execute(
                    insert(alert_previews).values(
                        id=identifier,
                        **owner,
                        kind="evaluation",
                        session_ref="synthetic",
                        created_at=now,
                        expires_at=now + timedelta(minutes=2),
                        witness="c" * 64,
                        payload="{}",
                        result=None,
                    )
                )
                values = dict(requested_at=now, witness="d" * 64)
            await session.execute(insert(table).values(id=identifier, **owner, **values))
        module = import_module("migrations.versions.0025_certificate_notices")
        async with database._engine.begin() as connection:

            class Bound:
                @staticmethod
                def get_context():
                    return SimpleNamespace(as_sql=False)

                @staticmethod
                def get_bind():
                    return connection.sync_connection

                @staticmethod
                def drop_index(*args, **kwargs):
                    raise AssertionError("No DDL before certificate duty refusal.")

                drop_table = drop_index

            monkeypatch.setattr(module, "op", Bound)
            with pytest.raises(RuntimeError, match="certificate notice duties"):
                await connection.run_sync(lambda sync: module.downgrade())
            assert await connection.run_sync(lambda sync: inspect(sync).has_table(table.name))
        async with database.transaction() as session:
            assert len((await session.execute(select(table))).all()) == 1
        await database.close()

    asyncio.run(run())
