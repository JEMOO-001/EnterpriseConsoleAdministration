"""Maintenance journals are bounded evidence, never a new cancellation-capacity gate."""

import asyncio
import json
from datetime import timedelta
from importlib import import_module
from types import SimpleNamespace

import pytest
from sqlalchemy import func, insert, inspect, select, update

from app.alerts.notices.maintenance_request_models import REQUEST_GLOBAL_LIMIT, REQUEST_OWNER_LIMIT
from app.alerts.notices.maintenance_request_store import MaintenanceRequestRepository
from app.alerts.notices.maintenance_requests import MaintenanceRequestService
from app.alerts.rules.maintenance_store import MaintenanceRepository
from app.storage.schema import (
    alert_maintenance_events,
    alert_maintenance_heads,
    alert_previews,
    evaluation_request_claims,
    evaluation_requests,
    maintenance_request_claims,
    maintenance_requests,
)
from tests.operations_support import COOKIE, PORTAL, ManualClock, browser, console, post, sign_in, sign_out
from tests.test_alert_maintenance import peer as peer

FAMILIES = ["maintenance", "job_maintenance"]


def base(family):
    return "/api/alerts" + ("/job-notices" if family == "job_maintenance" else "") + "/maintenance"


def service(app, family):
    alerts = app.state.operations.alerts
    return alerts.notices.maintenance if family == "job_maintenance" else alerts.maintenance


async def preview(app, client, family, revision=0, window=None):
    now = app.state.operations.alerts.clock.now()
    body = dict(
        probe="job_health" if family == "job_maintenance" else "portal",
        revision=0,
        maintenance_revision=revision,
        action="cancel" if window else "schedule",
    )
    body.update(
        dict(window_id=window)
        if window
        else dict(
            starts_at=(now + timedelta(seconds=60)).isoformat(),
            ends_at=(now + timedelta(seconds=180)).isoformat(),
            reason="planned_work",
        )
    )
    answer = await post(client, base(family) + "/preview", body)
    assert answer.status_code == 201, answer.text
    return answer.json()


async def apply(client, family, ticket):
    return await post(client, base(family) + "/apply", dict(preview_id=ticket["id"], confirm=True))


@pytest.mark.parametrize("family", FAMILIES)
def test_exact_record_is_private_separate_and_survives_receipt_cleanup_new_signin(peer, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as other:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, family)
            answer = await apply(client, family, ticket)
            assert answer.status_code == 200, answer.text
            identifier = ticket["id"]
            path = base(family) + "/requests/" + identifier
            record = (await client.get(path)).json()
            assert record["proposal"] == ticket and record["outcome"] == answer.json()
            assert record["family"] == family and not record["limited"]
            assert (await client.get(base(family) + "/requests")).json()["records"] == [record]
            wrong = FAMILIES[1] if family == FAMILIES[0] else FAMILIES[0]
            assert (await client.get(base(wrong) + "/requests/" + identifier)).status_code == 404
            await sign_in(other, "bob")
            assert (await other.get(path)).status_code == 404
            assert (await other.get(base(family) + "/requests")).json()["records"] == []
            await sign_out(client)
            await sign_in(client)
            assert (await apply(client, family, ticket)).status_code == 404
            native = len(peer.calls)
            assert (await client.get(path)).json() == record
            assert len(peer.calls) == native
            clock.advance(90_000)
            await preview(app, client, family, 1)
            assert (await client.get(base(family) + "/previews/" + identifier)).status_code == 404
            assert (await client.get(path)).json() == record
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(maintenance_request_claims))).all() == []
            for query in ("?start=1", "?start=0&start=20", "?owner=bob"):
                assert (await client.get(base(family) + "/requests" + query)).status_code == 422

    asyncio.run(run())


