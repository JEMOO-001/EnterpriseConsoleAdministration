"""Additive group sharing, admin-on-behalf sharing, and fence release.

Synthetic Portal only; no live Portal, no native change outside the one fixed
owner POST per apply. Covers the design test plan: a private item still shares,
a second group adds to the first, re-sharing refuses, unsharing removes one
group only, org-shared items stay refused, the fence releases on an accepted
and verified share, and a missing grant for the new group is a 403.
"""

import asyncio
import copy
import json
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import ValidationError

from app.content.models import SelectedGroupMembership
from app.content.sharing_action_models import (
    SharingActionOriginal,
    SharingStoredRecord,
    admin_note_for,
)
from app.content.sharing_authority import (
    NativeSharingEvidence,
    SharingGroup,
    SharingItem,
    SharingPrincipal,
    SharingSnapshot,
)
from app.content.sharing_impact import GroupSharingImpactService
from app.content.sharing_permissions import ConfiguredGroupSharingGrant
from app.content.sharing_preview_models import public_record
from app.inventory.client import _sharing_form
from app.operations.policy import OperationsError
from app.operations.records import Actor
from tests.operations_support import browser, csrf, mutation, ok, post, route_outbound, sign_in
from tests.test_group_sharing_actions import counts
from tests.test_group_sharing_previews import (
    BODY,
    GROUP,
    ITEM,
    PORTAL,
    PREFIX,
    SharingPeer,
    app_scope,
)
from tests.test_group_sharing_store import ALICE, SESSION, allow, claimed, original, storage
from tests.test_sharing_authority import ACTOR, PATHS, Peer, scope

GROUP_A = "c" * 32
GROUP_C = "d" * 32


# ---------------------------------------------------------------------------
# The fixed share/unshare form.
# ---------------------------------------------------------------------------


def test_sharing_form_sends_the_union_for_an_additive_share() -> None:
    assert _sharing_form("share", "alice", ITEM, GROUP) == {
        "groups": GROUP,
        "everyone": "false",
        "org": "false",
        "confirmItemControl": "false",
    }
    assert _sharing_form("share", "alice", ITEM, GROUP, existing_groups=(GROUP_A,))["groups"] == (
        GROUP_A + "," + GROUP
    )
    assert _sharing_form("share", "alice", ITEM, GROUP, existing_groups=(GROUP_A, "e" * 32))["groups"] == (
        GROUP_A + "," + "e" * 32 + "," + GROUP
    )


@pytest.mark.parametrize(
    "operation,group_id,existing",
    [
        ("share", GROUP, (GROUP,)),
        ("share", GROUP, (GROUP_A, GROUP)),
        ("share", GROUP, (GROUP_A, GROUP_A)),
        ("share", GROUP, ("not-an-id",)),
        ("share", GROUP, tuple("f" * 32 for _ in range(101))),
        ("unshare", GROUP, (GROUP_A,)),
    ],
)
def test_sharing_form_refuses_a_wrong_union(operation: str, group_id: str, existing: tuple[str, ...]) -> None:
    with pytest.raises(ValueError):
        _sharing_form(operation, "alice", ITEM, group_id, existing_groups=existing)


def test_sharing_form_unshare_sends_only_the_target_group() -> None:
    assert _sharing_form("unshare", "alice", ITEM, GROUP) == {"groups": GROUP}


# ---------------------------------------------------------------------------
# Evidence: additive share/unshare and admin-on-behalf.
# ---------------------------------------------------------------------------

OTHER = "c" * 32


def test_share_adds_to_an_item_already_shared_with_another_group() -> None:
    def share_it(path: str, body: dict, _: int) -> None:
        if path == PATHS[2]:
            body["item"]["access"] = "shared"
            body["sharing"] = {"access": "shared", "groups": [OTHER]}

    async def run() -> None:
        async with scope(Peer(share_it)) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP)
            evidence.confirm_current()
            assert evidence.snapshot.item.groups == (OTHER,)
            assert evidence.snapshot.item.owner == "alice"

    asyncio.run(run())


def test_share_refuses_an_org_shared_item_even_when_groups_are_listed() -> None:
    def share_it(path: str, body: dict, _: int) -> None:
        if path == PATHS[2]:
            body["item"]["access"] = "shared"
            body["sharing"] = {"access": "org", "groups": [OTHER]}

    async def run() -> None:
        async with scope(Peer(share_it)) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"

    asyncio.run(run())


def test_unshare_removes_only_the_target_group_and_keeps_the_other() -> None:
    def share_it(path: str, body: dict, _: int) -> None:
        if path == PATHS[2]:
            body["item"]["access"] = "shared"
            body["sharing"] = {"access": "shared", "groups": [GROUP, OTHER]}

    async def run() -> None:
        async with scope(Peer(share_it)) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP, "unshare")
            assert evidence.snapshot.item.groups == (GROUP, OTHER)

    asyncio.run(run())


