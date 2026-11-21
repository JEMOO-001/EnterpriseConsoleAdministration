import asyncio

import httpx
import pytest
from fastapi import FastAPI

from app.access.user_trace_models import UserAccessTrace, UserTraceStep
from app.access.user_trace_service import UserAccessTraceService
from tests.test_access import (
    APP,
    G1,
    G2,
    ORG,
    OWNED,
    PRIVATE,
    SECRETS,
    SHARED,
    FakePortal,
    Lease,
    browser,
    factory,
    group,
    item,
    profile,
    scenario,
    shares,
    sign_in,
)


async def trace(portal: FakePortal, username: str) -> UserAccessTrace:
    async with httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http:
        access = factory(http).for_session(Lease()).access
        return await UserAccessTraceService(access).trace(APP, username)


@pytest.fixture
def portal(monkeypatch: pytest.MonkeyPatch) -> FakePortal:
    fake = FakePortal()
    real_client = httpx.AsyncClient

    def mocked_client(**options: object) -> httpx.AsyncClient:
        options.setdefault("transport", httpx.MockTransport(fake))
        return real_client(**options)

    monkeypatch.setattr("app.main.httpx.AsyncClient", mocked_client)
    return fake


def by_key(report: UserAccessTrace, key: str) -> UserTraceStep:
    return next(step for step in report.steps if step.node_key == key)


def test_user_with_group_access_reaches_the_item_and_its_dependencies() -> None:
    fake = FakePortal()
    fake.application(item(SHARED, "shared"), item(ORG, "org"))
    fake.shares[SHARED] = shares(other=[group(G1)])
    fake.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(trace(fake, "bob"))

    assert (report.verdict, report.cut_node_key, report.cut_title) == ("can_reach", None, None)
    assert report.username == "bob"
    root = by_key(report, APP)
    assert (root.access, root.how, root.depth) == ("allows", "everyone", 0)
    assert root.sentence == "bob can open Item a: it is shared with everyone."
    shared = by_key(report, SHARED)
    assert (shared.access, shared.how) == ("allows", "group")
    assert [entry.id for entry in shared.matched_groups] == [G1]
    assert shared.sentence == (
        "bob can open Item b: it is shared with the Group 1 group, and bob is a member."
    )
    assert by_key(report, ORG).how == "org"
    assert all(step.is_cut is False for step in report.steps)
    assert not any(secret in report.model_dump_json() for secret in SECRETS)


def test_user_with_no_access_is_blocked_at_the_item() -> None:
    fake = FakePortal()
    fake.items[APP] = item(APP, "private")
    fake.application(item(SHARED, "shared"))
    fake.shares[SHARED] = shares(other=[group(G1)])
    fake.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(trace(fake, "bob"))

    assert (report.verdict, report.cut_node_key) == ("blocked", APP)
    assert report.cut_title == "Item a"
    root = by_key(report, APP)
    assert (root.access, root.how, root.is_cut) == ("none", "none", True)
    assert root.sentence == (
        "bob cannot reach Item a through sharing: no sharing route was found for bob. "
        "This is where the flow cuts."
    )
    assert root.next_step == "Share Item a with a group bob belongs to."
    assert by_key(report, SHARED).is_cut is False


def test_user_blocked_at_a_dependency_keeps_the_item_reachable() -> None:
    fake = FakePortal()
    fake.application(item(SHARED, "shared"))
    fake.shares[SHARED] = shares(other=[group(G2)])
    fake.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(trace(fake, "bob"))

    assert (report.verdict, report.cut_node_key) == ("blocked", SHARED)
    assert by_key(report, APP).access == "allows"
    blocked = by_key(report, SHARED)
    assert (blocked.access, blocked.how, blocked.is_cut) == ("none", "none", True)
    assert blocked.sentence.endswith("This is where the flow cuts.")
    assert blocked.next_step == (
        "Add bob to one of the groups Item b is shared with, "
        "or share Item b with a group bob already belongs to."
    )


