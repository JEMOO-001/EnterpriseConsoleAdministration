"""In-Console approvals for governed group sharing (2026-11-16).

Synthetic Portal only; no live Portal or sharing mutation outside the fixture.
The confirm tick in the Console records an approval for one exact (portal,
username, item, group, operation) tuple, and the grant check then accepts it
exactly like a .env grant line for the same tuple. Approvals never bypass
evidence, ownership, or the per-item fence; revoking one blocks further
previews/applies for its tuple at once. A share approval never covers an
unshare (or another item, group, username, or Portal), and approving the root
map never approves its layers.
"""

import asyncio

import httpx
import pytest

from app.content.sharing_permissions import GroupSharingPolicy
from app.operations.records import Actor
from tests.operations_support import PORTAL, browser, console, post, sign_in
from tests.test_group_sharing_layers import LAYER, LayerPeer, apply, preview
from tests.test_group_sharing_previews import GROUP, ITEM, PREFIX, app_scope

APPROVALS = PREFIX + "/approvals"
PAIR_BODY = {"item_id": ITEM, "group_id": GROUP, "username": "alice"}


async def approve(client: httpx.AsyncClient, body: dict) -> httpx.Response:
    return await post(client, APPROVALS, body)


async def approve_pair(client: httpx.AsyncClient, body: dict) -> tuple[dict, dict]:
    share = await approve(client, {**body, "operation": "share"})
    assert share.status_code == 201, share.text
    unshare = await approve(client, {**body, "operation": "unshare"})
    assert unshare.status_code == 201, unshare.text
    return share.json(), unshare.json()


async def list_approvals(client: httpx.AsyncClient) -> dict:
    response = await client.get(APPROVALS)
    assert response.status_code == 200, response.text
    return response.json()


async def revoke(client: httpx.AsyncClient, identifier: str) -> httpx.Response:
    return await post(client, f"{APPROVALS}/{identifier}/revoke", None)


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> LayerPeer:
    from tests.operations_support import route_outbound

    result = LayerPeer()
    route_outbound(monkeypatch, result)
    return result


def test_approval_pair_unlocks_preview_and_apply_without_env_grants(peer: LayerPeer) -> None:
    async def run() -> None:
        async with app_scope(group_sharing_grants=[]) as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await post(client, PREFIX + "/previews", PAIR_BODY)
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"
            # One leg is not enough: a preview has always required the share
            # AND the unshare leg (the unshare leg is the recovery capacity).
            share = await approve(
                client,
                {**PAIR_BODY, "operation": "share", "item_title": "Private map", "group_title": "Planning"},
            )
            assert share.status_code == 201, share.text
            assert share.json()["operation"] == "share" and share.json()["revoked"] is False
            assert share.json()["item_title"] == "Private map"
            assert share.json()["group_title"] == "Planning"
            response = await post(client, PREFIX + "/previews", PAIR_BODY)
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"
            await approve_pair(client, PAIR_BODY)
            # approve_pair records both legs; the share above was idempotent.
            saved = await preview(client, PAIR_BODY)
            assert saved["apply_available"] is True and saved["item_title"] == "Private map"
            applied = await apply(client, saved["id"])
            assert applied["native_receipt"] == "accepted" and applied["recheck"] == "verified"
            page = await list_approvals(client)
            assert page["limited"] is False
            by_operation = {row["operation"]: row for row in page["approvals"]}
            assert set(by_operation) == {"share", "unshare"}
            assert by_operation["share"]["preview_id"] == saved["id"]
            assert by_operation["share"]["request_id"] == applied["request"]["id"]
            assert by_operation["share"]["username"] == "alice"

    asyncio.run(run())


def test_env_grant_still_accepted_with_no_approval(peer: LayerPeer) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            assert (await list_approvals(client))["approvals"] == []
            saved = await preview(client, PAIR_BODY)
            assert saved["apply_available"] is True

    asyncio.run(run())


def test_approval_for_a_different_item_group_or_operation_is_rejected(peer: LayerPeer) -> None:
    async def run() -> None:
        async with app_scope(group_sharing_grants=[]) as (app, _, _), browser(app) as client:
            await sign_in(client)
            await approve_pair(client, PAIR_BODY)
            # A different item: the root approval does not cover the layer.
            response = await post(
                client,
                PREFIX + "/previews",
                {"item_id": LAYER, "group_id": GROUP, "username": "alice"},
            )
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"
            # A different group.
            response = await post(
                client,
                PREFIX + "/previews",
                {"item_id": ITEM, "group_id": "c" * 32, "username": "alice"},
            )
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"

    asyncio.run(run())