class AdminPeer:
    """Synthetic Portal for an administrator sharing another user's item.

    Serves the owner-discovery read and the owner's user-content path; the
    actor's own user-content path answers with the same bob-owned item, so a
    publisher that reads it is refused on the owner mismatch.
    """

    PREFIX = "/portal/sharing/rest/"
    PATHS = (
        PREFIX + "portals/self",
        PREFIX + "community/self",
        PREFIX + f"content/items/{ITEM}",
        PREFIX + f"content/users/bob/items/{ITEM}",
        PREFIX + f"content/users/alice/items/{ITEM}",
        PREFIX + f"community/groups/{GROUP}",
    )

    def __init__(self, *, role: str = "org_admin", groups: tuple[str, ...] = ()) -> None:
        self.seen = []
        self.role = role
        self.groups = list(groups)

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.seen.append(request)
        assert request.method == "GET" and request.url.host == "portal.example"
        path = request.url.path
        assert path in self.PATHS
        access = "shared" if self.groups else "private"
        bodies = {
            self.PATHS[0]: {"id": "org_example"},
            self.PATHS[1]: {
                "username": "alice",
                "orgId": "org_example",
                "disabled": False,
                "role": self.role,
                "privileges": ["portal:user:shareToGroup"],
            },
            self.PATHS[2]: {
                "id": ITEM,
                "owner": "bob",
                "title": "Bob map",
                "type": "Web Map",
                "modified": 100,
                "typeKeywords": ["Web Map"],
                "access": access,
            },
            self.PATHS[3]: {
                "item": {
                    "id": ITEM,
                    "owner": "bob",
                    "title": "Bob map",
                    "type": "Web Map",
                    "modified": 100,
                    "typeKeywords": ["Web Map"],
                    "access": access,
                    "itemControl": "admin",
                    "protected": False,
                },
                "sharing": {"access": access, "groups": list(self.groups)},
            },
            self.PATHS[4]: {
                "item": {
                    "id": ITEM,
                    "owner": "bob",
                    "title": "Bob map",
                    "type": "Web Map",
                    "modified": 100,
                    "typeKeywords": ["Web Map"],
                    "access": access,
                    "itemControl": "admin",
                    "protected": False,
                },
                "sharing": {"access": access, "groups": list(self.groups)},
            },
            self.PATHS[5]: {
                "id": GROUP,
                "orgId": "org_example",
                "title": "Planning",
                "owner": "bob",
                "modified": 100,
                "access": "org",
                "userMembership": {"username": "alice", "memberType": "none"},
                "isViewOnly": False,
                "isReadOnly": False,
                "leavingDisallowed": False,
                "capabilities": [],
                "membershipAccess": "org",
            },
        }
        return httpx.Response(200, json=copy.deepcopy(bodies[path]))


def test_admin_evidence_reads_the_owners_item_through_the_owners_path() -> None:
    async def run() -> None:
        peer = AdminPeer(groups=[OTHER])
        async with scope(peer) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP)
            evidence.confirm_current()
            assert evidence.snapshot.item.owner == "bob"
            assert evidence.snapshot.item.groups == (OTHER,)
            # The administrator is not a member of the group; that is
            # recorded, not treated as membership.
            assert evidence.snapshot.group.caller_membership == "none"
            assert evidence.snapshot.group.view_only is False
        # The discovery read ran once per snapshot, and the actor's own
        # user-content path was never read.
        assert [r.url.path for r in peer.seen].count(AdminPeer.PATHS[2]) == 2
        assert AdminPeer.PATHS[4] not in [r.url.path for r in peer.seen]

    asyncio.run(run())


def test_publisher_evidence_refuses_another_users_item() -> None:
    async def run() -> None:
        peer = AdminPeer(role="org_publisher")
        async with scope(peer) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
        # A publisher never takes the owner-discovery read.
        assert AdminPeer.PATHS[2] not in [r.url.path for r in peer.seen]

    asyncio.run(run())


def test_admin_share_of_an_already_shared_target_refuses_already_shared() -> None:
    async def run() -> None:
        async with scope(AdminPeer(groups=[GROUP])) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_ALREADY_SHARED"

    asyncio.run(run())


def test_admin_unshare_removes_only_the_target_group() -> None:
    async def run() -> None:
        async with scope(AdminPeer(groups=[GROUP, OTHER])) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP, "unshare")
            assert evidence.snapshot.item.owner == "bob"
            assert evidence.snapshot.item.groups == (GROUP, OTHER)

    asyncio.run(run())


# ---------------------------------------------------------------------------
# Admin fields: is_admin / admin_note on the preview and the record.
# ---------------------------------------------------------------------------


