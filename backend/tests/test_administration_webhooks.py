"""Administration webhooks and licensing summary through the real routes.

Webhooks are durable Console-side definitions: creation records only whether a
secret was supplied, a test records the payload that would be sent without
sending anything, and records are isolated per operator. Licensing is read-only
from the latest saved inventory run; with no saved run every count stays absent.
"""

import asyncio
from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from app.inventory.models import CatalogResult, InventoryReport, InventoryResource, Observation
from app.inventory.snapshots import SnapshotService
from app.operations.records import Actor
from tests.operations_support import browser, console, post, route_outbound, sign_in

HOOK = {
    "name": "Synthetic alerts hook",
    "url": "https://hooks.example.test/console/alerts",
    "events": ["alert.raised", "certificate.expiring"],
    "secret": "synthetic-signing-secret",
}


def license_report(actor: Actor) -> InventoryReport:
    observed = Observation(
        source="portaladmin/license", checked_at=datetime.now(UTC), message="Synthetic license read."
    )
    return InventoryReport(
        actor=actor.username,
        portal_url=actor.portal,
        checked_at=datetime.now(UTC),
        duration_ms=0,
        resources=[
            InventoryResource(
                key="Portal:licenses:summary",
                category="licenses",
                name="License summary",
                target="Portal",
                facts={
                    "Current registered members": "12",
                    "Maximum registered members": "50",
                    "License version": "11.4",
                },
                observations=[observed],
            ),
            InventoryResource(
                key="Portal:licenses:userTypes:creatorUT",
                category="licenses",
                name="creatorUT",
                target="Portal",
                facts={"Entitlement ID": "creatorUT", "Current registered members": "5"},
                observations=[observed],
            ),
        ],
        catalogs=[
            CatalogResult(category="licenses", target="Portal", complete=True, count=1, observation=observed)
        ],
        limited=False,
        request_count=2,
        scope="Synthetic storage fixture",
        limitations=[],
    )


@pytest.fixture
def portal(monkeypatch):
    from tests.operations_support import FakePortal

    fake = FakePortal()
    route_outbound(monkeypatch, fake)
    return fake


def test_webhook_lifecycle_is_owner_scoped_and_never_sends(portal):
    async def run():
        async with console() as app, browser(app) as alice, browser(app) as bob:
            assert (await alice.get("/api/webhooks")).status_code == 403
            await sign_in(alice)
            await sign_in(bob, "bob")
            created = await post(alice, "/api/webhooks", HOOK)
            assert created.status_code == 201
            hook = created.json()
            assert len(hook["id"]) == 32 and hook["name"] == HOOK["name"]
            assert hook["url"] == HOOK["url"] and hook["events"] == HOOK["events"]
            assert hook["has_secret"] is True and hook["active"] is True
            assert "synthetic-signing-secret" not in created.text
            assert "secret_digest" not in created.text
            listed = (await alice.get("/api/webhooks")).json()
            assert listed["total"] == 1 and listed["webhooks"][0]["id"] == hook["id"]
            assert (await bob.get("/api/webhooks")).json()["total"] == 0
            assert (await bob.get(f"/api/webhooks/{hook['id']}")).status_code == 404
            assert (await alice.get(f"/api/webhooks/{hook['id']}")).status_code == 200
            assert (await alice.get("/api/webhooks/not-a-record")).status_code == 404

            tested = await post(alice, f"/api/webhooks/{hook['id']}/test", {"event": "alert.raised"})
            assert tested.status_code == 200
            delivery = tested.json()["delivery"]
            assert delivery["status"] == "dry_run_not_sent"
            assert delivery["payload"]["event"] == "alert.raised"
            assert delivery["payload"]["webhook_id"] == hook["id"]
            assert "secret" not in tested.text
            deliveries = (await alice.get(f"/api/webhooks/{hook['id']}/deliveries")).json()
            assert len(deliveries) == 1 and deliveries[0]["id"] == delivery["id"]

            assert (await alice.delete(f"/api/webhooks/{hook['id']}")).status_code == 403
            from tests.operations_support import csrf, mutation

            response = await alice.request(
                "DELETE", f"/api/webhooks/{hook['id']}", headers=mutation(await csrf(alice))
            )
            assert response.status_code == 204
            assert (await alice.get(f"/api/webhooks/{hook['id']}")).status_code == 404
            assert (await alice.get(f"/api/webhooks/{hook['id']}/deliveries")).status_code == 404
            # Nothing was ever sent to the webhook URL or to Portal beyond sign-in.
            assert all("hooks.example.test" not in str(request.url) for request in portal.calls)
            assert portal.reads() == []

    asyncio.run(run())