def test_shared_item_with_an_unshared_dependency_cuts_at_the_dependency() -> None:
    fake = FakePortal()
    fake.items[APP] = item(APP, "shared")
    fake.application(item(PRIVATE, "private", owner="owner1"))
    fake.shares[APP] = shares(other=[group(G1)])
    fake.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(trace(fake, "bob"))

    assert (report.verdict, report.cut_node_key) == ("blocked", PRIVATE)
    assert by_key(report, APP).how == "group"
    assert by_key(report, PRIVATE).next_step == "Share Item d with a group bob belongs to."


def test_org_item_with_a_private_dependency_cuts_at_the_dependency() -> None:
    fake = FakePortal()
    fake.items[APP] = item(APP, "org")
    fake.application(item(PRIVATE, "private", owner="owner1"))
    fake.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(trace(fake, "bob"))

    assert (report.verdict, report.cut_node_key) == ("blocked", PRIVATE)
    assert (by_key(report, APP).access, by_key(report, APP).how) == ("allows", "org")
    assert by_key(report, PRIVATE).access == "none"


def test_owner_reaches_their_own_item_directly() -> None:
    fake = FakePortal()
    fake.application(item(OWNED, "private", owner="bob"))

    report = asyncio.run(trace(fake, "bob"))

    owned = by_key(report, OWNED)
    assert (owned.access, owned.how) == ("allows", "direct")
    assert owned.sentence == "bob owns Item e, so bob can open it."
    assert (report.verdict, report.cut_node_key) == ("can_reach", None)


def test_unavailable_dependency_leaves_the_trace_incomplete_without_a_cut() -> None:
    fake = FakePortal()
    fake.application(item(SHARED, "shared"))
    fake.shares[SHARED] = shares(other=[group(G1)])
    fake.data[APP]["missing"] = {"itemId": OWNED}  # OWNED is never added to the portal.
    fake.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(trace(fake, "bob"))

    missing = by_key(report, OWNED)
    assert (missing.access, missing.how) == ("unknown", "unknown")
    assert "did not show this item" in missing.sentence
    assert (report.verdict, report.cut_node_key) == ("incomplete", None)


def test_uninspectable_item_configuration_keeps_the_trace_incomplete() -> None:
    fake = FakePortal()
    fake.items[APP] = item(APP, "public", item_type="PDF")

    report = asyncio.run(trace(fake, "bob"))

    assert by_key(report, APP).access == "allows"
    assert (report.verdict, report.cut_node_key) == ("incomplete", None)


def test_unreported_memberships_stay_unknown_instead_of_a_cut() -> None:
    fake = FakePortal()
    fake.application(item(SHARED, "shared"))
    fake.shares[SHARED] = shares(other=[group(G1)])
    body = profile("bob", None)
    del body["groups"]
    fake.profiles["bob"] = body

    report = asyncio.run(trace(fake, "bob"))

    shared = by_key(report, SHARED)
    assert (shared.access, shared.how) == ("unknown", "unknown")
    assert "account or memberships" in shared.sentence
    assert (report.verdict, report.cut_node_key) == ("incomplete", None)


def test_org_mismatch_with_no_group_match_is_a_cut() -> None:
    fake = FakePortal()
    fake.application(item(ORG, "org"))
    fake.shares[ORG] = shares(other=[group(G1)])
    fake.profiles["bob"] = profile("bob", [group(G2)], orgId="org2")

    report = asyncio.run(trace(fake, "bob"))

    assert (report.verdict, report.cut_node_key) == ("blocked", ORG)
    assert by_key(report, ORG).next_step.startswith("Share Item c with a group bob belongs to")


def test_disabled_account_makes_an_otherwise_clear_trace_incomplete() -> None:
    fake = FakePortal()
    fake.application(item(SHARED, "shared"))
    fake.shares[SHARED] = shares(other=[group(G1)])
    fake.profiles["bob"] = profile("bob", [group(G1)], disabled=True)

    report = asyncio.run(trace(fake, "bob"))

    assert report.verdict == "incomplete"
    assert report.cut_node_key is None
    assert any("disabled" in note for note in report.limitations)


