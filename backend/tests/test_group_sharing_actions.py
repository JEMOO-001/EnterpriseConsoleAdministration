"""Real SessionStore/ASGI/migrated SQLite with one synthetic fixed owner POST; no replay.

The synthetic Portal answers the documented share/unshare receipts and flips the
observed group list on success, so the live recheck is exercised end to end.
"""

import asyncio
from urllib.parse import parse_qs

import httpx
import pytest
from sqlalchemy import func, select

from app.operations.catalog import Operation
from app.storage.schema import group_sharing_actions as actions
from app.storage.schema import group_sharing_item_fences as fences
from app.storage.schema import group_sharing_previews as previews
from tests.operations_support import browser, csrf, mutation, ok, post, sign_in
from tests.test_group_sharing_previews import (
    BODY,
    GROUP,
    ITEM,
    PREFIX,
    SharingPeer,
    app_scope,
    grants,
)

SHARE = f"sharing/rest/content/users/alice/items/{ITEM}/share"
UNSHARE = f"sharing/rest/content/users/alice/items/{ITEM}/unshare"
GROUPS = f"sharing/rest/content/items/{ITEM}/groups"


class ActionPeer(SharingPeer):
    """SharingPeer with a stateful group list and the fixed owner POST receipts."""

    def __init__(self):
        super().__init__()
        self.shared = False
        self.refuse_group = False
        self.fail_share: str | None = None

    def default(self, request):
        path = self.path(request)
        if path == SHARE and request.method == "POST":
            form = parse_qs(request.content.decode())
            assert form["everyone"] == ["false"] and form["org"] == ["false"]
            assert form["groups"] == [GROUP] and form["confirmItemControl"] == ["false"]
            assert form["f"] == ["json"] and form.get("token")
            if self.fail_share == "http":
                return httpx.Response(503, json={"error": {"code": 500}})
            if self.fail_share == "invalid":
                return ok({"notSharedWith": [], "itemId": "c" * 32})
            if self.refuse_group:
                return ok({"notSharedWith": [GROUP], "itemId": ITEM})
            self.shared = True
            return ok({"notSharedWith": [], "itemId": ITEM})
        if path == UNSHARE and request.method == "POST":
            form = parse_qs(request.content.decode())
            assert form["groups"] == [GROUP]
            assert form["f"] == ["json"] and form.get("token")
            if self.refuse_group:
                return ok({"notUnsharedFrom": [GROUP], "itemId": ITEM})
            self.shared = False
            return ok({"notUnsharedFrom": [], "itemId": ITEM})
        if path == GROUPS:
            member = [{"id": GROUP, "title": "Planning"}] if self.shared else []
            return ok({"admin": [], "member": member, "other": []})
        return super().default(request)

    def posts(self, path: str) -> list[httpx.Request]:
        return [request for request in self.calls if self.path(request) == path and request.method == "POST"]


@pytest.fixture
def peer(monkeypatch):
    from tests.operations_support import route_outbound

    result = ActionPeer()
    route_outbound(monkeypatch, result)
    return result


async def preview_id(client) -> str:
    response = await post(client, PREFIX + "/previews", BODY)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def apply(client, identifier: str, body: dict | None = None) -> httpx.Response:
    return await post(client, PREFIX + f"/requests/{identifier}/apply", body)


async def counts(app):
    async with app.state.operations.database.transaction() as session:
        return (
            await session.scalar(select(func.count()).select_from(previews)),
            await session.scalar(select(func.count()).select_from(actions)),
            await session.scalar(select(func.count()).select_from(fences)),
        )


def test_apply_share_sends_one_fixed_post_receipt_and_verified_recheck(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "accepted" and body["recheck"] == "verified"
            assert body["recheck_checked_at"] is not None
            assert body["request"]["state"] == "receipt_observed"
            assert body["request"]["native_receipt"] == "accepted"
            assert body["request"]["apply_available"] is False
            assert body["request"]["confirmation_consumed"] is True
            assert len(peer.posts(SHARE)) == 1 and peer.posts(UNSHARE) == []
            assert peer.shared is True
            assert await counts(app) == (0, 2, 1)
            trace = (await client.get("/api/traces/" + response.headers["x-console-trace-id"])).json()
            assert trace["trace"]["operation"] == Operation.GROUP_SHARING_APPLY
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "receipt_observed" and saved["native_receipt"] == "accepted"
            # A consumed request cannot be applied again; no second native POST is sent.
            again = await apply(client, identifier, {"confirmed": True})
            assert again.status_code == 409
            assert len(peer.posts(SHARE)) == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "body",
    [{}, {"confirmed": False}, {"confirmed": "true"}, {"confirmed": True, "operation": "share"}],
)
def test_apply_requires_literal_confirmation_and_sends_nothing(peer, body):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            response = await apply(client, identifier, body)
            assert response.status_code == 422, response.text
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "preview" and saved["apply_available"] is True
            assert await counts(app) == (1, 0, 0)

    asyncio.run(run())


