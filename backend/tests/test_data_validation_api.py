"""Actual routes, sessions, traces and storage for Data Store validation against synthetic peers."""

import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import update

from app.auth.limiter import LoginRateLimiter
from app.auth.store import SessionStore
from app.clients.portal_auth import PortalAuthClient
from app.inventory.client import InventoryClient
from app.inventory.data_validation_models import DataValidationPreview, DataValidationStatus
from app.main import create_app
from app.operations.runtime import operations_runtime
from app.storage.location import DatabaseLocation
from app.storage.schema import data_validation_actions as actions
from tests.data_validation_support import (
    ITEMS,
    MACHINE,
    MESSAGE,
    ROOTS,
    Held,
    ValidationPeer,
    configured,
    private_free,
)
from tests.operations_support import (
    ManualClock,
    browser,
    csrf,
    mutation,
    persisted_text,
    post,
    route_outbound,
    sign_in,
    sign_out,
)

BASE = "/api/inventory/data-validation"
FACTS = {
    None: {"acknowledgement": "acknowledged", "association": "not_applicable"},
    "relational": {
        "acknowledgement": "acknowledged",
        "association": "machine_listed",
        "role": "PRIMARY",
        "machine_status": "Started",
        "machine_health": "Healthy",
        "store_health": "HealthyWithWarning",
    },
    "graph": {
        "acknowledgement": "acknowledged",
        "association": "machine_listed",
        "role": "CLUSTER_MEMBER",
        "machine_status": "Started",
        "machine_health": "Healthy",
        "store_health": "HealthyWithWarning",
    },
    "tile_cache": {
        "acknowledgement": "not_reported",
        "association": "reported_unavailable",
        "store_health": "Unhealthy",
    },
    "spatiotemporal": {
        "acknowledgement": "not_reported",
        "association": "node_listed",
        "store_health": "Healthy",
        "cluster_status": "GREEN",
    },
}
FACTS["object"] = FACTS["graph"]
# Representative common-shape inputs only: graph uses primary semantics, object a cluster member.
FACTS["graph"] = {**FACTS["graph"], "role": "PRIMARY"}


@asynccontextmanager
async def console(monkeypatch, path, settings=None):
    clock = ManualClock()
    peer = ValidationPeer(clock)
    current = settings or configured(users=("alice", "bob"))

    @asynccontextmanager
    async def timed_runtime(*args, **kwargs):
        async with operations_runtime(
            *args, **kwargs, clock=clock, location=DatabaseLocation.sqlite_file(path)
        ) as operations:
            yield operations

    # Only leaf clocks, storage location and outbound transport are synthetic.
    monkeypatch.setattr("app.main.operations_runtime", timed_runtime)
    monkeypatch.setattr(
        "app.main.PortalAuthClient",
        lambda http, portal, origin: PortalAuthClient(http, portal, origin, lambda: clock.now().timestamp()),
    )
    monkeypatch.setattr(
        "app.main.SessionStore", lambda: SessionStore(clock.monotonic, lambda: clock.now().timestamp())
    )
    monkeypatch.setattr("app.main.LoginRateLimiter", lambda: LoginRateLimiter(clock.monotonic))
    route_outbound(monkeypatch, peer)
    app = create_app(current)
    async with app.router.lifespan_context(app):
        yield SimpleNamespace(app=app, peer=peer, clock=clock, settings=current)


def request(selector: str | None) -> dict:
    kind = selector
    return {
        "operation": "validate_all" if kind is None else "machine",
        "source": "hosting",
        "selector": None if kind is None else kind.replace("_", "-"),
    }


def native_path(kind: str | None) -> str:
    if kind is None:
        return "/server/admin/data/validateAllDataItems"
    return f"/server/admin/data/items/{ROOTS[kind]}/{ITEMS[kind]}/machines/{MACHINE}/validate"


async def previewed(client, kind=None) -> DataValidationPreview:
    response = await post(client, BASE + "/previews", request(kind))
    assert response.status_code == 201 and response.headers["cache-control"] == "no-store", response.text
    return DataValidationPreview.model_validate_json(response.content)


