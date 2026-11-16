"""Owned durable evaluation observations through real ASGI/migrated temporary SQLite."""

import asyncio

import pytest
from sqlalchemy import select, update

from app.storage.schema import alert_events
from tests.operations_support import (
    FakePortal,
    ManualClock,
    browser,
    console,
    route_outbound,
    sign_in,
    sign_out,
)
from tests.test_alert_archives import archive_apply, archive_preview
from tests.test_saved_health_alerts import apply, opened, preview, seed


@pytest.fixture
def peer(monkeypatch):
    peer = FakePortal()
    route_outbound(monkeypatch, peer)
    return peer


def test_committed_outcome_survives_real_receipt_cleanup_archive_and_new_signin(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            native = len(peer.calls)
            ticket, event = await opened(app, client)
            async with app.state.operations.database.transaction() as session:
                original_payload = (
                    await session.execute(
                        select(alert_events.c.payload).where(alert_events.c.id == event["id"])
                    )
                ).scalar_one()
            app.state.operations.alerts.clock.advance(90_000)
            anchor = (await seed(app, ["healthy"] * 2))[-1]
            recovered = await apply(client, await preview(client, anchor, 1))
            assert recovered.status_code == 200
            archived = await archive_apply(client, await archive_preview(client, 2))
            assert archived.status_code == 200
            assert (await client.get(f"/api/alerts/previews/{ticket['id']}")).status_code == 404
            await sign_out(client)
            await sign_in(client)
            after_signin = len(peer.calls)
            record = await client.get(f"/api/alerts/records/{ticket['id']}")
            assert record.status_code == 200, record.text
            assert record.json()["preview"] == {**ticket, "state": "applied", "result": event}
            page = await client.get("/api/alerts/records?start=0")
            assert page.status_code == 200
            assert ticket["id"] in [entry["id"] for entry in page.json()["records"]]
            assert page.json()["limited"] is False
            async with app.state.operations.database.transaction() as session:
                row = (
                    await session.execute(select(alert_events).where(alert_events.c.id == event["id"]))
                ).first()
                assert row.payload == original_payload and row.archive_id is not None
                assert row.preview_id == ticket["id"]
            assert len(peer.calls) == after_signin
            assert after_signin > native
            assert "session_ref" not in record.text and "witness" not in record.text
            assert "private-native-message-do-not-copy" not in record.text

    asyncio.run(run())


def test_record_reads_are_owned_closed_bounded_and_missing_never_proves_noncommit(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client, browser(app) as foreign:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, event = await opened(app, client)
            session_record = next(
                record
                for record in app.state.auth_service._store._records.values()
                if record.state == "authenticated"
            )
            seen = session_record.last_seen
            await sign_in(foreign, "bob")
            native = len(peer.calls)
            own = await client.get(f"/api/alerts/records/{ticket['id']}")
            assert own.status_code == 200
            assert (await foreign.get(f"/api/alerts/records/{ticket['id']}")).status_code == 404
            assert (await foreign.get("/api/alerts/records")).json()["records"] == []
            missing = await client.get("/api/alerts/records/" + "f" * 32)
            assert missing.status_code == 404 and event["id"] not in missing.text
            for suffix in ("?start=1", "?start=111020", "?start=0&start=20", "?token=synthetic"):
                answer = await client.get("/api/alerts/records" + suffix)
                assert answer.status_code == 422
            assert (await client.get(f"/api/alerts/records/{ticket['id']}?extra=1")).status_code == 422
            assert len(peer.calls) == native
            assert session_record.last_seen == seen

    asyncio.run(run())


def test_saved_outcome_read_loses_old_lease_without_publishing_and_new_signin_can_read(peer, monkeypatch):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, _ = await opened(app, client)
            entered, release = asyncio.Event(), asyncio.Event()
            repository = app.state.operations.alerts.repository
            original = repository.outcome_record

            async def waiting(*args):
                row = await original(*args)
                entered.set()
                await release.wait()
                return row

            monkeypatch.setattr(repository, "outcome_record", waiting)
            pending = asyncio.create_task(client.get(f"/api/alerts/records/{ticket['id']}"))
            await entered.wait()
            await sign_out(client)
            release.set()
            denied = await pending
            assert denied.status_code == 401
            assert "evidence" not in denied.text
            monkeypatch.setattr(repository, "outcome_record", original)
            await sign_in(client)
            assert (await client.get(f"/api/alerts/records/{ticket['id']}")).status_code == 200

    asyncio.run(run())


def test_empty_limited_outcome_page_can_have_next_without_inventing_legacy_correlations(peer):
    from datetime import timedelta

    from sqlalchemy import insert

    from app.operations.records import new_id

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            clock = ManualClock()
            app.state.operations.alerts.clock = clock
            await sign_in(client)
            ticket, event = await opened(app, client)
            clock.advance(60)
            async with app.state.operations.database.transaction() as session:
                row = (
                    await session.execute(select(alert_events).where(alert_events.c.id == event["id"]))
                ).first()
                for index in range(20):
                    await session.execute(
                        insert(alert_events).values(
                            id=new_id(),
                            portal=row.portal,
                            actor=row.actor,
                            actor_key=row.actor_key,
                            probe="portal",
                            revision=index + 2,
                            evaluated_at=row.evaluated_at + timedelta(seconds=index + 1),
                            payload='{"legacy":"synthetic-count-fixture"}',
                        )
                    )
            first = await client.get("/api/alerts/records?start=0")
            assert first.status_code == 200
            assert first.json()["records"] == [] and first.json()["limited"] is True
            assert first.json()["next_start"] == 20
            second = await client.get("/api/alerts/records?start=20")
            assert [record["id"] for record in second.json()["records"]] == [ticket["id"]]
            assert second.json()["next_start"] == -1 and second.json()["limited"] is False

    asyncio.run(run())


def test_upgrade0017_preserves_legacy_payload_and_drops_diagnostics_then_refuses_correlation_loss(
    tmp_path, monkeypatch
):
    from sqlalchemy import insert, inspect

    from app.storage.database import Database
    from app.storage.location import DatabaseLocation
    from app.storage.migrations import SchemaMigrator
    from tests.operations_support import PORTAL

    class Previous(SchemaMigrator):
        @property
        def head(self):
            return "0017_private_incidents"

        def upgrade(self, connection, target="head"):
            super().upgrade(connection, self.head)

    async def run():
        location = DatabaseLocation.sqlite_file(tmp_path / "legacy-outcomes.sqlite3")
        previous = Database(location, migrator=Previous())
        assert await previous.open()
        columns = [
            column for column in alert_events.c if column.name not in ("preview_id", "preview_payload")
        ]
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
                    payload='{"legacy":"synthetic-payload-preservation"}',
                )
            )
            before = (await session.execute(select(*columns))).all()
        await previous.close()
        upgraded = Database(location)
        assert await upgraded.open()
        async with upgraded.transaction() as session:
            assert (await session.execute(select(*columns))).all() == before
            row = (await session.execute(select(alert_events))).first()
            assert row.preview_id is None and row.preview_payload is None
            await session.execute(
                update(alert_events).values(
                    preview_id="d" * 32, preview_payload='{"synthetic":"duty-marker"}'
                )
            )
        async with upgraded._engine.begin() as connection:
            indexes = await connection.run_sync(lambda sync: inspect(sync).get_indexes("alert_events"))
            assert any(index["name"] == "uq_alert_events_preview_id" and index["unique"] for index in indexes)
            with pytest.raises(RuntimeError, match="outcome correlations"):
                await connection.run_sync(
                    lambda sync: SchemaMigrator().downgrade(sync, "0017_private_incidents")
                )
            names = await connection.run_sync(
                lambda sync: {column["name"] for column in inspect(sync).get_columns("alert_events")}
            )
            assert {"preview_id", "preview_payload"} <= names
        # The refused downgrade drops the 0033 approvals table, the 0032 webhook-secret column and the diagnostics-only 0031 snapshots first,
        # then the guard refuses: the revision stops at 0030, data intact (same
        # convention as test_downgrade_drops_diagnostics_then_refuses_older_duties).
        # Read the revision on the raw connection: status() would mark the
        # below-head database not-ready and block the data checks below.
        async with upgraded._engine.begin() as connection:
            assert await connection.run_sync(SchemaMigrator.current) == "0030_alert_quiet_hours_notifications"
        async with upgraded.transaction() as session:
            assert (await session.execute(select(*columns))).all() == before
        await upgraded.close()

    asyncio.run(run())