def test_apply_without_a_json_body_is_rejected_without_a_native_post(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            response = await apply(client, identifier, None)
            assert response.status_code == 415, response.text
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "preview" and saved["apply_available"] is True
            assert await counts(app) == (1, 0, 0)

    asyncio.run(run())


def test_apply_refuses_after_policy_change_without_a_native_post(peer):
    async def run():
        async with app_scope() as (app, config, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            config.group_sharing_grants = grants("share")
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_CONFIGURATION_CHANGED"
            assert peer.posts(SHARE) == [] and await counts(app) == (1, 0, 0)

    asyncio.run(run())


def test_apply_native_refusal_settles_refused_without_recheck_or_retry(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.refuse_group = True
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "refused" and body["recheck"] == "not_attempted"
            assert body["recheck_checked_at"] is None
            assert body["request"]["native_receipt"] == "refused"
            assert len(peer.posts(SHARE)) == 1 and peer.shared is False
            assert await counts(app) == (0, 2, 1)

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["http", "invalid"])
def test_apply_native_failure_settles_unknown_without_retry(peer, failure):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.fail_share = failure
            peer.calls.clear()
            response = await apply(client, identifier, {"confirmed": True})
            assert response.status_code == 200, response.text
            body = response.json()
            assert body["native_receipt"] == "unknown" and body["recheck"] == "not_attempted"
            assert body["request"]["native_receipt"] == "unknown"
            assert len(peer.posts(SHARE)) == 1
            assert await counts(app) == (0, 2, 1)

    asyncio.run(run())


def test_apply_unknown_or_anonymous_sends_nothing(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            peer.calls.clear()
            unknown = "d" * 32
            response = await apply(client, unknown, {"confirmed": True})
            assert response.status_code == 404
            assert peer.posts(SHARE) == []
            assert (await client.get(PREFIX + "/requests/" + identifier)).status_code == 200
            response = await client.post(
                PREFIX + f"/requests/{identifier}/apply",
                json={"confirmed": True},
                headers=mutation(await csrf(client), "https://foreign.example"),
            )
            assert response.status_code == 403
            assert peer.posts(SHARE) == []
            response = await client.post(PREFIX + f"/requests/{identifier}/apply", json={"confirmed": True})
            assert response.status_code == 403
            assert peer.posts(SHARE) == []

    asyncio.run(run())


async def recovery(client, identifier: str) -> httpx.Response:
    return await client.post(
        PREFIX + f"/requests/{identifier}/recovery", headers=mutation(await csrf(client))
    )


def test_recovery_unshares_after_accepted_share_and_recheck_verifies(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            assert (await apply(client, identifier, {"confirmed": True})).status_code == 200
            peer.calls.clear()
            response = await recovery(client, identifier)
            assert response.status_code == 201, response.text
            recovery_preview = response.json()
            assert recovery_preview["operation"] == "unshare"
            assert recovery_preview["before_groups"] == [GROUP]
            assert recovery_preview["id"] != identifier
            assert recovery_preview["apply_available"] is True
            assert recovery_preview["requested_groups"] == []
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []
            applied = await apply(client, recovery_preview["id"], {"confirmed": True})
            assert applied.status_code == 200, applied.text
            body = applied.json()
            assert body["native_receipt"] == "accepted" and body["recheck"] == "verified"
            assert len(peer.posts(UNSHARE)) == 1 and len(peer.posts(SHARE)) == 0
            assert peer.shared is False
            assert await counts(app) == (0, 2, 1)
            saved = (await client.get(PREFIX + "/requests/" + identifier)).json()
            assert saved["state"] == "receipt_observed"

    asyncio.run(run())


def test_direct_unshare_preview_applies_once_after_accepted_share_and_recheck_verifies(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            assert (await apply(client, identifier, {"confirmed": True})).status_code == 200
            assert peer.shared is True
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", {**BODY, "operation": "unshare"})
            assert response.status_code == 201, response.text
            direct = response.json()
            assert direct["operation"] == "unshare"
            assert direct["before_groups"] == [GROUP] and direct["requested_groups"] == []
            assert direct["id"] != identifier and direct["apply_available"] is True
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []
            applied = await apply(client, direct["id"], {"confirmed": True})
            assert applied.status_code == 200, applied.text
            body = applied.json()
            assert body["native_receipt"] == "accepted" and body["recheck"] == "verified"
            assert body["request"]["operation"] == "unshare"
            assert body["request"]["state"] == "receipt_observed"
            assert len(peer.posts(UNSHARE)) == 1 and len(peer.posts(SHARE)) == 0
            assert peer.shared is False
            assert await counts(app) == (0, 2, 1)
            # A consumed direct unshare cannot be applied again; no second native POST.
            again = await apply(client, direct["id"], {"confirmed": True})
            assert again.status_code == 409
            assert len(peer.posts(UNSHARE)) == 1

    asyncio.run(run())


def test_recovery_requires_completed_accepted_share(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            response = await recovery(client, identifier)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_RECOVERY_UNVERIFIED"
            assert (await recovery(client, "d" * 32)).status_code == 404
            assert peer.posts(SHARE) == [] and peer.posts(UNSHARE) == []

    asyncio.run(run())


def test_recovery_refuses_when_group_is_no_longer_observed(peer):
    async def run():
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            assert (await apply(client, identifier, {"confirmed": True})).status_code == 200
            peer.shared = False  # External unshare: the observed state no longer matches.
            response = await recovery(client, identifier)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_RECOVERY_UNVERIFIED"
            assert peer.posts(UNSHARE) == []

    asyncio.run(run())
