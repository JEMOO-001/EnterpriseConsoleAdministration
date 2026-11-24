"""Synthetic native evidence only; no route, mutation, Console grant or live Portal."""

import asyncio
import copy
import json
from contextlib import asynccontextmanager
from dataclasses import asdict
from datetime import UTC, datetime, timedelta

import httpx
import pytest

from app.clients.sharing import PortalAuthenticationError, SharingError
from app.content.sharing_authority import SharingEvidenceReader
from app.core.clock import Clock
from app.inventory.client import InventoryClient
from app.operations.policy import OperationsError
from app.operations.records import Actor
from tests.test_inventory_client import PORTAL, PORTAL_TOKEN, REFERER, Session

ITEM, GROUP, ORG = "a" * 32, "b" * 32, "org_example"
ACTOR = Actor(PORTAL.base_url, "alice")
SECRET = "native-private-sentinel-no-export"
PREFIX = "/portal/sharing/rest/"
PATHS = (
    PREFIX + "portals/self",
    PREFIX + "community/self",
    PREFIX + f"content/users/alice/items/{ITEM}",
    PREFIX + f"community/groups/{GROUP}",
)


class ManualClock(Clock):
    def __init__(self):
        self.wall = datetime(2026, 10, 25, 8, tzinfo=UTC)
        self.mono = 100.0

    def now(self):
        return self.wall

    def monotonic(self):
        return self.mono


class Peer:
    def __init__(self, change=None):
        self.seen = []
        self.round = 0
        self.change = change

    async def __call__(self, request):
        self.seen.append(request)
        assert request.method == "GET" and request.url.host == "portal.example"
        path = request.url.path
        assert path in PATHS
        if path == PATHS[0]:
            self.round += 1
        bodies = {
            PATHS[0]: {"id": ORG},
            PATHS[1]: {
                "username": "alice",
                "orgId": ORG,
                "disabled": False,
                "role": "org_publisher",
                "privileges": ["portal:user:shareToGroup"],
            },
            PATHS[2]: {
                "item": {
                    "id": ITEM,
                    "owner": "alice",
                    "title": "Private map",
                    "type": "Web Map",
                    "modified": 100,
                    "typeKeywords": ["Web Map"],
                    "access": "private",
                    "itemControl": "admin",
                    "protected": False,
                    "description": SECRET,
                    "url": "https://attacker.test/private?token=" + SECRET,
                },
                "sharing": {"access": "private", "groups": []},
            },
            PATHS[3]: {
                "id": GROUP,
                "orgId": ORG,
                "title": "Planning",
                "owner": "bob",
                "modified": 100,
                "access": "org",
                "userMembership": {"username": "alice", "memberType": "member"},
                "isViewOnly": False,
                "isReadOnly": False,
                "leavingDisallowed": False,
                "capabilities": [],
                "membershipAccess": "org",
                "description": SECRET,
            },
        }
        body = copy.deepcopy(bodies[path])
        if self.change:
            result = self.change(path, body, self.round)
            if asyncio.iscoroutine(result):
                await result
        return httpx.Response(200, json=body)


@asynccontextmanager
async def scope(peer, *, clock=None, current=None, gate=None):
    session = Session()
    async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
        http.cookies.set("upstream", SECRET)
        client = InventoryClient(http, PORTAL, session.lease, REFERER, gate or asyncio.Semaphore(2))
        reader = SharingEvidenceReader(client, current or session.lease.confirm, clock=clock)
        yield reader, session


def test_repeated_exact_owner_evidence_has_eight_fixed_gets_and_no_raw_body_projection():
    async def run():
        peer = Peer()
        async with scope(peer) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP)
            evidence.confirm_current()
            assert evidence.snapshot.item.id == ITEM
            assert evidence.snapshot.group.id == GROUP
            assert len(evidence.fingerprint) == 64
            assert evidence.checked_at.tzinfo is not None
            assert SECRET not in json.dumps(asdict(evidence.snapshot))
            assert SECRET not in repr(evidence) and "alice" not in repr(evidence)
        assert [request.url.path for request in peer.seen] == [*PATHS, *PATHS]
        for request in peer.seen:
            assert dict(request.url.params) == {"f": "json"}
            assert request.headers["x-esri-authorization"] == f"Bearer {PORTAL_TOKEN}"
            assert not request.headers.get("cookie")
            assert not request.content

    asyncio.run(run())