def test_admin_note_names_the_owner_only_for_an_administrator_on_behalf() -> None:
    assert admin_note_for(True, "bob", "alice") == "Acting as Portal Administrator on behalf of bob."
    # An administrator sharing their own item acts for nobody else.
    assert admin_note_for(True, "alice", "alice") is None
    assert admin_note_for(True, "Alice", "alice") is None
    # A non-administrator never gets a note, even for another owner's item.
    assert admin_note_for(False, "bob", "alice") is None
    # Admin status is org_admin only, from Portal's own role: any other
    # role — including a differently-cased one — is not an administrator,
    # so admin determination fails closed and no note is produced.
    privileges = ("portal:user:shareToGroup",)
    assert SharingPrincipal("alice", "org_admin", None, privileges).is_admin is True
    assert SharingPrincipal("alice", "org_publisher", None, privileges).is_admin is False
    assert SharingPrincipal("alice", "Org_Admin", None, privileges).is_admin is False
    assert SharingPrincipal("alice", "", None, privileges).is_admin is False


def test_admin_original_defaults_to_not_admin_and_round_trips() -> None:
    plain = original()
    assert plain.is_admin is False
    assert plain.admin_note is None
    admin = original(
        subject="alice",
        is_admin=True,
        admin_note="Acting as Portal Administrator on behalf of bob.",
    )
    assert admin.is_admin is True
    assert admin.admin_note == "Acting as Portal Administrator on behalf of bob."
    # Stored records round-trip through the encoded payload, so a saved
    # admin preview keeps its context on every later read.
    assert SharingActionOriginal.decode(admin.encoded()) == admin
    # A record saved before the backend reported the fields decodes with
    # the defaults: not an administrator, no note. JSON validation, the
    # same path SharingActionOriginal.decode takes, so the stored tuple
    # fields round-trip from their JSON lists.
    legacy = admin.model_dump(mode="json")
    del legacy["is_admin"], legacy["admin_note"]
    decoded = SharingActionOriginal.model_validate_json(json.dumps(legacy))
    assert decoded.is_admin is False
    assert decoded.admin_note is None


def test_admin_original_refuses_a_note_without_the_admin_flag_and_malformed_values() -> None:
    with pytest.raises(ValidationError):
        original(is_admin=False, admin_note="Acting as Portal Administrator on behalf of bob.")
    with pytest.raises(ValidationError):
        original(is_admin=True, admin_note="")
    with pytest.raises(ValidationError):
        original(is_admin="yes")
    with pytest.raises(ValidationError):
        original(is_admin=True, admin_note=42)


def test_public_record_reports_the_stored_admin_context() -> None:
    admin = original(
        subject="alice",
        is_admin=True,
        admin_note="Acting as Portal Administrator on behalf of bob.",
    )
    view = public_record(SharingStoredRecord("a" * 32, "a" * 32, admin, NOW, NOW, "preview"))
    assert view.is_admin is True
    assert view.admin_note == "Acting as Portal Administrator on behalf of bob."
    plain = public_record(SharingStoredRecord("b" * 32, "b" * 32, original(), NOW, NOW, "preview"))
    assert plain.is_admin is False
    assert plain.admin_note is None
    # The view refuses a note without the administrator flag, so a stored
    # record can never misattribute the preview.
    forged = admin.model_copy(update={"is_admin": False})
    with pytest.raises(ValidationError):
        public_record(SharingStoredRecord("c" * 32, "c" * 32, forged, NOW, NOW, "preview"))


# ---------------------------------------------------------------------------
# Impact: the item owner must be a member of the target group.
# ---------------------------------------------------------------------------

NOW = datetime(2026, 10, 26, 8, tzinfo=UTC)


class OwnerEvidence:
    """Fake evidence for an item owned by bob, acted on by alice."""

    def __init__(self, *, groups: tuple[str, ...] = ()) -> None:
        self.confirmed = 0
        self.groups = groups

    async def observe(
        self, actor: Actor, item_id: str, group_id: str, operation: str = "share"
    ) -> NativeSharingEvidence:
        assert actor == Actor("https://portal.example/portal", "alice")
        return NativeSharingEvidence(
            SharingSnapshot(
                "org_example",
                SharingPrincipal("alice", "org_admin", None, ("portal:user:shareToGroup",)),
                SharingItem(ITEM, "bob", "Bob map", "Web Map", 100, ("Web Map",), tuple(self.groups)),
                SharingGroup(GROUP, "bob", "Planning", 100, "org", "none", False),
            ),
            "f" * 64,
            NOW,
            self.confirm,
        )

    def confirm(self) -> None:
        self.confirmed += 1