@pytest.mark.parametrize("family", FAMILIES)
@pytest.mark.parametrize("scope", ["owner", "global"])
def test_full_history_does_not_strand_last_cancellation_after100_actual_schedules(peer, family, scope):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            for number in range(100):
                ticket = await preview(app, client, family, number * 2)
                assert (await apply(client, family, ticket)).status_code == 200
                if number < 99:
                    cancellation = await preview(app, client, family, number * 2 + 1, ticket["id"])
                    assert (await apply(client, family, cancellation)).status_code == 200
            async with app.state.operations.database.transaction() as session:
                before = (await session.execute(select(alert_maintenance_events))).all()
                assert len(before) == 199
                sample = dict((await session.execute(select(maintenance_requests).limit(1))).one()._mapping)
                bound = REQUEST_OWNER_LIMIT if scope == "owner" else REQUEST_GLOBAL_LIMIT
                fixtures = []
                for index in range(bound - 199):
                    owner = "alice" if scope == "owner" else f"fixture-{index // REQUEST_OWNER_LIMIT}"
                    fixtures.append(
                        {
                            **sample,
                            "id": "f" + f"{index:031x}",
                            "actor": owner,
                            "actor_key": owner,
                            "payload": "{}",
                        }
                    )
                await session.execute(insert(maintenance_requests), fixtures)
            cancellation = await preview(app, client, family, 199, ticket["id"])
            answer = await apply(client, family, cancellation)
            assert answer.status_code == 200, answer.text
            assert answer.json()["maintenance_revision"] == 200
            assert answer.json()["window"]["cancelled_at"] is not None
            assert (await client.get(base(family) + "/requests/" + cancellation["id"])).status_code == 404
            assert (await client.get(base(family) + "/records/" + cancellation["id"])).json() == answer.json()
            assert (await apply(client, family, cancellation)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                after = (await session.execute(select(alert_maintenance_events))).all()
                assert [row for row in after if row.id != cancellation["id"]] == before
                assert (
                    await session.execute(select(func.count()).select_from(maintenance_requests))
                ).scalar_one() == bound

    asyncio.run(run())


@pytest.mark.parametrize("family", FAMILIES)
def test_final_save_expiry_retains_unknown_request_and_consumed_nonce(peer, monkeypatch, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, family)
            original = MaintenanceRepository.save

            async def expired(self, *args):
                await original(self, *args)
                clock.advance(120)

            monkeypatch.setattr(MaintenanceRepository, "save", expired)
            assert (await apply(client, family, ticket)).status_code == 409
            record = (await client.get(base(family) + "/requests/" + ticket["id"])).json()
            assert record["proposal"] == ticket and record["outcome"] is None
            assert (await apply(client, family, ticket)).status_code == 409
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(alert_maintenance_events))).all() == []
                assert (await session.execute(select(alert_maintenance_heads))).all() == []
                assert (await session.execute(select(maintenance_request_claims))).one()
                assert (await session.execute(select(alert_previews.c.result))).scalar_one() is None

    asyncio.run(run())


@pytest.mark.parametrize("family", FAMILIES)
def test_registration_final_session_expiry_rolls_back_claim_and_history(peer, monkeypatch, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, family)
            store = app.state.auth_service._store
            original = MaintenanceRequestRepository.consume

            async def expired(self, *args, **kwargs):
                await original(self, *args, **kwargs)
                store.expire(store.find(client.cookies.get(COOKIE)).key)

            monkeypatch.setattr(MaintenanceRequestRepository, "consume", expired)
            assert (await apply(client, family, ticket)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                for table in (maintenance_requests, maintenance_request_claims, alert_maintenance_events):
                    assert (await session.execute(select(table))).all() == []

    asyncio.run(run())


@pytest.mark.parametrize("family", FAMILIES)
def test_parallel_first_use_has_one_claim_record_and_change(peer, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, family)
            answers = await asyncio.gather(apply(client, family, ticket), apply(client, family, ticket))
            assert sorted(answer.status_code for answer in answers) == [200, 409]
            async with app.state.operations.database.transaction() as session:
                for table in (maintenance_requests, maintenance_request_claims, alert_maintenance_events):
                    assert len((await session.execute(select(table))).all()) == 1

    asyncio.run(run())


@pytest.mark.parametrize("family", FAMILIES)
def test_corrupt_positive_stays_unknown_and_delayed_read_loses_authority(peer, monkeypatch, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, family)
            assert (await apply(client, family, ticket)).status_code == 200
            path = base(family) + "/requests/" + ticket["id"]
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_maintenance_events).values(payload='{"private-marker":true}')
                )
            response = await client.get(path)
            assert response.json()["outcome"] is None and response.json()["limited"]
            assert "private-marker" not in response.text
            entered, release = asyncio.Event(), asyncio.Event()
            original = MaintenanceRequestService.project

            async def held(self, *args):
                result = await original(self, *args)
                entered.set()
                await release.wait()
                return result

            monkeypatch.setattr(MaintenanceRequestService, "project", held)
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