@pytest.mark.parametrize(
    "change",
    [
        {"capabilities": None},
        {"capabilities": ["updateItemControl"]},
        {"capabilities": ["distributed"]},
        {"capabilities": ["future-capability"]},
        {"membershipAccess": None},
        {"membershipAccess": "collaboration"},
        {"isReadOnly": True},
        {"leavingDisallowed": True},
        {"isViewOnly": True},
        {"orgId": "foreign"},
        {"modified": True},
        {"modified": 2**53},
        {"userMembership": {"username": "Alice", "memberType": "member"}},
        {"userMembership": {"username": "alice", "memberType": "none"}},
    ],
)
def test_unusable_special_or_unknown_group_evidence_never_becomes_ordinary(change):
    def modify(path, body, _):
        if path == PATHS[3]:
            for key, value in change.items():
                if value is None:
                    body.pop(key, None)
                else:
                    body[key] = value

    async def run():
        peer = Peer(modify)
        async with scope(peer) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
            assert "denied" not in error.value.message.lower()
        assert len(peer.seen) == 4

    asyncio.run(run())


@pytest.mark.parametrize(
    "part,changes",
    [
        ("item", {"owner": "Alice"}),
        ("item", {"type": "Scene Service"}),
        ("item", {"type": "Web Scene"}),
        ("item", {"access": "public"}),
        ("item", {"protected": True}),
        ("item", {"classification": {"classification": "Confidential"}}),
        ("item", {"modified": 2**53}),
        ("item", {"title": "bad\ud800"}),
        ("sharing", {"access": "org"}),
    ],
)
def test_item_owner_link_cannot_substitute_broader_sharing_or_unusable_item_metadata(part, changes):
    def modify(path, body, _):
        if path == PATHS[2]:
            body[part].update(changes)

    async def run():
        peer = Peer(modify)
        async with scope(peer) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
        # The four reads are issued together, so the group read runs even though
        # the item body is what refuses the candidate.
        assert len(peer.seen) == 4

    asyncio.run(run())


@pytest.mark.parametrize(
    "item_type",
    [
        "Web Map",
        "Web Mapping Application",
        "Feature Service",
        "Map Service",
        "Image Service",
        "Vector Tile Service",
    ],
)
def test_layer_and_service_item_types_are_verified_candidates_like_web_maps(item_type):
    def modify(path, body, _):
        if path == PATHS[2]:
            body["item"]["type"] = item_type
            body["item"]["typeKeywords"] = [item_type]

    async def run():
        peer = Peer(modify)
        async with scope(peer) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP)
            evidence.confirm_current()
            assert evidence.snapshot.item.kind == item_type
            assert evidence.snapshot.item.id == ITEM

    asyncio.run(run())


@pytest.mark.parametrize(
    "part,changes",
    [
        ("item", {"type": "Feature Service", "typeKeywords": ["Hosted Service", "Feature Service"]}),
        ("item", {"type": "Map Service", "typeKeywords": ["Hosted Service", "Map Service"]}),
        ("item", {"type": "Image Service", "typeKeywords": ["Hosted Service", "Image Service"]}),
    ],
)
def test_hosted_service_items_are_verified_candidates_like_referenced_ones(part, changes):
    # Hosted services admitted 2026-11-16 by the maintainer's explicit approval: they
    # go through exactly the same governed path as a referenced service.
    def modify(path, body, _):
        if path == PATHS[2]:
            body[part].update(changes)

    async def run():
        peer = Peer(modify)
        async with scope(peer) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP)
            evidence.confirm_current()
            assert evidence.snapshot.item.kind == changes["type"]
            assert evidence.snapshot.item.id == ITEM

    asyncio.run(run())


@pytest.mark.parametrize(
    "part,changes",
    [
        ("item", {"type": "Web Map", "typeKeywords": ["Distributed Collaboration", "Web Map"]}),
        (
            "item",
            {"type": "Feature Service", "typeKeywords": ["Distributed Collaboration", "Feature Service"]},
        ),
    ],
)
def test_distributed_collaboration_items_stay_unverified(part, changes):
    # Kept excluded: those items are shared via collaboration, a different
    # mechanism, not the governed owner share endpoint.
    def modify(path, body, _):
        if path == PATHS[2]:
            body[part].update(changes)

    async def run():
        peer = Peer(modify)
        async with scope(peer) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"

    asyncio.run(run())