class OwnerAccess:
    """Fake membership evidence: the owner's state is configurable."""

    def __init__(self, *, owner_state: str = "not_reported") -> None:
        self.owner_state = owner_state
        self.calls = []

    async def group_membership(self, username: str, group_id: str) -> SelectedGroupMembership:
        self.calls.append(username)
        state = self.owner_state if username == "bob" else "not_reported"
        return SelectedGroupMembership(
            username=username,
            group_id=group_id,
            state=state,
            memberships_truncated=False,
            checked_at=NOW,
        )


def _owner_service(evidence: OwnerEvidence, access: OwnerAccess) -> GroupSharingImpactService:
    return GroupSharingImpactService(
        evidence,
        None,
        access,
        Actor("https://portal.example/portal", "alice"),
        lambda: None,
    )


def test_impact_share_refuses_when_the_owner_is_not_a_group_member() -> None:
    async def run() -> None:
        service = _owner_service(OwnerEvidence(), OwnerAccess(owner_state="not_reported"))
        with pytest.raises(OperationsError) as error:
            await service.prepare(ITEM, GROUP, "alice", "share", include_dependencies=False)
        assert error.value.status == 409
        assert error.value.code == "GROUP_SHARING_OWNER_NOT_GROUP_MEMBER"
        assert "bob" in error.value.message
        assert "Planning" in error.value.message
        assert "Add the owner to the group first" in error.value.message

    asyncio.run(run())


def test_impact_share_succeeds_when_the_owner_is_a_group_member() -> None:
    async def run() -> None:
        service = _owner_service(OwnerEvidence(groups=[OTHER]), OwnerAccess(owner_state="reported_member"))
        inspection = await service.prepare(ITEM, GROUP, "alice", "share", include_dependencies=False)
        assert inspection.report.item_id == ITEM
        assert inspection.native.snapshot.item.owner == "bob"

    asyncio.run(run())


def test_impact_unshare_does_not_require_the_owner_to_be_a_member() -> None:
    async def run() -> None:
        service = _owner_service(OwnerEvidence(groups=[GROUP]), OwnerAccess(owner_state="not_reported"))
        inspection = await service.prepare(ITEM, GROUP, "alice", "unshare", include_dependencies=False)
        assert inspection.report.item_id == ITEM

    asyncio.run(run())


def test_impact_share_fails_closed_when_owner_membership_is_unavailable() -> None:
    async def run() -> None:
        service = _owner_service(OwnerEvidence(), OwnerAccess(owner_state="unavailable"))
        with pytest.raises(OperationsError) as error:
            await service.prepare(ITEM, GROUP, "alice", "share", include_dependencies=False)
        assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"

    asyncio.run(run())


# ---------------------------------------------------------------------------
# API: additive preview/apply, admin-on-behalf, fence release, recheck.
# ---------------------------------------------------------------------------

SHARE_ALICE = f"sharing/rest/content/users/alice/items/{ITEM}/share"
UNSHARE_ALICE = f"sharing/rest/content/users/alice/items/{ITEM}/unshare"
GROUPS = f"sharing/rest/content/items/{ITEM}/groups"
TITLES = {GROUP: "Planning", GROUP_A: "Group A", GROUP_C: "Group C"}