@pytest.mark.parametrize("field,value", [("alert_id", "f" * 32), ("inbox", False)])
def test_contradictory_saved_result_is_unknown_even_when_proposal_reference_matches(field, value, peer):
    import json

    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, event = await opened(app, client)
            changed = {**event, field: value}
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_events)
                    .where(alert_events.c.id == event["id"])
                    .values(payload=json.dumps(changed))
                )
            response = await client.get(f"/api/alerts/records/{ticket['id']}")
            assert response.status_code == 409
            page = await client.get("/api/alerts/records")
            assert page.json()["limited"] is True and page.json()["records"] == []

    asyncio.run(run())


def test_outcome_downgrade_offline_refuses_before_obtaining_a_bind(monkeypatch):
    from importlib import import_module
    from types import SimpleNamespace

    migration = import_module("migrations.versions.0018_alert_outcome_recovery")
    monkeypatch.setattr(migration.op, "get_context", lambda: SimpleNamespace(as_sql=True))
    monkeypatch.setattr(migration.op, "get_bind", lambda: pytest.fail("Offline downgrade reached a bind."))
    with pytest.raises(RuntimeError, match="online downgrade"):
        migration.downgrade()


def test_legacy_or_corrupt_correlation_is_limited_and_never_invented_as_applied(peer):
    async def run():
        async with console(worker_enabled=False) as app, browser(app) as client:
            app.state.operations.alerts.clock = ManualClock()
            await sign_in(client)
            ticket, event = await opened(app, client)
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_events)
                    .where(alert_events.c.id == event["id"])
                    .values(preview_id=None, preview_payload=None)
                )
            page = await client.get("/api/alerts/records")
            assert page.status_code == 200
            assert page.json()["records"] == [] and page.json()["limited"] is True
            assert (await client.get(f"/api/alerts/records/{ticket['id']}")).status_code == 404
            async with app.state.operations.database.transaction() as session:
                await session.execute(
                    update(alert_events)
                    .where(alert_events.c.id == event["id"])
                    .values(preview_id=ticket["id"], preview_payload='{"raw":"synthetic-private-marker"}')
                )
            page = await client.get("/api/alerts/records")
            assert page.json()["records"] == [] and page.json()["limited"] is True
            refused = await client.get(f"/api/alerts/records/{ticket['id']}")
            assert refused.status_code == 409 and "synthetic-private-marker" not in refused.text

    asyncio.run(run())