def test_webhook_secret_is_never_stored_only_its_presence(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            created = await post(client, "/api/webhooks", HOOK)
            assert created.status_code == 201
            hook_id = created.json()["id"]
            from sqlalchemy import inspect

            from app.storage.schema import webhooks

            async with app.state.operations.database.transaction() as session:
                row = (await session.execute(select(webhooks).where(webhooks.c.id == hook_id))).first()
            assert row.has_secret is True
            assert HOOK["secret"] not in str(row)
            async with app.state.operations.database._engine.begin() as connection:
                columns = await connection.run_sync(
                    lambda sync: {column["name"] for column in inspect(sync).get_columns("webhooks")}
                )
            assert "secret_digest" not in columns and "has_secret" in columns
            plain = await post(
                client, "/api/webhooks", {key: value for key, value in HOOK.items() if key != "secret"}
            )
            assert plain.status_code == 201
            plain_id = plain.json()["id"]
            async with app.state.operations.database.transaction() as session:
                plain_row = (await session.execute(select(webhooks).where(webhooks.c.id == plain_id))).first()
            assert plain_row.has_secret is False

    asyncio.run(run())


def test_webhook_validation_rejects_unsafe_targets_and_events(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            for bad in (
                {**HOOK, "url": "http://hooks.example.test/plain"},
                {**HOOK, "url": "https://user:pass@hooks.example.test/x"},
                {**HOOK, "url": "https://hooks.example.test/x?token=abc"},
                {**HOOK, "url": "https://hooks.example.test"},
                {**HOOK, "events": ["alert.raised", "alert.raised"]},
                {**HOOK, "events": ["portal.exploded"]},
                {**HOOK, "events": []},
                {**HOOK, "name": "  "},
                {**HOOK, "unexpected": True},
            ):
                response = await post(client, "/api/webhooks", bad)
                assert response.status_code == 422, bad
            assert (await client.get("/api/webhooks")).json()["total"] == 0

    asyncio.run(run())


def test_webhook_test_requires_csrf_and_a_known_event(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            created = await post(client, "/api/webhooks", HOOK)
            hook_id = created.json()["id"]
            no_csrf = await client.post(f"/api/webhooks/{hook_id}/test", json={"event": "alert.raised"})
            assert no_csrf.status_code == 403
            bad_event = await post(client, f"/api/webhooks/{hook_id}/test", {"event": "nope"})
            assert bad_event.status_code == 422
            extra_field = await post(
                client, f"/api/webhooks/{hook_id}/test", {"event": "alert.raised", "extra": 1}
            )
            assert extra_field.status_code == 422
            unknown = await post(client, "/api/webhooks/" + "0" * 32 + "/test", {"event": "alert.raised"})
            assert unknown.status_code == 404
            assert (await client.get(f"/api/webhooks/{hook_id}/deliveries")).json() == []

    asyncio.run(run())


def test_licensing_is_not_collected_without_a_saved_inventory_run(portal):
    async def run():
        async with console() as app, browser(app) as client:
            assert (await client.get("/api/administration/licensing")).status_code == 403
            await sign_in(client)
            body = (await client.get("/api/administration/licensing")).json()
            assert body["status"] == "not_collected"
            assert body["checked_at"] is None and body["summary"] == {} and body["entitlements"] == []
            assert not any("12" in note for note in body["notes"])

    asyncio.run(run())


def test_licensing_reports_saved_inventory_facts_and_stays_private(portal):
    async def run():
        async with console() as app, browser(app) as alice, browser(app) as bob:
            await sign_in(alice)
            await sign_in(bob, "bob")
            actor = Actor.of("https://example.test/portal", "alice")
            await SnapshotService(app.state.operations.database).save(actor, license_report(actor))
            body = (await alice.get("/api/administration/licensing")).json()
            assert body["status"] == "collected" and body["complete"] is True
            assert body["summary"]["Current registered members"] == "12"
            assert body["summary"]["License version"] == "11.4"
            assert [item["name"] for item in body["entitlements"]] == ["creatorUT"]
            assert (await bob.get("/api/administration/licensing")).json()["status"] == "not_collected"

    asyncio.run(run())


def test_migration_head_is_0032_and_tables_exist(monkeypatch):
    from tests.operations_support import FakePortal

    route_outbound(monkeypatch, FakePortal())

    async def run():
        async with console() as app:
            database = app.state.operations.database
            assert (await database.status()).schema_version == "0032_webhook_secret_not_stored"
            from sqlalchemy import inspect

            async with database._engine.begin() as connection:
                tables = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            assert {"webhooks", "webhook_deliveries"} <= set(tables)

    asyncio.run(run())