class AdditivePeer(SharingPeer):
    """SharingPeer with a stateful group list, a second group, and an
    owner/role switch for the admin-on-behalf cases."""

    def __init__(self, *, owner: str = "alice", role: str = "org_publisher") -> None:
        super().__init__()
        self.groups: list[str] = []
        self.owner = owner
        self.role = role
        self.replace = False
        self.items[ITEM]["owner"] = owner
        self.group_a = dict(
            id=GROUP_A,
            orgId="org_example",
            title="Group A",
            owner="bob",
            modified=100,
            access="org",
            userMembership={"username": "alice", "memberType": "member"},
            isViewOnly=False,
            isReadOnly=False,
            leavingDisallowed=False,
            capabilities=[],
            membershipAccess="org",
        )
        self.group_c = dict(self.group_a, id=GROUP_C, title="Group C")

    def share_path(self, owner: str | None = None) -> str:
        return f"sharing/rest/content/users/{owner or self.owner}/items/{ITEM}/share"

    def unshare_path(self, owner: str | None = None) -> str:
        return f"sharing/rest/content/users/{owner or self.owner}/items/{ITEM}/unshare"

    def default(self, request: httpx.Request) -> httpx.Response:
        path = self.path(request)
        if path == "sharing/rest/community/self":
            caller = request.headers.get("X-Esri-Authorization", "").removeprefix("Bearer synthetic-token-")
            return ok(
                dict(
                    username=caller,
                    fullName="Synthetic",
                    role=self.role,
                    disabled=False,
                    orgId="org_example",
                    privileges=["portal:user:shareToGroup"],
                )
            )
        if path == f"sharing/rest/content/users/{self.owner}/items/{ITEM}":
            access = "shared" if self.groups else "private"
            return ok(
                {
                    "item": dict(self.items[ITEM], access=access),
                    "sharing": {"access": access, "groups": list(self.groups)},
                }
            )
        if path == f"sharing/rest/content/items/{ITEM}":
            return ok(dict(self.items[ITEM], access="shared" if self.groups else "private"))
        if path == f"sharing/rest/content/items/{ITEM}/data":
            return ok({"operationalLayers": [], "ignoredDescription": "synthetic"})
        if path == f"sharing/rest/community/groups/{GROUP_A}":
            return ok(self.group_a)
        if path == f"sharing/rest/community/groups/{GROUP_C}":
            return ok(self.group_c)
        if path == self.share_path() and request.method == "POST":
            form = parse_qs(request.content.decode())
            assert form["everyone"] == ["false"] and form["org"] == ["false"]
            assert form["confirmItemControl"] == ["false"]
            assert form["f"] == ["json"] and form.get("token")
            # The union: the observed groups first, then the new group.
            sent = form["groups"][0].split(",")
            assert sent[:-1] == self.groups and sent[-1] not in self.groups
            if self.replace:
                self.groups = [sent[-1]]
            else:
                self.groups.append(sent[-1])
            return ok({"notSharedWith": [], "itemId": ITEM})
        if path == self.unshare_path() and request.method == "POST":
            form = parse_qs(request.content.decode())
            assert form["f"] == ["json"] and form.get("token")
            assert len(form["groups"]) == 1
            target = form["groups"][0]
            assert target in self.groups
            self.groups.remove(target)
            return ok({"notUnsharedFrom": [], "itemId": ITEM})
        if path == GROUPS:
            member = [{"id": key, "title": TITLES[key]} for key in self.groups]
            return ok({"admin": [], "member": member, "other": []})
        return super().default(request)

    def posts(self, path: str) -> list[httpx.Request]:
        return [request for request in self.calls if self.path(request) == path and request.method == "POST"]


@pytest.fixture
def peer(monkeypatch: pytest.MonkeyPatch) -> AdditivePeer:
    result = AdditivePeer()
    route_outbound(monkeypatch, result)
    return result


async def preview_id(client: httpx.AsyncClient, body: dict | None = None) -> str:
    response = await post(client, PREFIX + "/previews", body or BODY)
    assert response.status_code == 201, response.text
    return response.json()["id"]


async def apply(client: httpx.AsyncClient, identifier: str) -> httpx.Response:
    return await post(client, PREFIX + f"/requests/{identifier}/apply", {"confirmed": True})


def test_additive_share_sends_the_union_and_recheck_verifies_and_releases_the_fence(
    peer: AdditivePeer,
) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.groups = [GROUP_A]
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 201, response.text
            body = response.json()
            assert body["operation"] == "share"
            assert body["before_groups"] == [GROUP_A]
            # The After list is the true after-set: the kept group first,
            # then the new group — not just the target.
            assert body["requested_groups"] == [GROUP_A, GROUP]
            assert body["apply_available"] is True
            # A publisher sharing their own item: not an administrator, no note.
            assert body["is_admin"] is False
            assert body["admin_note"] is None
            peer.calls.clear()
            applied = await apply(client, body["id"])
            assert applied.status_code == 200, applied.text
            result = applied.json()
            assert result["native_receipt"] == "accepted" and result["recheck"] == "verified"
            assert result["recheck_reason"] is None
            assert peer.groups == [GROUP_A, GROUP]
            assert len(peer.posts(peer.share_path())) == 1
            # The accepted share with a verified recheck released the fence.
            assert await counts(app) == (0, 2, 0)

    asyncio.run(run())


def test_reshare_of_an_already_shared_group_is_refused_without_a_post(peer: AdditivePeer) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.groups = [GROUP_A, GROUP]
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_ALREADY_SHARED"
            assert response.json()["detail"] == "This item is already shared with the selected group."
            assert peer.posts(peer.share_path()) == []
            assert await counts(app) == (0, 0, 0)

    asyncio.run(run())


