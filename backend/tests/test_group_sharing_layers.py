"""Governed sharing of layer/service items end to end, through the real Console.

Synthetic Portal only; no live Portal or sharing mutation outside the fixture.
A Feature Service and a Map Service owned by the signed-in operator, private,
admin-controlled and not protected, preview and apply through exactly the same
governed path as a Web Map (saved preview, one confirmation, one fixed native
POST, fresh recheck). The safety rules still refuse a foreign owner, a
protected or non-admin item, a wrong subject, a missing grant, an unsupported
type and a distributed-collaboration item. A hosted Feature Service goes
through the same path too (admitted 2026-11-16 by the maintainer's explicit approval);
only "distributed collaboration" keeps its exclusion.
"""

import asyncio
from urllib.parse import parse_qs

import httpx
import pytest

from app.content.sharing_permissions import ConfiguredGroupSharingGrant
from tests.operations_support import PORTAL, browser, ok, post, sign_in
from tests.test_group_sharing_actions import ActionPeer
from tests.test_group_sharing_previews import (
    GROUP,
    ITEM,
    PREFIX,
    SECRET,
    URL,
    app_scope,
    grants,
)

LAYER, MAPSVC, HOSTED = "d" * 32, "e" * 32, "f" * 32
LAYER_BODY = {"item_id": LAYER, "group_id": GROUP, "username": "alice"}
MAPSVC_BODY = {"item_id": MAPSVC, "group_id": GROUP, "username": "alice"}
HOSTED_BODY = {"item_id": HOSTED, "group_id": GROUP, "username": "alice"}
LAYER_SHARE = f"sharing/rest/content/users/alice/items/{LAYER}/share"
HOSTED_SHARE = f"sharing/rest/content/users/alice/items/{HOSTED}/share"


def layer_grants(*item_ids: str) -> list[ConfiguredGroupSharingGrant]:
    rows = []
    for item_id in item_ids:
        for operation in ("share", "unshare"):
            rows.append(
                ConfiguredGroupSharingGrant(
                    portal_url=PORTAL, username="alice", item_id=item_id, group_id=GROUP, operation=operation
                )
            )
    return rows


class LayerPeer(ActionPeer):
    """ActionPeer plus two owned service items, a hosted one, and a root map that references one."""

    def __init__(self) -> None:
        super().__init__()
        self.shared_layers = {LAYER: False, MAPSVC: False, HOSTED: False}
        self.link_layer = False
        self.link_hosted = False
        for item_id, item_type, title in (
            (LAYER, "Feature Service", "Owned feature layer"),
            (MAPSVC, "Map Service", "Owned map service"),
        ):
            self.items[item_id] = dict(
                id=item_id,
                owner="alice",
                title=title,
                type=item_type,
                modified=100,
                typeKeywords=[item_type],
                access="private",
                itemControl="admin",
                protected=False,
                description=SECRET,
            )
        self.items[HOSTED] = dict(
            id=HOSTED,
            owner="alice",
            title="Owned hosted feature layer",
            type="Feature Service",
            modified=100,
            typeKeywords=["Hosted Service", "Feature Service"],
            access="private",
            itemControl="admin",
            protected=False,
            description=SECRET,
        )

    def default(self, request: httpx.Request) -> httpx.Response:
        path = self.path(request)
        for item_id in (LAYER, MAPSVC, HOSTED):
            if path == f"sharing/rest/content/users/alice/items/{item_id}":
                shared = self.shared_layers[item_id]
                access = "shared" if shared else "private"
                groups = [GROUP] if shared else []
                return ok(
                    {
                        "item": dict(self.items[item_id], access=access),
                        "sharing": {"access": access, "groups": groups},
                    }
                )
            if path == f"sharing/rest/content/items/{item_id}/groups":
                member = [{"id": GROUP, "title": "Planning"}] if self.shared_layers[item_id] else []
                return ok({"admin": [], "member": member, "other": []})
            if path == f"sharing/rest/content/users/alice/items/{item_id}/share" and request.method == "POST":
                form = parse_qs(request.content.decode())
                assert form["everyone"] == ["false"] and form["org"] == ["false"]
                assert form["groups"] == [GROUP] and form["confirmItemControl"] == ["false"]
                assert form["f"] == ["json"] and form.get("token")
                self.shared_layers[item_id] = True
                return ok({"notSharedWith": [], "itemId": item_id})
            if (
                path == f"sharing/rest/content/users/alice/items/{item_id}/unshare"
                and request.method == "POST"
            ):
                form = parse_qs(request.content.decode())
                assert form["groups"] == [GROUP]
                assert form["f"] == ["json"] and form.get("token")
                self.shared_layers[item_id] = False
                return ok({"notUnsharedFrom": [], "itemId": item_id})
        if path == f"sharing/rest/content/items/{ITEM}/data" and self.link_layer:
            return ok(
                {
                    "operationalLayers": [{"itemId": LAYER}, {"url": URL}],
                    "ignoredDescription": SECRET,
                }
            )
        if path == f"sharing/rest/content/items/{ITEM}/data" and self.link_hosted:
            return ok(
                {
                    "operationalLayers": [{"itemId": HOSTED}, {"url": URL}],
                    "ignoredDescription": SECRET,
                }
            )
        return super().default(request)

    def posts(self, path: str) -> list[httpx.Request]:
        return [request for request in self.calls if self.path(request) == path and request.method == "POST"]


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> LayerPeer:
    from tests.operations_support import route_outbound

    result = LayerPeer()
    route_outbound(monkeypatch, result)
    return result