@pytest.mark.parametrize(
    "access,sharing_access",
    [("shared", "shared"), ("private", "private"), ("private", "shared")],
)
def test_unshare_evidence_accepts_an_item_shared_with_exactly_the_target_group(access, sharing_access):
    def share_it(path, body, _):
        if path == PATHS[2]:
            body["item"]["access"] = access
            body["sharing"] = {"access": sharing_access, "groups": [GROUP]}

    async def run():
        async with scope(Peer(share_it)) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP, "unshare")
            assert evidence.snapshot.item.groups == (GROUP,)
            # The same observed state is not a share candidate: it is already shared.
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_ALREADY_SHARED"
            assert error.value.status == 409
            assert error.value.message == "This item is already shared with the selected group."

    asyncio.run(run())


@pytest.mark.parametrize(
    "part,changes",
    [
        ("sharing", {"groups": []}),
        ("sharing", {"groups": ["c" * 32]}),
        ("sharing", {"access": "org", "groups": [GROUP]}),
        ("item", {"access": "org"}),
    ],
)
def test_unshare_evidence_refuses_any_other_observed_group_list(part, changes):
    def share_it(path, body, _):
        if path == PATHS[2]:
            body["item"]["access"] = "shared"
            body["sharing"] = {"access": "shared", "groups": [GROUP]}
            body[part].update(changes)

    async def run():
        peer = Peer(share_it)
        async with scope(peer) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP, "unshare")
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
        # The item read itself refused the candidate, but the group read was
        # already issued with the other three before any body was parsed.
        assert len(peer.seen) == 4

    asyncio.run(run())


@pytest.mark.parametrize("resource", ["organization", "privileges", "item", "group"])
def test_changed_current_evidence_between_complete_reads_is_withheld(resource):
    def modify(path, body, round_number):
        if round_number != 2:
            return
        if resource == "organization" and path == PATHS[0]:
            body["id"] = "another_org"
        if resource == "privileges" and path == PATHS[1]:
            body["privileges"].append("portal:user:shareToOrg")
        if resource == "item" and path == PATHS[2]:
            body["item"]["modified"] = 101
        if resource == "group" and path == PATHS[3]:
            body["modified"] = 101

    async def run():
        peer = Peer(modify)
        async with scope(peer) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
        assert 5 <= len(peer.seen) <= 8

    asyncio.run(run())


@pytest.mark.parametrize(
    "changes",
    [
        {"username": "Alice"},
        {"disabled": True},
        {"disabled": None},
        {"orgId": "foreign"},
        {"privileges": []},
        {"privileges": ["portal:admin:updateItems"]},
    ],
)
def test_role_name_or_cached_signin_does_not_replace_current_principal_privileges(changes):
    def modify(path, body, _):
        if path == PATHS[1]:
            body.update(changes)
            body["role"] = "org_admin"

    async def run():
        async with scope(Peer(modify)) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"

    asyncio.run(run())


def test_view_only_group_accepts_current_matching_owner_but_not_an_inconsistent_owner_label():
    def modify(path, body, _):
        if path == PATHS[3]:
            body.update(owner="alice", isViewOnly=True)
            body["userMembership"]["memberType"] = "owner"

    async def run():
        async with scope(Peer(modify)) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP)
            assert evidence.snapshot.group.caller_membership == "owner"
            assert evidence.snapshot.group.view_only is True

        def inconsistent(path, body, round_number):
            modify(path, body, round_number)
            if path == PATHS[3]:
                body["owner"] = "bob"

        async with scope(Peer(inconsistent)) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"

    asyncio.run(run())


@pytest.mark.parametrize(
    "actor,item,group",
    [
        (Actor("https://foreign.example/portal", "alice"), ITEM, GROUP),
        (ACTOR, "../items", GROUP),
        (ACTOR, ITEM, GROUP.upper()),
        (Actor(PORTAL.base_url, "../alice"), ITEM, GROUP),
    ],
)
def test_foreign_actor_or_unsafe_selection_refuses_before_first_request(actor, item, group):
    async def run():
        peer = Peer()
        async with scope(peer) as (reader, _):
            with pytest.raises(OperationsError):
                await reader.observe(actor, item, group)
        assert peer.seen == []

    asyncio.run(run())


def test_native_signout_after_the_last_read_withholds_all_evidence_and_old_fence():
    async def run():
        peer = Peer()
        async with scope(peer) as (reader, session):
            first = await reader.observe(ACTOR, ITEM, GROUP)

            def sign_out(path, body, round_number):
                if path == PATHS[3] and round_number == 4:
                    session.sign_out()

            peer.change = sign_out
            with pytest.raises(PortalAuthenticationError):
                await reader.observe(ACTOR, ITEM, GROUP)
            with pytest.raises(PortalAuthenticationError):
                first.confirm_current()
        assert len(peer.seen) == 16

    asyncio.run(run())