async def _public_host(_host: str) -> list[str] | None:
    """Stub DNS for the probe: every test host resolves to one public address."""
    return ["93.184.216.34"]


def test_external_url_dependency_that_does_not_answer_cuts_the_trace(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A probed external address that does not answer is Blocked, and the flow cuts there.

    The fake Portal answers the probe with an ArcGIS error for the unknown
    service, so the probe is blocked. The cut is a service problem, not a
    sharing problem: the step's sentence and next step say so.
    """
    monkeypatch.setattr("app.dependencies.probe_service._resolve_public", _public_host)
    fake = FakePortal()
    fake.application(item(SHARED, "shared"))
    fake.data[APP]["operationalLayers"] = [{"url": "https://external.test/FeatureServer/0"}]
    fake.shares[SHARED] = shares(other=[group(G1)])
    fake.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(trace(fake, "bob"))

    external = next(step for step in report.steps if step.kind == "url")
    assert (external.access, external.how, external.is_cut) == ("none", "unknown", True)
    assert "did not answer when checked" in external.sentence
    assert "Sharing is not the cause" in external.next_step
    assert (report.verdict, report.cut_node_key) == ("blocked", external.node_key)


def test_external_url_dependency_that_answers_is_reachable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A probed external address that answers is Responding, and the trace can reach."""
    monkeypatch.setattr("app.dependencies.probe_service._resolve_public", _public_host)
    fake = FakePortal()
    fake.application(item(SHARED, "shared"))
    fake.data[APP]["operationalLayers"] = [{"url": "https://external.test/FeatureServer/0"}]
    fake.overrides["/FeatureServer/0"] = lambda request: httpx.Response(
        200, json={"currentVersion": 10.81}
    )
    fake.shares[SHARED] = shares(other=[group(G1)])
    fake.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(trace(fake, "bob"))

    external = next(step for step in report.steps if step.kind == "url")
    assert (external.access, external.how, external.is_cut) == ("allows", "unknown", False)
    assert "answered when checked" in external.sentence
    assert (report.verdict, report.cut_node_key) == ("can_reach", None)


def test_trace_endpoint_returns_the_trace_for_a_signed_in_operator(portal: FakePortal) -> None:
    fake = portal
    fake.application(item(SHARED, "shared"), item(ORG, "org"))
    fake.shares[SHARED] = shares(other=[group(G1)])
    fake.profiles["bob"] = profile("bob", [group(G1)])

    async def test(app: FastAPI) -> None:
        async with browser(app) as client:
            await sign_in(client, "alice")
            response = await client.get(f"/api/access/{APP}/user-trace", params={"username": "bob"})
        assert response.status_code == 200
        body = response.json()
        assert body["scope"] == "Signed-in Portal user alice"
        assert (body["verdict"], body["username"], body["cut_node_key"]) == (
            "can_reach",
            "bob",
            None,
        )
        assert [row["how"] for row in body["steps"] if row["node_key"] == APP] == ["everyone"]
        assert {row["node_key"]: row["how"] for row in body["steps"]} == {
            APP: "everyone",
            SHARED: "group",
            ORG: "org",
        }
        assert body["effective_access_tested"] is False
        assert not any(secret in response.text for secret in SECRETS)

    scenario(test)


@pytest.mark.parametrize("username", ["a/b", "..", "a?b"])
def test_trace_endpoint_rejects_invalid_usernames_before_any_portal_read(
    portal: FakePortal, username: str
) -> None:
    fake = portal
    fake.application(item(SHARED, "shared"))

    async def test(app: FastAPI) -> None:
        async with browser(app) as client:
            await sign_in(client, "alice")
            response = await client.get(f"/api/access/{APP}/user-trace", params={"username": username})
            assert (response.status_code, response.json()) == (
                422,
                {"detail": "Enter a valid Portal username.", "code": "INVALID_INPUT"},
            )
        assert fake.reads() == []

    scenario(test)


def test_trace_endpoint_requires_a_username(portal: FakePortal) -> None:
    fake = portal
    fake.application(item(SHARED, "shared"))

    async def test(app: FastAPI) -> None:
        async with browser(app) as client:
            await sign_in(client, "alice")
            assert (await client.get(f"/api/access/{APP}/user-trace")).status_code == 422
        assert fake.reads() == []

    scenario(test)


def test_anonymous_trace_reports_nothing_checked(portal: FakePortal) -> None:
    fake = portal
    fake.application(item(SHARED, "shared"))

    async def test(app: FastAPI) -> None:
        async with browser(app) as anonymous:
            body = (await anonymous.get(f"/api/access/{APP}/user-trace", params={"username": "bob"})).json()
        assert body["subject"]["status"] == "not_checked"
        assert (body["verdict"], body["cut_node_key"]) == ("incomplete", None)
        assert {row["access"] for row in body["steps"] if row["node_key"] != APP} == {"unknown"}
        assert fake.evidence_reads() == []

    scenario(test)


class ConcurrentReadLease(Lease):
    def __init__(self, reference: str) -> None:
        super().__init__()
        self.reference = reference

    def session_reference(self) -> str:
        self.confirm()
        return self.reference


def test_overlapping_details_dependency_graph_and_user_trace_reuse_item_reads() -> None:
    async def run() -> None:
        portal = FakePortal()
        portal.application(*(item(f"{i:032x}", "public") for i in range(1, 9)))

        async def delayed(request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(0.005)
            return await portal(request)

        async with httpx.AsyncClient(transport=httpx.MockTransport(delayed)) as http:
            connections = factory(http)
            lease = ConcurrentReadLease("same-session")
            detail, dependencies, access = (
                connections.for_session(lease, share_item_reads=True) for _ in range(3)
            )
            root, graph, trace_report = await asyncio.gather(
                detail.content.detail(APP),
                dependencies.dependencies.inspect(APP),
                UserAccessTraceService(access.access).trace(APP, "bob"),
            )
            assert root.item.id == APP and len(graph.nodes) == len(trace_report.steps) == 9
            assert sum(path.startswith("content/items/") for path in portal.reads()) == 18
            # No completed read is cached.
            await detail.content.detail(APP)
            assert sum(path.startswith("content/items/") for path in portal.reads()) == 20

    asyncio.run(run())


def test_overlapping_item_reads_from_different_sessions_are_isolated() -> None:
    async def run() -> None:
        portal = FakePortal()

        async def delayed(request: httpx.Request) -> httpx.Response:
            await asyncio.sleep(0)
            return await portal(request)

        async with httpx.AsyncClient(transport=httpx.MockTransport(delayed)) as http:
            connections = factory(http)
            first = connections.for_session(ConcurrentReadLease("session-one"), share_item_reads=True)
            second = connections.for_session(ConcurrentReadLease("session-two"), share_item_reads=True)
            await asyncio.gather(first.content.detail(APP), second.content.detail(APP))
            assert portal.reads().count(f"content/items/{APP}") == 2

    asyncio.run(run())


def test_cancelled_item_read_leader_allows_waiting_request_to_complete() -> None:
    async def run() -> None:
        portal = FakePortal()
        started = asyncio.Event()
        block = asyncio.Event()
        attempts = 0

        async def delayed(request: httpx.Request) -> httpx.Response:
            nonlocal attempts
            if FakePortal.path(request) == f"content/items/{APP}":
                attempts += 1
                if attempts == 1:
                    started.set()
                    await block.wait()
            return await portal(request)

        async with httpx.AsyncClient(transport=httpx.MockTransport(delayed)) as http:
            connections = factory(http)
            lease = ConcurrentReadLease("same-session")
            first = connections.for_session(lease, share_item_reads=True)
            second = connections.for_session(lease, share_item_reads=True)
            leader = asyncio.create_task(first.content.detail(APP))
            await started.wait()
            follower = asyncio.create_task(second.content.detail(APP))
            await asyncio.sleep(0)
            leader.cancel()
            with pytest.raises(asyncio.CancelledError):
                await leader
            assert (await asyncio.wait_for(follower, 1)).item.id == APP
            assert attempts == 2

    asyncio.run(run())