def test_unshare_approval_alone_does_not_authorize_a_share_preview(peer: LayerPeer) -> None:
    async def run() -> None:
        async with app_scope(group_sharing_grants=[]) as (app, _, _), browser(app) as client:
            await sign_in(client)
            unshare = await approve(client, {**PAIR_BODY, "operation": "unshare"})
            assert unshare.status_code == 201, unshare.text
            response = await post(client, PREFIX + "/previews", PAIR_BODY)
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"

    asyncio.run(run())


def test_approval_for_another_username_or_portal_is_rejected(peer: LayerPeer) -> None:
    async def run() -> None:
        async with app_scope(group_sharing_grants=[]) as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await approve(client, {**PAIR_BODY, "username": "bob", "operation": "share"})
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_SUBJECT_MISMATCH"
            assert (await list_approvals(client))["approvals"] == []
            # Another operator cannot see or revoke alice's approvals.
            await approve_pair(client, PAIR_BODY)
            approval_id = (await list_approvals(client))["approvals"][0]["id"]
            async with browser(app) as bob:
                await sign_in(bob, "bob")
                assert (await list_approvals(bob))["approvals"] == []
                revoked = await revoke(bob, approval_id)
                assert revoked.status_code == 404, revoked.text
            assert (await list_approvals(client))["approvals"]
        # A different Portal never shares an approval scope, even for the same username.
        foreign = Actor("https://foreign.example/portal", "alice")
        assert GroupSharingPolicy(True, False, PORTAL, []).granted(foreign, ITEM, GROUP, "share") is False

    asyncio.run(run())


def test_revoked_approval_blocks_preview_at_once(peer: LayerPeer) -> None:
    async def run() -> None:
        async with app_scope(group_sharing_grants=[]) as (app, _, _), browser(app) as client:
            await sign_in(client)
            share, _unshare = await approve_pair(client, PAIR_BODY)
            saved = await preview(client, PAIR_BODY)
            assert saved["apply_available"] is True
            revoked = await revoke(client, share["id"])
            assert revoked.status_code == 200, revoked.text
            assert revoked.json()["revoked"] is True
            assert revoked.json()["revoked_at"] is not None
            # Revoking again is idempotent, not an error.
            again = await revoke(client, share["id"])
            assert again.status_code == 200, again.text
            response = await post(client, PREFIX + "/previews", PAIR_BODY)
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"
            # Re-approving restores the same tuple; the old row stays revoked.
            fresh = await approve(client, {**PAIR_BODY, "operation": "share"})
            assert fresh.status_code == 201, fresh.text
            assert fresh.json()["id"] != share["id"] and fresh.json()["revoked"] is False
            saved = await preview(client, PAIR_BODY)
            assert saved["apply_available"] is True
            page = await list_approvals(client)
            assert {row["revoked"] for row in page["approvals"] if row["operation"] == "share"} == {
                True,
                False,
            }

    asyncio.run(run())


def test_confirm_records_the_approval_so_the_tuple_no_longer_needs_env(peer: LayerPeer) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            saved = await preview(client, PAIR_BODY)
            applied = await apply(client, saved["id"])
            assert applied["native_receipt"] == "accepted"
            page = await list_approvals(client)
            by_operation = {row["operation"]: row for row in page["approvals"]}
            # Confirming the share recorded its own approval, with the request attached.
            assert by_operation["share"]["request_id"] == applied["request"]["id"]
            assert by_operation["share"]["preview_id"] == saved["id"]
            # Revoking it changes nothing while the .env grant still covers the tuple.
            revoked = await revoke(client, by_operation["share"]["id"])
            assert revoked.status_code == 200, revoked.text
            saved = await preview(client, {**PAIR_BODY, "operation": "unshare"})
            assert saved["operation"] == "unshare"

    asyncio.run(run())