@pytest.mark.parametrize("axis", ["wall", "monotonic", "backward", "nan"])
def test_freshness_expires_from_first_read_and_cannot_be_restored_by_clock_reversal(axis):
    async def run():
        clock = ManualClock()
        async with scope(Peer(), clock=clock) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP)
            if axis == "wall":
                clock.wall += timedelta(seconds=15)
            elif axis == "monotonic":
                clock.mono += 15
            elif axis == "backward":
                clock.wall -= timedelta(microseconds=1)
            else:
                clock.mono = float("nan")
            with pytest.raises(OperationsError) as error:
                evidence.confirm_current()
            assert error.value.code == "GROUP_SHARING_EVIDENCE_STALE"
            clock.wall, clock.mono = evidence.checked_at, 100.0
            with pytest.raises(OperationsError):
                evidence.confirm_current()

    asyncio.run(run())


def test_observation_clock_loss_and_gate_waiting_session_loss_refuse_without_an_extra_read():
    async def run():
        clock = ManualClock()

        def move_clock(path, body, round_number):
            if path == PATHS[3] and round_number == 2:
                clock.wall += timedelta(seconds=15)

        async with scope(Peer(move_clock), clock=clock) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_STALE"

        peer, gate = Peer(), asyncio.Semaphore(0)
        async with scope(peer, gate=gate) as (reader, session):
            task = asyncio.create_task(reader.observe(ACTOR, ITEM, GROUP))
            await asyncio.sleep(0)
            session.sign_out()
            gate.release()
            with pytest.raises(PortalAuthenticationError):
                await task
        assert peer.seen == []

    asyncio.run(run())


def test_own_deadline_is_distinct_from_unrelated_raw_timeout(monkeypatch):
    async def run():
        async def slow(path, body, round_number):
            await asyncio.sleep(0.05)

        async with scope(Peer(slow)) as (reader, _):
            monkeypatch.setattr(reader, "DEADLINE_SECONDS", 0.01)
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.status == 504
            assert error.value.code == "GROUP_SHARING_EVIDENCE_TIMEOUT"
        async with scope(Peer()) as (reader, _):

            async def unrelated(*args):
                raise TimeoutError(SECRET)

            monkeypatch.setattr(reader, "_snapshot", unrelated)
            with pytest.raises(TimeoutError):
                await reader.observe(ACTOR, ITEM, GROUP)

    asyncio.run(run())


def test_cancelled_observation_stops_and_no_mutation_or_followup_read_is_started():
    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def wait(path, body, round_number):
            entered.set()
            await release.wait()

        peer = Peer(wait)
        async with scope(peer) as (reader, _):
            task = asyncio.create_task(reader.observe(ACTOR, ITEM, GROUP))
            await entered.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
        # At most the one in-flight snapshot's four reads started; cancellation
        # stops the second snapshot, but up to the gate's two concurrent reads
        # may already have entered before the cancel lands.
        assert len(peer.seen) <= 4

    asyncio.run(run())


@pytest.mark.parametrize("failure", ["native_token", "gateway"])
def test_native_authentication_ends_session_but_unreadable_native_evidence_stays_unverified(failure):
    async def run():
        seen = []

        async def handler(request):
            seen.append(request)
            if failure == "native_token":
                return httpx.Response(200, json={"error": {"code": 498, "message": SECRET}})
            return httpx.Response(503, text=SECRET)

        async with scope(handler) as (reader, session):
            expected = PortalAuthenticationError if failure == "native_token" else OperationsError
            with pytest.raises(expected) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert SECRET not in str(error.value)
            if failure == "native_token":
                assert not session.live
            else:
                assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
                assert session.live
        # The four reads race: the first failure cancels the rest, but the
        # gate already admitted up to two, so the exact count is not fixed.
        assert 1 <= len(seen) <= 4

    asyncio.run(run())