@pytest.mark.parametrize("family", FAMILIES)
def test_corrupt_page_can_be_empty_with_next_and_never_collects(peer, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, family)
            async with app.state.operations.database.transaction() as session:
                for index in range(1, 22):
                    identifier = f"{index:032x}"
                    proposal = {**ticket, "id": identifier, "window": {**ticket["window"], "id": identifier}}
                    await session.execute(
                        insert(maintenance_requests).values(
                            id=identifier,
                            family=family,
                            portal=PORTAL,
                            actor_key="alice",
                            actor="alice",
                            requested_at=clock.now(),
                            payload=json.dumps(proposal) if index == 1 else "{}",
                        )
                    )
            native = len(peer.calls)
            first = (await client.get(base(family) + "/requests")).json()
            assert first["records"] == [] and first["limited"] and first["next_start"] == 20
            last = (await client.get(base(family) + "/requests?start=20")).json()
            assert len(last["records"]) == 1 and last["records"][0]["outcome"] is None
            assert len(peer.calls) == native

    asyncio.run(run())


def test_physical0021_evaluation_history_preserved_before_any_downgrade_ddl(tmp_path, monkeypatch):
    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0021_evaluation_requests"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "maintenance-requests.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        async with previous.transaction() as session:
            await session.execute(
                insert(evaluation_requests).values(
                    id="a" * 32,
                    portal=PORTAL,
                    actor_key="alice",
                    actor="alice",
                    requested_at=ManualClock().now(),
                    payload='{"physical0021":"preserved"}',
                )
            )
            now = ManualClock().now()
            owner = dict(portal=PORTAL, actor_key="alice", actor="alice")
            await session.execute(
                insert(alert_previews).values(
                    id="c" * 32,
                    **owner,
                    session_ref="synthetic-session-digest",
                    kind="evaluation",
                    created_at=now,
                    expires_at=now + timedelta(minutes=2),
                    witness="d" * 64,
                    payload='{"physical0021-parent":"preserved"}',
                    result=None,
                )
            )
            await session.execute(
                insert(evaluation_request_claims).values(
                    id="c" * 32, **owner, requested_at=now, witness="e" * 64
                )
            )
            before = (await session.execute(select(evaluation_requests))).all()
            claims_before = (await session.execute(select(evaluation_request_claims))).all()
            parent_before = (await session.execute(select(alert_previews))).all()
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert (await session.execute(select(evaluation_requests))).all() == before
            assert (await session.execute(select(evaluation_request_claims))).all() == claims_before
            assert (await session.execute(select(alert_previews))).all() == parent_before
            assert (await session.execute(select(maintenance_requests))).all() == []
        async with upgraded._engine.begin() as connection:
            indexes = await connection.run_sync(lambda sync: inspect(sync).get_indexes("evaluation_requests"))
            assert any(item["name"] == "ix_evaluation_requests_owner" for item in indexes)
            keys = await connection.run_sync(
                lambda sync: inspect(sync).get_foreign_keys("evaluation_request_claims")
            )
            assert (
                keys[0]["referred_table"] == "alert_previews" and keys[0]["options"]["ondelete"] == "CASCADE"
            )
            with pytest.raises(RuntimeError, match="evaluation request duties"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0021_evaluation_requests")
                )
            assert "maintenance_requests" in await connection.run_sync(
                lambda sync: inspect(sync).get_table_names()
            )
        await upgraded.close()

    asyncio.run(run())
    migration = import_module("migrations.versions.0022_maintenance_requests")
    monkeypatch.setattr(migration.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(migration.op, "get_bind", lambda: pytest.fail("Offline bind reached."))
    with pytest.raises(RuntimeError, match="online downgrade"):
        migration.downgrade()


@pytest.mark.parametrize("family", FAMILIES)
def test_final_save_lost_session_keeps_registered_request_but_rolls_back_change(peer, monkeypatch, family):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, family)
            store = app.state.auth_service._store
            identity = store.find(client.cookies.get(COOKIE))
            original = MaintenanceRepository.save

            async def revoked(self, *args):
                await original(self, *args)
                store.expire(identity.key)

            monkeypatch.setattr(MaintenanceRepository, "save", revoked)
            assert (await apply(client, family, ticket)).status_code == 401
            async with app.state.operations.database.transaction() as session:
                assert (await session.execute(select(alert_maintenance_events))).all() == []
                assert (await session.execute(select(alert_maintenance_heads))).all() == []
                assert (await session.execute(select(maintenance_requests))).one()
                assert (await session.execute(select(alert_previews.c.result))).scalar_one() is None
            await sign_in(client)
            record = (await client.get(base(family) + "/requests/" + ticket["id"])).json()
            assert record["proposal"] == ticket and record["outcome"] is None
            assert (await apply(client, family, ticket)).status_code == 404

    asyncio.run(run())