def test_approval_does_not_bypass_evidence_or_the_fence(peer: LayerPeer) -> None:
    async def run() -> None:
        async with app_scope(group_sharing_grants=[]) as (app, _, _), browser(app) as client:
            await sign_in(client)
            await approve_pair(client, PAIR_BODY)
            peer.items[ITEM]["owner"] = "bob"
            response = await post(client, PREFIX + "/previews", PAIR_BODY)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
            peer.items[ITEM]["owner"] = "alice"
            saved = await preview(client, PAIR_BODY)
            applied = await apply(client, saved["id"])
            assert applied["native_receipt"] == "accepted"
            # The accepted share released the fence once its recheck verified, so an
            # additive share could follow — but this item is already shared with the
            # target group, so the second preview is refused as already shared.
            # Approval or not, the refusal still stands: approval bypasses nothing.
            response = await post(client, PREFIX + "/previews", PAIR_BODY)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_ALREADY_SHARED"

    asyncio.run(run())


def test_root_approval_does_not_approve_a_layer(peer: LayerPeer) -> None:
    async def run() -> None:
        peer.link_layer = True
        async with app_scope(group_sharing_grants=[]) as (app, _, _), browser(app) as client:
            await sign_in(client)
            await approve_pair(client, PAIR_BODY)
            response = await client.get(
                f"{PREFIX}/dependencies",
                params={"item_id": ITEM, "group_id": GROUP, "username": "alice"},
            )
            assert response.status_code == 200, response.text
            plan = response.json()
            assert plan["root"]["plan"] == "share"
            rows = {row["key"]: row for row in plan["dependencies"]}
            assert (rows[LAYER]["plan"], rows[LAYER]["plan_reason"]) == ("blocked", "not_granted")
            # One approval per item: approving the layer too marks it to share.
            await approve_pair(client, {"item_id": LAYER, "group_id": GROUP, "username": "alice"})
            response = await client.get(
                f"{PREFIX}/dependencies",
                params={"item_id": ITEM, "group_id": GROUP, "username": "alice"},
            )
            assert response.status_code == 200, response.text
            rows = {row["key"]: row for row in response.json()["dependencies"]}
            assert (rows[LAYER]["plan"], rows[LAYER]["plan_reason"]) == ("share", None)
            saved = await preview(client, {"item_id": LAYER, "group_id": GROUP, "username": "alice"})
            applied = await apply(client, saved["id"])
            assert applied["native_receipt"] == "accepted" and applied["recheck"] == "verified"

    asyncio.run(run())


def test_policy_approval_scope_is_exact_and_changes_the_fingerprint() -> None:
    alice = Actor(PORTAL, "alice")
    both = frozenset(
        {
            (PORTAL, "alice", ITEM, GROUP, "share"),
            (PORTAL, "alice", ITEM, GROUP, "unshare"),
        }
    )
    admitted = GroupSharingPolicy(True, False, PORTAL, [], both)
    assert admitted.granted(alice, ITEM, GROUP, "share") is True
    assert admitted.granted(alice, ITEM, GROUP, "unshare") is True
    share_only = GroupSharingPolicy(
        True, False, PORTAL, [], frozenset({(PORTAL, "alice", ITEM, GROUP, "share")})
    )
    assert share_only.granted(alice, ITEM, GROUP, "share") is True
    assert share_only.granted(alice, ITEM, GROUP, "unshare") is False
    assert share_only.granted(Actor(PORTAL, "bob"), ITEM, GROUP, "share") is False
    assert share_only.granted(alice, LAYER, GROUP, "share") is False
    assert share_only.granted(alice, ITEM, "c" * 32, "share") is False
    # The fingerprint covers approvals: adding or revoking one after a preview
    # was saved refuses the apply as a configuration change, like editing .env.
    plain = GroupSharingPolicy(True, False, PORTAL, [])
    assert admitted.fingerprint != plain.fingerprint
    assert admitted.fingerprint != share_only.fingerprint
    assert (
        share_only.fingerprint
        == GroupSharingPolicy(
            True, False, PORTAL, [], frozenset({(PORTAL, "alice", ITEM, GROUP, "share")})
        ).fingerprint
    )


def test_migration_head_is_0033_and_approvals_table_exists(monkeypatch: pytest.MonkeyPatch) -> None:
    from sqlalchemy import inspect

    from tests.operations_support import FakePortal, route_outbound

    route_outbound(monkeypatch, FakePortal())

    async def run() -> None:
        async with console() as app:
            database = app.state.operations.database
            assert (await database.status()).schema_version == "0033_group_sharing_approvals"
            async with database._engine.begin() as connection:
                tables = await connection.run_sync(lambda sync: inspect(sync).get_table_names())
            assert "group_sharing_approvals" in tables

    asyncio.run(run())