async def preview(client: httpx.AsyncClient, body: dict[str, str]) -> dict:
    response = await post(client, PREFIX + "/previews", body)
    assert response.status_code == 201, response.text
    return response.json()


async def apply(client: httpx.AsyncClient, identifier: str) -> dict:
    response = await post(client, PREFIX + f"/requests/{identifier}/apply", {"confirmed": True})
    assert response.status_code == 200, response.text
    return response.json()


def test_feature_service_shares_unshares_and_shares_again_like_a_web_map(peer: LayerPeer) -> None:
    async def run() -> None:
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(LAYER))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            saved = await preview(client, LAYER_BODY)
            assert saved["item_type"] == "Feature Service"
            assert saved["item_title"] == "Owned feature layer"
            assert saved["apply_available"] is True and saved["before_groups"] == []
            peer.calls.clear()
            applied = await apply(client, saved["id"])
            assert applied["native_receipt"] == "accepted" and applied["recheck"] == "verified"
            assert applied["request"]["item_type"] == "Feature Service"
            assert len(peer.posts(LAYER_SHARE)) == 1 and peer.shared_layers[LAYER] is True
            # Unshare through the same governed path, then share again: the
            # accepted unshare released the fence, so no stale fence blocks it.
            unshare = await preview(client, {**LAYER_BODY, "operation": "unshare"})
            assert unshare["operation"] == "unshare" and unshare["before_groups"] == [GROUP]
            unshared = await apply(client, unshare["id"])
            assert unshared["native_receipt"] == "accepted" and unshared["recheck"] == "verified"
            assert peer.shared_layers[LAYER] is False
            again = await preview(client, LAYER_BODY)
            assert again["item_type"] == "Feature Service"
            applied_again = await apply(client, again["id"])
            assert applied_again["native_receipt"] == "accepted"
            assert applied_again["recheck"] == "verified"
            assert len(peer.posts(LAYER_SHARE)) == 2

    asyncio.run(run())


def test_map_service_preview_succeeds_through_the_governed_path(peer: LayerPeer) -> None:
    async def run() -> None:
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(MAPSVC))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            saved = await preview(client, MAPSVC_BODY)
            assert saved["item_type"] == "Map Service"
            assert saved["item_title"] == "Owned map service"
            assert saved["apply_available"] is True

    asyncio.run(run())


def test_dependency_plan_marks_the_layer_to_share_and_the_batch_path_applies_it(peer: LayerPeer) -> None:
    async def run() -> None:
        peer.link_layer = True
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(LAYER))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await client.get(
                f"{PREFIX}/dependencies",
                params={"item_id": ITEM, "group_id": GROUP, "username": "alice"},
            )
            assert response.status_code == 200, response.text
            plan = response.json()
            assert plan["root"]["item_id"] == ITEM and plan["root"]["plan"] == "share"
            rows = {row["key"]: row for row in plan["dependencies"]}
            layer = rows[LAYER]
            assert layer["item_type"] == "Feature Service"
            assert (layer["group_sharing"], layer["plan"], layer["plan_reason"]) == (
                "not_shared",
                "share",
                None,
            )
            # The plan itself shares nothing: the layer still goes through its
            # own saved preview, confirmation, apply and recheck.
            assert peer.shared_layers[LAYER] is False
            saved = await preview(client, LAYER_BODY)
            applied = await apply(client, saved["id"])
            assert applied["native_receipt"] == "accepted" and applied["recheck"] == "verified"
            assert peer.shared_layers[LAYER] is True

    asyncio.run(run())


@pytest.mark.parametrize(
    "mutation,code",
    [
        ({"owner": "bob"}, "GROUP_SHARING_EVIDENCE_UNVERIFIED"),
        ({"protected": True}, "GROUP_SHARING_EVIDENCE_UNVERIFIED"),
        ({"itemControl": "update"}, "GROUP_SHARING_EVIDENCE_UNVERIFIED"),
        ({"type": "Scene Service"}, "GROUP_SHARING_EVIDENCE_UNVERIFIED"),
        (
            {
                "type": "Feature Service",
                "typeKeywords": ["Distributed Collaboration", "Feature Service"],
            },
            "GROUP_SHARING_EVIDENCE_UNVERIFIED",
        ),
    ],
)
def test_layer_preview_refuses_unsafe_or_unsupported_service_evidence(
    peer: LayerPeer, mutation: dict[str, object], code: str
) -> None:
    async def run() -> None:
        peer.items[LAYER].update(mutation)
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(LAYER))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", LAYER_BODY)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == code
            assert peer.posts(LAYER_SHARE) == []
            assert peer.shared_layers[LAYER] is False

    asyncio.run(run())