@pytest.mark.parametrize("kind", [None, "relational", "tile_cache", "spatiotemporal", "graph", "object"])
def test_preview_apply_and_saved_status_for_both_operations_and_every_declared_kind(
    monkeypatch, isolated_operation_storage, kind
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            env.peer.calls.clear()
            options = await client.get(BASE + "/options")
            assert options.status_code == 200 and options.json()["enabled"] and not env.peer.calls
            assert {item["kind"] for item in options.json()["machines"]} == set(ITEMS)
            preview = await previewed(client, kind)
            assert (
                preview.single_attempt
                and not preview.automatic_retry
                and preview.request_timeout_seconds == 60
            )
            assert not env.peer.posts
            applied = await post(client, f"{BASE}/{preview.id}/apply", {})
            assert applied.status_code == 200, applied.text
            status = DataValidationStatus.model_validate_json(applied.content)
            assert (status.state, status.outcome, status.send_fence, status.http_status) == (
                "settled",
                "response_admitted",
                "passed",
                200,
            )
            assert status.facts.model_dump(exclude_none=True) == FACTS[kind]
            assert status.preview_trace and status.apply_trace == applied.headers["x-console-trace-id"]
            assert env.peer.validation_posts() == [native_path(kind)]
            trace = (await client.get("/api/traces/" + status.apply_trace)).json()
            assert trace["trace"]["operation"] == "inventory.data_validation_apply"
            [step] = [
                step for step in trace["steps"] if step["method"] == "POST" and "/data/" in step["endpoint"]
            ]
            assert step["retries"] == 0 and step["status"] == "ok"
            env.peer.calls.clear()
            saved = await client.get(f"{BASE}/{preview.id}")
            history = await client.get(BASE)
            assert saved.json() == applied.json() and history.json()["actions"][0] == applied.json()
            assert not env.peer.calls and "x-console-trace-id" not in saved.headers
            private_free(
                options.text
                + applied.text
                + saved.text
                + history.text
                + str(trace)
                + persisted_text(isolated_operation_storage)
            )
            assert MESSAGE not in applied.text

    asyncio.run(run())


def test_disabled_ungranted_malformed_and_unauthenticated_requests_never_contact_native(
    monkeypatch, isolated_operation_storage
):
    async def run():
        disabled = configured(data_validation_enabled=False)
        async with (
            console(monkeypatch, isolated_operation_storage, disabled) as env,
            browser(env.app) as client,
        ):
            await sign_in(client)
            env.peer.calls.clear()
            assert (await client.get(BASE + "/options")).json() == {
                "enabled": False,
                "servers": [],
                "machines": [],
            }
            response = await post(client, BASE + "/previews", request(None))
            assert response.status_code == 403 and response.json()["code"] == "DATA_VALIDATION_DISABLED"
            env.settings.data_validation_enabled = True
            checks = [
                (
                    await post(client, BASE + "/previews", {**request("relational"), "selector": "unknown"}),
                    403,
                ),
                (await post(client, BASE + "/previews", {**request(None), "selector": "relational"}), 422),
                (await post(client, BASE + "/previews", {**request(None), "path": "/x"}), 422),
                (await post(client, BASE + "/previews?force=1", request(None)), 422),
                (await client.post(BASE + "/previews", json=request(None), headers=mutation(None)), 403),
                (
                    await client.post(
                        BASE + "/previews",
                        json=request(None),
                        headers={**mutation(await csrf(client)), "Origin": "https://other.example"},
                    ),
                    403,
                ),
            ]
            for response, expected in checks:
                assert response.status_code == expected, response.text
            env.settings.data_validation_grants = [
                grant for grant in env.settings.data_validation_grants if grant.username != "alice"
            ]
            response = await post(client, BASE + "/previews", request(None))
            assert response.status_code == 403 and response.json()["code"] == "DATA_VALIDATION_NOT_AUTHORIZED"
            assert not env.peer.calls and not env.peer.posts
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as anonymous:
            env.peer.calls.clear()
            assert (await anonymous.get(BASE + "/options")).status_code == 403
            assert (
                await anonymous.post(BASE + "/previews", json=request(None), headers=mutation(None))
            ).status_code == 403
            assert not env.peer.calls

    asyncio.run(run())


def test_one_post_per_endpoint_across_double_clicks_actors_and_re_registration(
    monkeypatch, isolated_operation_storage
):
    async def run():
        async with (
            console(monkeypatch, isolated_operation_storage) as env,
            browser(env.app) as alice,
            browser(env.app) as bob,
        ):
            await sign_in(alice)
            await sign_in(bob, "bob")
            first = await previewed(alice)
            held = Held()
            env.peer.on_post = held
            running = asyncio.create_task(post(alice, f"{BASE}/{first.id}/apply", {}))
            await asyncio.wait_for(held.arrived.wait(), 5)
            again = await post(alice, f"{BASE}/{first.id}/apply", {})
            assert again.status_code == 409 and again.json()["code"] == "DATA_VALIDATION_PREVIEW_USED"
            # The Server re-registered: a new witness, the same configured endpoint.
            env.peer.servers = [{**env.peer.servers[0], "id": "re-registered"}]
            other = await previewed(bob)
            busy = await post(bob, f"{BASE}/{other.id}/apply", {})
            assert busy.status_code == 409 and busy.json()["code"] == "DATA_VALIDATION_TARGET_BUSY"
            assert (await bob.get(f"{BASE}/{other.id}")).json()["state"] == "preview"
            held.release.set()
            assert (await running).status_code == 200
            recent = await post(bob, f"{BASE}/{other.id}/apply", {})
            assert recent.status_code == 409 and recent.json()["code"] == "DATA_VALIDATION_TARGET_RECENT"
            env.clock.advance(61)
            env.peer.on_post = None
            done = await post(bob, f"{BASE}/{other.id}/apply", {})
            assert done.status_code == 200 and done.json()["outcome"] == "response_admitted", done.text
            assert len(env.peer.posts) == 2

    asyncio.run(run())


def test_session_grant_and_witness_drift_never_send_and_never_restore_consent(
    monkeypatch, isolated_operation_storage
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            original = await previewed(client, "relational")
            await sign_out(client)
            await sign_in(client)
            foreign_session = await post(client, f"{BASE}/{original.id}/apply", {})
            assert foreign_session.status_code == 404
            preview = await previewed(client, "relational")
            grants = env.settings.data_validation_grants
            env.settings.data_validation_grants = []
            refused = await post(client, f"{BASE}/{preview.id}/apply", {})
            assert (
                refused.status_code == 403
                and (await client.get(f"{BASE}/{preview.id}")).json()["state"] == "preview"
            )
            env.settings.data_validation_grants = grants
            env.peer.items["enterpriseDatabases"][0]["id"] = "replaced-item"
            drifted = await post(client, f"{BASE}/{preview.id}/apply", {})
            assert (
                drifted.status_code == 409
                and drifted.json()["code"] == "DATA_VALIDATION_CONFIGURATION_CHANGED"
            )
            saved = (await client.get(f"{BASE}/{preview.id}")).json()
            assert (saved["state"], saved["progress"], saved["abandon_reason"]) == (
                "abandoned",
                "no_intent_recorded",
                "configuration_changed",
            )
            again = await post(client, f"{BASE}/{preview.id}/apply", {})
            assert again.status_code == 409 and again.json()["code"] == "DATA_VALIDATION_PREVIEW_USED"
            assert not env.peer.posts

    asyncio.run(run())


def test_a_custom_administrative_role_refuses_preview_and_a_role_change_before_apply_never_sends(
    monkeypatch, isolated_operation_storage
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            env.peer.role_ids["alice"] = "custom-admin-role"
            custom = await post(client, BASE + "/previews", request("relational"))
            assert custom.status_code == 403, custom.text
            assert custom.json()["code"] == "DATA_VALIDATION_NATIVE_AUTHORITY_UNVERIFIED"
            del env.peer.role_ids["alice"]
            preview = await previewed(client, "relational")
            env.peer.role_ids["alice"] = "custom-admin-role"
            refused = await post(client, f"{BASE}/{preview.id}/apply", {})
            assert refused.status_code == 403, refused.text
            saved = (await client.get(f"{BASE}/{preview.id}")).json()
            assert (saved["state"], saved["abandon_reason"], saved["intent_at"]) == (
                "abandoned",
                "admission_refused",
                None,
            )
            assert not env.peer.posts

    asyncio.run(run())


def test_sign_out_after_send_withholds_the_response_and_records_unknown(
    monkeypatch, isolated_operation_storage
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            preview = await previewed(client, "relational")
            held = Held()
            env.peer.on_post = held
            running = asyncio.create_task(post(client, f"{BASE}/{preview.id}/apply", {}))
            await asyncio.wait_for(held.arrived.wait(), 5)
            await sign_out(client)
            held.release.set()
            withheld = await running
            assert withheld.status_code == 401, withheld.text
            await sign_in(client)
            saved = (await client.get(f"{BASE}/{preview.id}")).json()
            assert (saved["outcome"], saved["unknown_reason"], saved["send_fence"], saved["facts"]) == (
                "unknown",
                "response_withheld",
                "passed",
                None,
            )
            private_free(withheld.text + str(saved) + persisted_text(isolated_operation_storage))

    asyncio.run(run())


async def slow(request):
    await asyncio.sleep(3)
    return httpx.Response(200, json={"status": "success"})


@pytest.mark.parametrize(
    "respond,expected",
    [
        (slow, ("unknown", "timeout", None)),
        (
            lambda request: httpx.Response(403, json={"error": {"code": 403, "message": MESSAGE}}),
            ("refused", None, None),
        ),
        (
            lambda request: httpx.Response(200, json={"status": "error", "code": 500, "messages": [MESSAGE]}),
            ("native_error", None, 500),
        ),
        (
            lambda request: httpx.Response(302, headers={"Location": "https://attacker.test/"}),
            ("unknown", "http_response", None),
        ),
        (
            lambda request: httpx.Response(200, content=b"<html>" + MESSAGE.encode()),
            ("unknown", "invalid_response", None),
        ),
    ],
)
def test_native_failures_record_response_evidence_once_without_retry(
    monkeypatch, isolated_operation_storage, respond, expected
):
    async def run():
        monkeypatch.setattr(InventoryClient, "VALIDATION_DEADLINE_SECONDS", 0.5)
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            preview = await previewed(client)
            env.peer.respond = respond
            applied = await post(client, f"{BASE}/{preview.id}/apply", {})
            assert applied.status_code == 200, applied.text
            body = applied.json()
            assert (body["outcome"], body["unknown_reason"], body["native_code"]) == expected
            assert body["send_fence"] == "passed" and body["facts"] is None
            assert len(env.peer.posts) == 1 and not any(
                "attacker" in str(call.url) for call in env.peer.calls
            )
            trace_response = await client.get("/api/traces/" + body["apply_trace"])
            assert trace_response.status_code == 200
            trace = trace_response.json()
            [step] = [step for step in trace["steps"] if "/data/" in step["endpoint"]]
            assert step["retries"] == 0
            assert "Do not repeat" in step["recovery"] and "saved" in step["recovery"]
            private_free(applied.text + trace_response.text + persisted_text(isolated_operation_storage))

    asyncio.run(run())


def test_saved_status_is_owner_private_and_survives_disable_without_native_contact(
    monkeypatch, isolated_operation_storage
):
    async def run():
        async with (
            console(monkeypatch, isolated_operation_storage) as env,
            browser(env.app) as alice,
            browser(env.app) as bob,
        ):
            await sign_in(alice)
            await sign_in(bob, "bob")
            preview = await previewed(alice, "graph")
            assert (preview.source_label, preview.selector_label) == ("Hosting Server", "graph store")
            applied = await post(alice, f"{BASE}/{preview.id}/apply", {})
            assert (applied.json()["source_label"], applied.json()["selector_label"]) == (
                "Hosting Server",
                "graph store",
            )
            # Renaming or retyping configuration never relabels recorded consent or evidence.
            env.settings.inventory_targets = [
                target.model_copy(update={"label": "Renamed"}) for target in env.settings.inventory_targets
            ]
            env.settings.data_validation_machines = [
                machine.model_copy(update={"label": "Renamed", "kind": "object"})
                for machine in env.settings.data_validation_machines
            ]
            env.settings.data_validation_enabled = False
            env.peer.calls.clear()
            assert (await alice.get(f"{BASE}/{preview.id}")).json() == applied.json()
            env.settings.data_validation_machines = []
            assert (await bob.get(f"{BASE}/{preview.id}")).status_code == 404
            assert (await bob.get(BASE)).json() == {"actions": []}
            assert not env.peer.calls

    asyncio.run(run())


def test_a_corrupt_saved_record_fails_closed_without_native_contact(monkeypatch, isolated_operation_storage):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            preview = await previewed(client, "relational")
            applied = await post(client, f"{BASE}/{preview.id}/apply", {})
            assert applied.status_code == 200
            async with env.app.state.operations.database.transaction() as session:
                await session.execute(
                    update(actions)
                    .where(actions.c.id == preview.id)
                    .values(
                        facts='{"acknowledgement":"not_reported","association":"node_listed","cluster_status":"GREEN"}'
                    )
                )
            env.peer.calls.clear()
            for path in (f"{BASE}/{preview.id}", BASE):
                response = await client.get(path)
                assert response.status_code == 503 and response.json()["code"] == "STORAGE_UNAVAILABLE"
                private_free(response.text)
            assert not env.peer.calls and len(env.peer.posts) == 1

    asyncio.run(run())


def test_read_only_inventory_collection_never_sends_a_data_store_post(
    monkeypatch, isolated_operation_storage
):
    async def run():
        async with console(monkeypatch, isolated_operation_storage) as env, browser(env.app) as client:
            await sign_in(client)
            env.peer.calls.clear()
            await client.get("/api/inventory")
            assert env.peer.calls  # The collection did read native sources.
            assert not env.peer.posts
            assert not [
                call
                for call in env.peer.calls
                if call.method == "POST" and call.url.path.startswith("/server/admin/data/")
            ]

    asyncio.run(run())