def test_unshare_keeps_the_other_group_and_recheck_verifies(peer: AdditivePeer) -> None:
    """Full additive cycle: share A, share B onto A, refuse B again, unshare
    A (B stays), unshare B (private again)."""

    def grants_for(*group_ids: str) -> list[ConfiguredGroupSharingGrant]:
        return [
            ConfiguredGroupSharingGrant(
                portal_url=PORTAL, username="alice", item_id=ITEM, group_id=group_id, operation=operation
            )
            for group_id in group_ids
            for operation in ("share", "unshare")
        ]

    async def run() -> None:
        async with (
            app_scope(group_sharing_grants=grants_for(GROUP, GROUP_A)) as (app, _, _),
            browser(app) as client,
        ):
            await sign_in(client)
            # Share A onto the private item.
            first = await preview_id(client, {**BODY, "group_id": GROUP_A})
            applied = await apply(client, first)
            assert applied.status_code == 200, applied.text
            assert applied.json()["native_receipt"] == "accepted"
            assert applied.json()["recheck"] == "verified"
            assert peer.groups == [GROUP_A]
            # Share B onto the A-shared item: the union is sent.
            second = await preview_id(client)
            applied = await apply(client, second)
            assert applied.status_code == 200, applied.text
            assert applied.json()["native_receipt"] == "accepted"
            assert applied.json()["recheck"] == "verified"
            assert peer.groups == [GROUP_A, GROUP]
            # B again is refused; Portal is never contacted.
            peer.calls.clear()
            refused = await post(client, PREFIX + "/previews", BODY)
            assert refused.status_code == 409, refused.text
            assert refused.json()["code"] == "GROUP_SHARING_ALREADY_SHARED"
            assert peer.posts(peer.share_path()) == []
            # Unshare A: B stays shared.
            unshare_a = await preview_id(client, {**BODY, "operation": "unshare", "group_id": GROUP_A})
            saved = (await client.get(PREFIX + "/requests/" + unshare_a)).json()
            assert saved["before_groups"] == [GROUP_A, GROUP]
            # The After list is the true after-set: the group that stays.
            assert saved["requested_groups"] == [GROUP]
            applied = await apply(client, unshare_a)
            assert applied.status_code == 200, applied.text
            assert applied.json()["native_receipt"] == "accepted"
            assert applied.json()["recheck"] == "verified"
            assert peer.groups == [GROUP]
            assert len(peer.posts(peer.unshare_path())) == 1
            assert peer.posts(peer.share_path()) == []
            # Unshare B: the item is private again.
            unshare_b = await preview_id(client, {**BODY, "operation": "unshare"})
            applied = await apply(client, unshare_b)
            assert applied.status_code == 200, applied.text
            assert applied.json()["native_receipt"] == "accepted"
            assert applied.json()["recheck"] == "verified"
            assert peer.groups == []
            assert await counts(app) == (0, 4, 0)

    asyncio.run(run())


def test_unshare_of_the_last_group_returns_the_item_to_private(peer: AdditivePeer) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            applied = await apply(client, identifier)
            assert applied.status_code == 200, applied.text
            assert applied.json()["recheck"] == "verified"
            assert peer.groups == [GROUP]
            unshare = await preview_id(client, {**BODY, "operation": "unshare"})
            applied = await apply(client, unshare)
            assert applied.status_code == 200, applied.text
            assert applied.json()["native_receipt"] == "accepted"
            assert applied.json()["recheck"] == "verified"
            assert peer.groups == []

    asyncio.run(run())


def test_direct_unshare_of_a_portal_shared_item_applies_and_recheck_verifies(
    peer: AdditivePeer,
) -> None:
    """the maintainer's 2026-11-25 live failure: the item was shared with two groups
    from Portal, never through the Console, so no reserved recovery existed
    and the unshare 409'd before any Portal POST. The direct claim now
    creates its own action row, and the preview shows the group that stays.
    """

    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.groups = [GROUP_A, GROUP]
            response = await post(client, PREFIX + "/previews", {**BODY, "operation": "unshare"})
            assert response.status_code == 201, response.text
            body = response.json()
            assert body["operation"] == "unshare"
            assert body["before_groups"] == [GROUP_A, GROUP]
            assert body["requested_groups"] == [GROUP_A]
            peer.calls.clear()
            applied = await apply(client, body["id"])
            assert applied.status_code == 200, applied.text
            result = applied.json()
            assert result["native_receipt"] == "accepted" and result["recheck"] == "verified"
            assert result["request"]["state"] == "receipt_observed"
            assert peer.groups == [GROUP_A]
            assert len(peer.posts(peer.unshare_path())) == 1
            assert peer.posts(peer.share_path()) == []
            # One direct action row, and the accepted unshare released its fence.
            assert await counts(app) == (0, 1, 0)

    asyncio.run(run())