@pytest.mark.parametrize(
    "variant", ["organization", "principal", "capabilities", "escaped_key", "nan", "overflow"]
)
def test_ambiguous_or_nonfinite_native_json_never_produces_sharing_evidence(variant):
    async def run():
        peer = Peer()

        async def raw(request):
            response = await peer(request)
            if variant in ("organization", "escaped_key") and request.url.path == PATHS[0]:
                anchor = b'"id":"org_example"'
                prefix = b'"id":"foreign",' if variant == "organization" else b'"\\u0069d":"foreign",'
            elif variant == "principal" and request.url.path == PATHS[1]:
                anchor, prefix = b'"disabled":false', b'"disabled":true,'
            elif variant == "capabilities" and request.url.path == PATHS[3]:
                anchor, prefix = b'"capabilities":[]', b'"capabilities":["updateItemControl"],'
            elif variant in ("nan", "overflow") and request.url.path == PATHS[0]:
                anchor = b'"id":"org_example"'
                prefix = b'"unused":NaN,' if variant == "nan" else b'"unused":1e999,'
            else:
                return response
            assert response.content.count(anchor) == 1
            return httpx.Response(200, content=response.content.replace(anchor, prefix + anchor))

        async with scope(raw) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
            assert SECRET not in error.value.message
        assert all(request.method == "GET" for request in peer.seen)

    asyncio.run(run())


def test_finite_unused_native_numeric_metadata_remains_usable():
    async def run():
        peer = Peer()

        async def finite(request):
            response = await peer(request)
            return httpx.Response(200, content=response.content[:-1] + b',"unused":1.25}')

        async with scope(finite) as (reader, _):
            evidence = await reader.observe(ACTOR, ITEM, GROUP)
            assert evidence.snapshot.item.id == ITEM
        assert len(peer.seen) == 8

    asyncio.run(run())


def test_strict_mode_survives_confirmation_clones_without_changing_default_inventory_reads():
    async def run():
        session = Session()

        async def ambiguous(request):
            return httpx.Response(200, content=b'{"observed":1,"observed":2}')

        async with httpx.AsyncClient(transport=httpx.MockTransport(ambiguous)) as http:
            client = InventoryClient(http, PORTAL, session.lease, REFERER, asyncio.Semaphore(2))
            arguments = (("sharing", "rest", "portals", "self"), "sharing/rest/portals/self")
            ordinary = await client.portal_read(*arguments)
            assert ordinary.body == {"observed": 2}
            strict = client.with_confirmation(session.lease.confirm, strict_json=True)
            nested = strict.with_confirmation(session.lease.confirm)
            with pytest.raises(SharingError) as error:
                await nested.portal_read(*arguments)
            assert error.value.code == "INVALID_RESPONSE"
            assert session.live

    asyncio.run(run())


def test_flat_owner_link_example_without_explicit_wrapped_sharing_is_not_substituted():
    def flat(path, body, _):
        if path == PATHS[2]:
            item = body.pop("item")
            body.pop("sharing")
            body.update(item)

    async def run():
        peer = Peer(flat)
        async with scope(peer) as (reader, _):
            with pytest.raises(OperationsError) as error:
                await reader.observe(ACTOR, ITEM, GROUP)
            assert error.value.code == "GROUP_SHARING_EVIDENCE_UNVERIFIED"
        # All four reads are issued before the flat item body is parsed.
        assert len(peer.seen) == 4

    asyncio.run(run())


def test_snapshot_reads_each_wave_concurrently():
    """Each snapshot reads the portal and operator together, then the item
    and group together: the item read needs the owner's user-content path,
    which for an administrator is only known after the operator read
    establishes the role. A wave that ran its reads one at a time would
    deadlock on the first read instead. The gate is widened to four so it
    cannot serialize the reads under test.
    """

    async def run():
        entered: dict[tuple[int, int], set[str]] = {}
        release: dict[tuple[int, int], asyncio.Event] = {}

        async def barrier(path, body, round_number):
            wave = 1 if path in PATHS[:2] else 2
            key = (round_number, wave)
            entered.setdefault(key, set()).add(path)
            event = release.setdefault(key, asyncio.Event())
            if len(entered[key]) == 2:
                event.set()
            await asyncio.wait_for(event.wait(), 5)

        peer = Peer(barrier)
        async with scope(peer, gate=asyncio.Semaphore(4)) as (reader, _):
            evidence = await asyncio.wait_for(reader.observe(ACTOR, ITEM, GROUP), 10)
            assert evidence.snapshot.item.id == ITEM
        assert entered[(1, 1)] == set(PATHS[:2]) and entered[(1, 2)] == set(PATHS[2:])
        assert entered[(2, 1)] == set(PATHS[:2]) and entered[(2, 2)] == set(PATHS[2:])
        assert len(peer.seen) == 8

    asyncio.run(run())