def test_hosted_feature_service_shares_unshares_and_shares_again_like_a_referenced_layer(
    peer: LayerPeer,
) -> None:
    # Hosted services admitted 2026-11-16: the same governed cycle as the
    # referenced layer, one fixed POST per apply, fence released on unshare.
    async def run() -> None:
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(HOSTED))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            saved = await preview(client, HOSTED_BODY)
            assert saved["item_type"] == "Feature Service"
            assert saved["item_title"] == "Owned hosted feature layer"
            assert saved["apply_available"] is True and saved["before_groups"] == []
            peer.calls.clear()
            applied = await apply(client, saved["id"])
            assert applied["native_receipt"] == "accepted" and applied["recheck"] == "verified"
            assert applied["request"]["item_type"] == "Feature Service"
            assert len(peer.posts(HOSTED_SHARE)) == 1 and peer.shared_layers[HOSTED] is True
            unshare = await preview(client, {**HOSTED_BODY, "operation": "unshare"})
            assert unshare["operation"] == "unshare" and unshare["before_groups"] == [GROUP]
            unshared = await apply(client, unshare["id"])
            assert unshared["native_receipt"] == "accepted" and unshared["recheck"] == "verified"
            assert peer.shared_layers[HOSTED] is False
            again = await preview(client, HOSTED_BODY)
            applied_again = await apply(client, again["id"])
            assert applied_again["native_receipt"] == "accepted"
            assert applied_again["recheck"] == "verified"
            assert len(peer.posts(HOSTED_SHARE)) == 2

    asyncio.run(run())


def test_dependency_plan_marks_the_hosted_layer_to_share(peer: LayerPeer) -> None:
    async def run() -> None:
        peer.link_hosted = True
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(HOSTED))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await client.get(
                f"{PREFIX}/dependencies",
                params={"item_id": ITEM, "group_id": GROUP, "username": "alice"},
            )
            assert response.status_code == 200, response.text
            plan = response.json()
            rows = {row["key"]: row for row in plan["dependencies"]}
            hosted = rows[HOSTED]
            assert hosted["item_type"] == "Feature Service"
            assert (hosted["group_sharing"], hosted["plan"], hosted["plan_reason"]) == (
                "not_shared",
                "share",
                None,
            )
            assert "hosted" in " ".join(plan["limitations"]).lower()
            assert peer.shared_layers[HOSTED] is False

    asyncio.run(run())


@pytest.mark.parametrize(
    "mutation",
    [
        {"owner": "bob"},
        {"protected": True},
        {"itemControl": "update"},
    ],
)
def test_hosted_layer_preview_still_refuses_unsafe_evidence(
    peer: LayerPeer, mutation: dict[str, object]
) -> None:
    async def run() -> None:
        peer.items[HOSTED].update(mutation)
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(HOSTED))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", HOSTED_BODY)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
            assert peer.posts(HOSTED_SHARE) == []
            assert peer.shared_layers[HOSTED] is False

    asyncio.run(run())


def test_hosted_layer_preview_refuses_a_subject_other_than_the_signed_in_operator(
    peer: LayerPeer,
) -> None:
    async def run() -> None:
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(HOSTED))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await post(client, PREFIX + "/previews", {**HOSTED_BODY, "username": "bob"})
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_SUBJECT_MISMATCH"
            assert peer.posts(HOSTED_SHARE) == []

    asyncio.run(run())


def test_hosted_layer_preview_refuses_without_an_exact_hosted_layer_grant(peer: LayerPeer) -> None:
    async def run() -> None:
        # Grants cover the root map only, not the hosted layer.
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", HOSTED_BODY)
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"
            assert peer.calls == []
            assert peer.posts(HOSTED_SHARE) == []

    asyncio.run(run())


def test_layer_preview_refuses_a_subject_other_than_the_signed_in_operator(peer: LayerPeer) -> None:
    async def run() -> None:
        config = dict(group_sharing_grants=grants("share", "unshare") + layer_grants(LAYER))
        async with app_scope(**config) as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await post(client, PREFIX + "/previews", {**LAYER_BODY, "username": "bob"})
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_SUBJECT_MISMATCH"
            assert peer.posts(LAYER_SHARE) == []

    asyncio.run(run())


def test_layer_preview_refuses_without_an_exact_layer_grant(peer: LayerPeer) -> None:
    async def run() -> None:
        # Grants cover the root map only, not the layer.
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", LAYER_BODY)
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"
            assert peer.calls == []
            assert peer.posts(LAYER_SHARE) == []

    asyncio.run(run())