def test_admin_direct_unshare_of_a_portal_shared_item_applies_on_the_owner_endpoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An administrator unsharing a Portal-shared item on behalf of its
    owner: the POST goes to the owner's endpoint, the preview names the
    administrator context, and no reservation owned by anyone is needed."""

    async def run() -> None:
        admin_peer = AdditivePeer(owner="bob", role="org_admin")
        admin_peer.groups = [GROUP_A, GROUP]
        route_outbound(monkeypatch, admin_peer)
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await post(client, PREFIX + "/previews", {**BODY, "operation": "unshare"})
            assert response.status_code == 201, response.text
            preview = response.json()
            assert preview["operation"] == "unshare"
            assert preview["before_groups"] == [GROUP_A, GROUP]
            assert preview["requested_groups"] == [GROUP_A]
            assert preview["is_admin"] is True
            assert preview["admin_note"] == "Acting as Portal Administrator on behalf of bob."
            applied = await apply(client, preview["id"])
            assert applied.status_code == 200, applied.text
            result = applied.json()
            assert result["native_receipt"] == "accepted" and result["recheck"] == "verified"
            assert result["request"]["is_admin"] is True
            assert result["request"]["admin_note"] == "Acting as Portal Administrator on behalf of bob."
            assert admin_peer.groups == [GROUP_A]
            assert len(admin_peer.posts(admin_peer.unshare_path("bob"))) == 1
            assert admin_peer.posts(admin_peer.unshare_path("alice")) == []
            assert await counts(app) == (0, 1, 0)

    asyncio.run(run())


def test_recheck_reports_mismatch_when_portal_replaces_instead_of_adding(peer: AdditivePeer) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.groups = [GROUP_A]
            peer.replace = True
            identifier = await preview_id(client)
            applied = await apply(client, identifier)
            assert applied.status_code == 200, applied.text
            result = applied.json()
            assert result["native_receipt"] == "accepted"
            assert result["recheck"] == "unverified"
            assert result["recheck_reason"] == "state_mismatch"
            assert peer.groups == [GROUP]
            # An unverified share keeps its fence.
            assert await counts(app) == (0, 2, 1)

    asyncio.run(run())


def test_missing_grant_for_the_new_group_is_a_403_not_a_409(peer: AdditivePeer) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.groups = [GROUP_A]
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", {**BODY, "group_id": GROUP_C})
            assert response.status_code == 403, response.text
            assert response.json()["code"] == "GROUP_SHARING_NOT_GRANTED"
            assert peer.posts(peer.share_path()) == []

    asyncio.run(run())


def test_private_item_share_still_works_and_releases_its_fence(peer: AdditivePeer) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            applied = await apply(client, identifier)
            assert applied.status_code == 200, applied.text
            assert applied.json()["native_receipt"] == "accepted"
            assert applied.json()["recheck"] == "verified"
            assert peer.groups == [GROUP]
            assert await counts(app) == (0, 2, 0)

    asyncio.run(run())


def test_unshare_never_shares_or_touches_dependencies(peer: AdditivePeer) -> None:
    async def run() -> None:
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            assert (await apply(client, identifier)).status_code == 200
            assert peer.groups == [GROUP]
            unshare = await preview_id(client, {**BODY, "operation": "unshare"})
            peer.calls.clear()
            applied = await apply(client, unshare)
            assert applied.status_code == 200, applied.text
            assert applied.json()["recheck"] == "verified"
            paths = [(request.method, peer.path(request)) for request in peer.calls]
            assert len(peer.posts(peer.unshare_path())) == 1
            assert peer.posts(peer.share_path()) == []
            # No dependency walk during the unshare apply: no item-data read.
            assert ("GET", f"sharing/rest/content/items/{ITEM}/data") not in paths

    asyncio.run(run())


# ---------------------------------------------------------------------------
# API: administrator sharing on the owner's behalf.
# ---------------------------------------------------------------------------


def test_admin_shares_another_users_item_on_the_owner_endpoint(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        admin_peer = AdditivePeer(owner="bob", role="org_admin")
        # Bob is a member of the target group, so the share can work.
        admin_peer.overrides["sharing/rest/community/users/bob"] = lambda request: ok(
            {
                "username": "bob",
                "fullName": "Synthetic",
                "groups": [
                    {**admin_peer.group, "userMembership": {"username": "bob", "memberType": "member"}}
                ],
                "privileges": [],
            }
        )
        route_outbound(monkeypatch, admin_peer)
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            identifier = await preview_id(client)
            applied = await apply(client, identifier)
            assert applied.status_code == 200, applied.text
            assert applied.json()["native_receipt"] == "accepted"
            assert applied.json()["recheck"] == "verified"
            assert admin_peer.groups == [GROUP]
            assert len(admin_peer.posts(admin_peer.share_path("bob"))) == 1
            assert admin_peer.posts(admin_peer.share_path("alice")) == []
            assert await counts(app) == (0, 2, 0)

    asyncio.run(run())


def test_admin_preview_apply_and_recovery_report_the_admin_context(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def run() -> None:
        admin_peer = AdditivePeer(owner="bob", role="org_admin")
        # Bob is a member of the target group, so the share can work.
        admin_peer.overrides["sharing/rest/community/users/bob"] = lambda request: ok(
            {
                "username": "bob",
                "fullName": "Synthetic",
                "groups": [
                    {**admin_peer.group, "userMembership": {"username": "bob", "memberType": "member"}}
                ],
                "privileges": [],
            }
        )
        route_outbound(monkeypatch, admin_peer)
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 201, response.text
            preview = response.json()
            assert preview["is_admin"] is True
            assert preview["admin_note"] == "Acting as Portal Administrator on behalf of bob."
            applied = await apply(client, preview["id"])
            assert applied.status_code == 200, applied.text
            result = applied.json()
            assert result["native_receipt"] == "accepted" and result["recheck"] == "verified"
            assert result["request"]["is_admin"] is True
            assert result["request"]["admin_note"] == "Acting as Portal Administrator on behalf of bob."
            # The stored record keeps the context: a later status read and
            # the recovery preview name the same administrator context.
            saved = (await client.get(PREFIX + "/requests/" + preview["id"])).json()
            assert saved["is_admin"] is True
            assert saved["admin_note"] == "Acting as Portal Administrator on behalf of bob."
            recovered = await client.post(
                PREFIX + f"/requests/{preview['id']}/recovery",
                headers=mutation(await csrf(client)),
            )
            assert recovered.status_code == 201, recovered.text
            recovery_preview = recovered.json()
            assert recovery_preview["operation"] == "unshare"
            assert recovery_preview["is_admin"] is True
            assert recovery_preview["admin_note"] == "Acting as Portal Administrator on behalf of bob."

    asyncio.run(run())


def test_publisher_sharing_another_users_item_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        peer = AdditivePeer(owner="bob", role="org_publisher")
        route_outbound(monkeypatch, peer)
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            peer.calls.clear()
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 409, response.text
            assert response.json()["code"] == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
            assert peer.posts(peer.share_path("bob")) == []
            assert peer.posts(peer.share_path("alice")) == []
            assert await counts(app) == (0, 0, 0)

    asyncio.run(run())


def test_admin_share_refuses_when_the_owner_is_not_a_group_member(monkeypatch: pytest.MonkeyPatch) -> None:
    async def run() -> None:
        # No profile override for bob: Portal reports no groups for him.
        peer = AdditivePeer(owner="bob", role="org_admin")
        route_outbound(monkeypatch, peer)
        async with app_scope() as (app, _, _), browser(app) as client:
            await sign_in(client)
            response = await post(client, PREFIX + "/previews", BODY)
            assert response.status_code == 409, response.text
            body = response.json()
            assert body["code"] == "GROUP_SHARING_OWNER_NOT_GROUP_MEMBER"
            assert "bob" in body["detail"] and "Planning" in body["detail"]
            assert "Add the owner to the group first" in body["detail"]
            assert peer.posts(peer.share_path("bob")) == []

    asyncio.run(run())


# ---------------------------------------------------------------------------
# Store: fence release is only for a completed accepted share.
# ---------------------------------------------------------------------------


def test_release_fence_only_for_a_completed_accepted_share(tmp_path: Path) -> None:
    async def run() -> None:
        path = tmp_path / "sharing.sqlite3"
        async with storage(path) as (store, _clock, _database):
            preview, claim = await claimed(store)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            assert await store.fenced(ALICE, ITEM) is True
            await store.release_fence(ALICE, ITEM, claim.id)
            assert await store.fenced(ALICE, ITEM) is False
            for item_id, receipt in (("d" * 32, "refused"), ("e" * 32, "unknown")):
                preview, claim = await claimed(store, item_id=item_id)
                intent = await store.record_intent(claim, confirm=allow)
                await store.complete(intent, receipt)
                await store.release_fence(ALICE, item_id, claim.id)
                assert await store.fenced(ALICE, item_id) is True
            # An in-flight intent is not completed, so it never releases.
            preview, claim = await claimed(store, item_id="f" * 32)
            await store.record_intent(claim, confirm=allow)
            await store.release_fence(ALICE, "f" * 32, claim.id)
            assert await store.fenced(ALICE, "f" * 32) is True
            # A wrong action id releases nothing.
            await store.release_fence(ALICE, "d" * 32, "1" * 32)
            assert await store.fenced(ALICE, "d" * 32) is True

    asyncio.run(run())


def test_unshare_claim_recreates_a_released_fence(tmp_path: Path) -> None:
    async def run() -> None:
        path = tmp_path / "sharing.sqlite3"
        async with storage(path) as (store, _clock, _database):
            preview, claim = await claimed(store)
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            await store.release_fence(ALICE, ITEM, claim.id)
            assert await store.fenced(ALICE, ITEM) is False
            unshare = original(operation="unshare", before_groups=(GROUP,), recovery_of=claim.id)
            preview = await store.create_preview(ALICE, SESSION, unshare, confirm=allow)
            claim = await store.claim(ALICE, SESSION, preview.id, unshare, confirmed=True, confirm=allow)
            assert await store.fenced(ALICE, ITEM) is True
            intent = await store.record_intent(claim, confirm=allow)
            await store.complete(intent, "accepted")
            assert await store.fenced(ALICE, ITEM) is False

    asyncio.run(run())