@pytest.mark.parametrize("family", FAMILIES)
def test_cancelled_client_drains_registration_and_exact_change_once(peer, monkeypatch, family):
    from app.operations.records import Actor

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, family)
            entered, release = asyncio.Event(), asyncio.Event()
            original = MaintenanceRequestRepository.consume

            async def held(self, *args, **kwargs):
                await original(self, *args, **kwargs)
                entered.set()
                await release.wait()

            monkeypatch.setattr(MaintenanceRequestRepository, "consume", held)
            store = app.state.auth_service._store
            lease = store.lease(store.find(client.cookies.get(COOKIE)))
            pending = asyncio.create_task(
                service(app, family).apply(
                    Actor.of(PORTAL, "alice"), lease.session_reference(), ticket["id"], lease.confirm
                )
            )
            try:
                await asyncio.wait_for(entered.wait(), 2)
                pending.cancel()
                release.set()
                with pytest.raises(asyncio.CancelledError):
                    await pending
                assert (await client.get(base(family) + "/requests/" + ticket["id"])).json()["outcome"][
                    "id"
                ] == ticket["id"]
                assert (await apply(client, family, ticket)).status_code == 409
                async with app.state.operations.database.transaction() as session:
                    for table in (maintenance_requests, maintenance_request_claims, alert_maintenance_events):
                        assert len((await session.execute(select(table))).all()) == 1
            finally:
                release.set()
                if not pending.done():
                    await pending

    asyncio.run(run())


def test_claim_parent_receipt_retains_existing_downgrade_refusal(peer, monkeypatch):
    from sqlalchemy import delete

    from app.alerts.rules.maintenance import MaintenanceService, changed
    from app.storage.migrations import SchemaMigrator

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, "maintenance")

            async def interrupted(*args):
                raise changed()

            monkeypatch.setattr(MaintenanceService, "_apply", interrupted)
            assert (await apply(client, "maintenance", ticket)).status_code == 409
            database = app.state.operations.database
            async with database.transaction() as session:
                await session.execute(delete(maintenance_requests))
                before = (await session.execute(select(maintenance_request_claims))).all()
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="private receipts"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0021_evaluation_requests")
                    )
                assert "maintenance_request_claims" in await connection.run_sync(
                    lambda sync: inspect(sync).get_table_names()
                )
            async with database.transaction() as session:
                assert (await session.execute(select(maintenance_request_claims))).all() == before

    asyncio.run(run())


@pytest.mark.parametrize("duty", ["history", "claim"])
def test_new_maintenance_duties_refuse_before_ddl_when_older_guards_have_no_duty(peer, monkeypatch, duty):
    from sqlalchemy import delete

    from app.alerts.rules.maintenance import MaintenanceService, changed
    from app.storage.migrations import SchemaMigrator

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket = await preview(app, client, "maintenance")

            async def interrupted(*args):
                raise changed()

            monkeypatch.setattr(MaintenanceService, "_apply", interrupted)
            assert (await apply(client, "maintenance", ticket)).status_code == 409
            database = app.state.operations.database
            async with database.transaction() as session:
                if duty == "history":
                    # Physical preservation fixture: receipt removal cascades the claim only.
                    await session.execute(delete(alert_previews))
                    assert (await session.execute(select(maintenance_request_claims))).all() == []
                else:
                    # Isolate the new FK claim guard from the older maintenance receipt guard.
                    # This synthetic storage fixture is not a public action lifecycle.
                    await session.execute(delete(maintenance_requests))
                    await session.execute(update(alert_previews).values(kind="evaluation"))
                table = maintenance_requests if duty == "history" else maintenance_request_claims
                before = (await session.execute(select(table))).all()
                assert len(before) == 1
            async with database._engine.begin() as connection:
                with pytest.raises(RuntimeError, match="maintenance request duties"):
                    await connection.run_sync(
                        lambda sync: SchemaMigrator().downgrade(sync, "0021_evaluation_requests")
                    )
                assert table.name in await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            async with database.transaction() as session:
                assert (await session.execute(select(table))).all() == before

    asyncio.run(run())
