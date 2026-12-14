import asyncio
import inspect
import json
import time
from urllib.parse import parse_qs, quote

import httpx
import pytest
from pydantic import SecretStr

from app.access.evidence import MembershipEvidenceService
from app.access.service import AccessService
from app.auth.connections import ConnectionFactory
from app.clients.access import AccessEvidenceClient
from app.clients.directory import DirectoryClient
from app.clients.sharing import PortalAuthenticationError, SharingClient
from app.content.extractor import ReferenceExtractor
from app.content.models import AccessReport, AccessStep
from app.content.service import ContentService
from app.core.config import Settings
from app.dependencies.service import DependencyService
from app.directory.service import DirectoryService
from app.main import create_app

PORTAL = "https://example.test/portal"
REST = "/portal/sharing/rest/"
ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "synthetic-password-0123"
APP, SHARED, ORG, PRIVATE, OWNED, SHARED2 = (value * 32 for value in "abcdef")
G1, G2, G3 = (value * 32 for value in "123")
SECRETS = ("synthetic-token", "private-email", "privateprivilege", "Synthetic bob")


def ok(body) -> httpx.Response:
    return httpx.Response(200, json=body)


def item(item_id: str, sharing: str, owner: str = "owner1", item_type: str = "Web Map") -> dict:
    return {
        "id": item_id,
        "title": f"Item {item_id[0]}",
        "type": item_type,
        "owner": owner,
        "access": sharing,
    }


def group(group_id: str, title: object = None, **extra) -> dict:
    return {
        "id": group_id,
        "title": f"Group {group_id[0]}" if title is None else title,
        "owner": "owner1",
        "access": "org",
        **extra,
    }


def profile(username: str, groups: list | None = None, **extra) -> dict:
    """A synthetic profile carrying fields an access report must never repeat."""
    return {
        "username": username,
        "fullName": f"Synthetic {username}",
        "orgId": "org1",
        "disabled": False,
        "email": "private-email",
        "privileges": ["portal:admin:privateprivilege"],
        "groups": groups,
        **extra,
    }


def shares(admin=(), member=(), other=()) -> dict:
    return {"admin": list(admin), "member": list(member), "other": list(other)}


def groups_path(item_id: str) -> str:
    return f"content/items/{item_id}/groups"


class FakePortal:
    """Synthetic Portal: items, item data and group shares, profiles, organization; records requests."""

    def __init__(self):
        self.items = {APP: item(APP, "public", item_type="Web Experience")}
        self.data: dict[str, dict] = {APP: {}}
        self.shares: dict[str, dict] = {}
        self.profiles: dict[str, dict] = {}
        self.organization = {"id": "org1", "name": "Synthetic organization"}
        self.overrides = {}
        self.calls: list[httpx.Request] = []
        self.active = self.peak = 0

    def application(self, *children: dict) -> None:
        """APP references every child directly; children are Web Maps without references."""
        self.items = {APP: self.items[APP], **{child["id"]: child for child in children}}
        self.data[APP] = {
            "dataSources": {f"source{index}": {"itemId": child["id"]} for index, child in enumerate(children)}
        }

    @staticmethod
    def path(request: httpx.Request) -> str:
        return request.url.path.removeprefix(REST)

    def reads(self) -> list[str]:
        return [
            self.path(request)
            for request in self.calls
            if self.path(request) not in ("generateToken", "community/self")
        ]

    def evidence_reads(self) -> list[str]:
        return [
            path
            for path in self.reads()
            if path.startswith("community/users/") or path == "portals/self" or path.endswith("/groups")
        ]

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = self.path(request)
        if path == "generateToken":
            form = parse_qs(request.content.decode())
            if form.get("password") != [PASSWORD]:
                return ok({"error": {"code": 400}})
            token = f"synthetic-token-{form['username'][0]}"
            return ok({"token": token, "expires": (time.time() + 3600) * 1000, "ssl": True})
        if path == "community/self":
            caller = request.headers["X-Esri-Authorization"].removeprefix("Bearer synthetic-token-")
            return ok({"username": caller, "fullName": "Synthetic", "role": "org_admin", "disabled": False})
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            response = self.overrides.get(path, self.default)(request)
            return await response if inspect.isawaitable(response) else response
        finally:
            self.active -= 1

    def default(self, request: httpx.Request) -> httpx.Response:
        path = self.path(request)
        if path.startswith("community/users/"):
            username = path.removeprefix("community/users/")
            return ok(self.profiles.get(username, profile(username, [])))
        if path == "portals/self":
            return ok(self.organization)
        item_id = path.removeprefix("content/items/").split("/")[0]
        if item_id not in self.items:
            return ok({"error": {"code": 400}})
        if path.endswith("/data"):
            return ok(self.data.get(item_id, {}))
        if path.endswith("/groups"):
            return ok(self.shares.get(item_id, shares()))
        return ok(self.items[item_id])


class Lease:
    """Stands in for a browser session lease: once it ends, every token read fails."""

    username = "alice"

    def __init__(self):
        self.live, self.rejected = True, False

    def token(self) -> SecretStr:
        if not self.live:
            raise PortalAuthenticationError()
        return SecretStr("synthetic-token-alice")

    def confirm(self) -> None:
        self.token()

    def reject(self) -> None:
        self.live, self.rejected = False, True


def factory(http: httpx.AsyncClient) -> ConnectionFactory:
    return ConnectionFactory(http, PORTAL, ORIGIN, ReferenceExtractor(PORTAL))


async def investigate(portal: FakePortal, username: str | None, lease: Lease | None = None) -> AccessReport:
    """Investigate APP through the production signed-in composition."""
    async with httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http:
        return await factory(http).for_session(lease or Lease()).access.investigate(APP, username)


def step(report: AccessReport, key: str) -> AccessStep:
    return next(step for step in report.steps if step.node_key == key)


def findings(report: AccessReport) -> dict[str, str]:
    return {step.node_key: step.finding for step in report.steps}


@pytest.mark.parametrize("native_sharing", ["public", "org", "shared", "private", "not-reported"])
def test_step_metadata_comes_only_from_observed_item(native_sharing, monkeypatch):
    portal = FakePortal()
    portal.application(item(SHARED, native_sharing, item_type="Feature Service"))
    portal.data[APP]["missing"] = {"itemId": OWNED}
    portal.data[APP]["operationalLayers"] = [{"url": "https://external.test/FeatureServer/0"}]

    # The service probe runs for the external address: resolve its host to a
    # public address so the probe contacts the fake Portal, which answers
    # with an ArcGIS error for the unknown service.
    async def _public(_host: str) -> list[str] | None:
        return ["93.184.216.34"]

    monkeypatch.setattr("app.dependencies.probe_service._resolve_public", _public)

    report = asyncio.run(investigate(portal, None))
    observed = step(report, SHARED)
    assert observed.observed_sharing == ("unknown" if native_sharing == "not-reported" else native_sharing)
    assert observed.item_type == "Feature Service"
    assert (step(report, APP).observed_sharing, step(report, APP).item_type) == (
        "public",
        "Web Experience",
    )
    unavailable = step(report, OWNED)
    external = next(row for row in report.steps if row.node_key.startswith("url:"))
    for row in (unavailable, external):
        assert (row.observed_sharing, row.item_type) == (None, None)
        assert row.finding == "unknown"
    # The probe contacted the address and the fake Portal answered with an
    # ArcGIS error, so the step is blocked by the probe — while its sharing
    # finding stays unknown, because sharing was never the question here.
    assert any(request.url.host == "external.test" for request in portal.calls)
    assert external.service_probe == "blocked"
    assert report.effective_access_tested is False


def test_legacy_access_step_metadata_defaults_to_unobserved():
    row = AccessStep(
        node_key=APP,
        title="Legacy item",
        path=["Legacy item"],
        finding="unknown",
        evidence="Observed sharing: private.",
        next_step="Inspect the item.",
    )
    assert row.observed_sharing is None and row.item_type is None


def others() -> list[asyncio.Task]:
    return [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]


@pytest.mark.parametrize(
    "attribution",
    [
        # userMembership in a profile can describe the signed-in caller instead of the profile user.
        {"username": "alice", "memberType": "admin"},
        None,
        {"username": "BOB", "memberType": "member"},
    ],
)
def test_reported_profile_membership_allows_a_group_shared_item(attribution):
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))
    upper = "ab" * 16
    portal.shares[SHARED] = shares(
        other=[
            group(G2),
            group(upper.upper(), title="Shared planning", userMembership={"memberType": "none"}),
        ]
    )
    membership = group(upper) if attribution is None else group(upper, userMembership=attribution)
    portal.profiles["bob"] = profile("bob", [membership, group(G3)])

    report = asyncio.run(investigate(portal, "  bob "))
    shared = step(report, SHARED)
    assert (shared.finding, shared.group_evidence, shared.groups_truncated) == (
        "sharing_allows",
        "observed",
        False,
    )
    assert [group.model_dump() for group in shared.matched_groups] == [
        {"id": upper, "title": "Shared planning"}
    ]
    assert "prerequisite only" in shared.evidence
    assert (report.verdict, report.effective_access_tested, report.username) == (
        "sharing_consistent",
        False,
        "bob",
    )
    assert report.subject.model_dump(exclude={"checked_at", "notes"}) == {
        "username": "bob",
        "status": "observed",
        "disabled": False,
        "org_id": "org1",
        "group_count": 2,
        "groups_truncated": False,
    }
    assert report.subject.checked_at is not None
    assert not any(secret in report.model_dump_json() for secret in SECRETS)
    assert portal.evidence_reads() == ["community/users/bob", groups_path(SHARED)]


def test_item_group_buckets_describe_the_caller_and_never_grant_the_subject_access():
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))
    portal.shares[SHARED] = shares(
        admin=[group(G1, userMembership={"username": "alice", "memberType": "admin"})],
        member=[group(G2, userMembership={"username": "bob", "memberType": "member"})],
    )
    portal.profiles["bob"] = profile("bob", [group(G3)])

    report = asyncio.run(investigate(portal, "bob"))
    shared = step(report, SHARED)
    assert (shared.finding, shared.matched_groups, shared.group_evidence) == ("unknown", [], "observed")
    assert "None of the item's groups" in shared.evidence and "can still grant access" in shared.evidence
    assert report.verdict == "incomplete"


@pytest.mark.parametrize(
    "subject_org,respond,allowed",
    [
        ("org1", lambda request: ok({"id": "org1"}), True),
        ("org2", lambda request: ok({"id": "org1"}), False),
        ("ORG1", lambda request: ok({"id": "org1"}), False),
        ("org1", lambda request: ok({"id": " org1"}), False),
        ("org1", lambda request: ok({"id": ""}), False),
        ("org1", lambda request: ok({"id": 7}), False),
        ("org1", lambda request: ok({"name": "No identifier"}), False),
        ("org1", lambda request: ok({"error": {"code": 403}}), False),
        ("org1", lambda request: httpx.Response(503), False),
        (None, lambda request: ok({"id": "org1"}), False),
        ("", lambda request: ok({"id": "org1"}), False),
    ],
)
def test_org_sharing_allows_only_when_both_organizations_are_reported_and_equal(
    subject_org, respond, allowed
):
    portal = FakePortal()
    portal.application(item(ORG, "org"))
    portal.profiles["bob"] = profile("bob", [group(G1)], orgId=subject_org)
    portal.overrides["portals/self"] = respond

    report = asyncio.run(investigate(portal, "bob"))
    assert step(report, ORG).finding == ("sharing_allows" if allowed else "unknown")
    assert report.verdict == ("sharing_consistent" if allowed else "incomplete")
    assert report.subject.org_id == (subject_org or None)
    reads = portal.evidence_reads()
    assert reads.count("portals/self") == (1 if subject_org else 0)
    # Group shares are read only when organization evidence did not settle the prerequisite.
    assert reads.count(groups_path(ORG)) == (0 if allowed else 1)
    if not allowed:
        assert any("organization" in note for note in report.subject.notes)


@pytest.mark.parametrize(
    "groups,count,group_reads,note",
    [
        ("omitted", None, 0, "does not mean"),
        (None, None, 0, "does not mean"),
        ([], 0, 0, "not ruled out"),
        ([group(G1, userMembership={"username": "bob", "memberType": "none"})], 0, 0, "not a member"),
        (
            [group(G1, userMembership={"username": "Bob", "memberType": "none"}), group(G1), group(G2)],
            1,
            1,
            "not a member",
        ),
    ],
)
def test_unreported_empty_and_conflicting_memberships_never_become_nonmembership(
    groups, count, group_reads, note
):
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))
    portal.shares[SHARED] = shares(other=[group(G1)])
    body = profile("bob", None if groups == "omitted" else groups)
    if groups == "omitted":
        del body["groups"]
    portal.profiles["bob"] = body

    report = asyncio.run(investigate(portal, "bob"))
    shared = step(report, SHARED)
    assert (shared.finding, shared.matched_groups) == ("unknown", [])
    assert shared.group_evidence == ("observed" if group_reads else "not_checked")
    assert (report.subject.status, report.subject.group_count) == ("observed", count)
    assert any(note in text for text in report.subject.notes)
    assert portal.evidence_reads().count(groups_path(SHARED)) == group_reads
    assert report.verdict == "incomplete"


@pytest.mark.parametrize("shared_index,allowed", [(5, True), (120, False)])
def test_profile_memberships_are_bounded_and_beyond_the_bound_stay_unknown(shared_index, allowed):
    ids = [f"{index:032x}" for index in range(150)]
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))
    portal.shares[SHARED] = shares(member=[group(ids[shared_index], title="Shared group")])
    portal.profiles["bob"] = profile("bob", [group(group_id) for group_id in ids])

    report = asyncio.run(investigate(portal, "bob"))
    shared = step(report, SHARED)
    assert (report.subject.group_count, report.subject.groups_truncated) == (100, True)
    assert any("first 100" in note for note in report.subject.notes)
    assert shared.finding == ("sharing_allows" if allowed else "unknown")
    if not allowed:
        assert "bounded" in shared.evidence


@pytest.mark.parametrize(
    "respond",
    [
        lambda request: ok({"error": {"code": 403, "message": "private-detail"}}),
        lambda request: httpx.Response(404),
        lambda request: httpx.Response(503),
        lambda request: ok(profile("mallory", [group(G1)])),
        lambda request: ok(profile("bob", {"id": G1})),
        lambda request: ok(profile("bob", [{"id": "not-a-group-id", "title": "x", "owner": "o"}])),
        lambda request: ok(profile("bob", [group(G1, title="")])),
        lambda request: ok({"fullName": "No username"}),
        lambda request: ok(profile("bob", [group(G1)], description="x" * (2 * 1024 * 1024))),
    ],
)
def test_unavailable_profile_keeps_the_graph_and_other_positive_facts(respond):
    portal = FakePortal()
    portal.application(item(SHARED, "shared"), item(OWNED, "private", owner="BOB"), item(ORG, "org"))
    portal.shares[SHARED] = shares(other=[group(G1)])
    portal.overrides["community/users/bob"] = respond

    report = asyncio.run(investigate(portal, "bob"))
    assert findings(report) == {
        APP: "sharing_allows",
        SHARED: "unknown",
        OWNED: "sharing_allows",
        ORG: "unknown",
    }
    subject = report.subject
    assert (subject.status, subject.group_count, subject.disabled, subject.org_id) == (
        "unavailable",
        None,
        None,
        None,
    )
    assert portal.evidence_reads() == ["community/users/bob"]
    assert report.verdict == "incomplete"
    assert not any(secret in report.model_dump_json() for secret in (*SECRETS, "private-detail", "mallory"))


@pytest.mark.parametrize(
    "body",
    [
        {"admin": [], "member": []},
        {"admin": [], "member": [], "other": None},
        {"admin": {}, "member": [], "other": []},
        shares(other=[None]),
        shares(other=[group("not-a-group-id")]),
        shares(other=[{"id": G1}]),
        shares(other=[group(G1, title="   ")]),
        shares(other=[group(G1, title="x" * 1025)]),
        shares(admin=[group(G1)], other=[group(G2, title=7)]),
        [],
        {"error": {"code": 403, "message": "private-detail"}},
        {"error": {"code": 500}},
    ],
)
def test_malformed_or_hidden_item_group_evidence_stays_unavailable(body):
    portal = FakePortal()
    portal.application(item(SHARED, "shared"), item(SHARED2, "shared"))
    portal.overrides[groups_path(SHARED)] = lambda request: ok(body)
    portal.shares[SHARED2] = shares(other=[group(G1)])
    portal.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(investigate(portal, "bob"))
    broken, valid = step(report, SHARED), step(report, SHARED2)
    assert (broken.finding, broken.group_evidence, broken.matched_groups) == ("unknown", "unavailable", [])
    assert (valid.finding, valid.group_evidence) == ("sharing_allows", "observed")
    assert report.verdict == "incomplete"
    assert "private-detail" not in report.model_dump_json()


def test_lone_surrogate_group_title_stays_unavailable_never_denied_or_unserializable():
    # Portal ASCII JSON can escape a lone surrogate; httpx json= could not even encode it.
    raw = json.dumps(shares(other=[group(G1, title=f"A{chr(0xDC00)}B")])).encode("ascii")
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))
    portal.overrides[groups_path(SHARED)] = lambda request: httpx.Response(
        200, content=raw, headers={"Content-Type": "application/json"}
    )
    portal.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(investigate(portal, "bob"))
    broken = step(report, SHARED)
    assert (broken.finding, broken.group_evidence, broken.matched_groups) == ("unknown", "unavailable", [])
    assert report.verdict == "incomplete"
    report.model_dump_json().encode("utf-8")


@pytest.mark.parametrize("member_index,allowed", [(None, True), (120, False)])
def test_item_groups_are_deduplicated_case_insensitively_and_bounded(member_index, allowed):
    ids = [f"{index:032x}" for index in range(1, 151)]
    upper = "ab" * 16
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))
    portal.shares[SHARED] = {
        "admin": [group(upper.upper(), title="Shared upper")],
        "member": [group(upper, title="Duplicate")],
        "other": [group(group_id) for group_id in ids],
    }
    portal.profiles["bob"] = profile("bob", [group(upper if member_index is None else ids[member_index])])

    report = asyncio.run(investigate(portal, "bob"))
    shared = step(report, SHARED)
    assert (shared.group_evidence, shared.groups_truncated) == ("observed", True)
    if allowed:
        assert shared.finding == "sharing_allows"
        assert [group.model_dump() for group in shared.matched_groups] == [
            {"id": upper, "title": "Shared upper"}
        ]
    else:
        assert (shared.finding, shared.matched_groups) == ("unknown", [])
        assert "bounded" in shared.evidence


def test_oversized_item_group_evidence_is_unavailable(monkeypatch):
    # Item metadata and the profile fit this limit; the group list does not.
    monkeypatch.setattr(SharingClient, "MAX_RESPONSE_BYTES", 4096)
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))
    portal.shares[SHARED] = shares(other=[group(G1), *(group(f"{index:032x}") for index in range(100))])
    portal.profiles["bob"] = profile("bob", [group(G1)])

    report = asyncio.run(investigate(portal, "bob"))
    assert (step(report, SHARED).finding, step(report, SHARED).group_evidence) == ("unknown", "unavailable")
    assert report.subject.status == "observed"


def test_disabled_account_makes_the_report_incomplete_without_a_sharing_block():
    portal = FakePortal()
    portal.application(item(SHARED, "shared"), item(OWNED, "org", owner="bob"))
    portal.shares[SHARED] = shares(other=[group(G1)])
    portal.profiles["bob"] = profile("bob", [group(G1)], disabled=True)

    report = asyncio.run(investigate(portal, "bob"))
    assert set(findings(report).values()) == {"sharing_allows"}
    assert (report.verdict, report.subject.disabled) == ("incomplete", True)
    assert any("disabled" in limitation for limitation in report.limitations)


@pytest.mark.parametrize("composition", ["anonymous factory", "direct construction"])
def test_investigations_without_a_signed_in_identity_are_never_enriched(composition):
    portal = FakePortal()
    portal.application(item(SHARED, "shared"), item(ORG, "org"), item(PRIVATE, "private"))
    portal.shares[SHARED] = shares(other=[group(G1)])
    portal.profiles["bob"] = profile("bob", [group(G1)])

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http:
            if composition == "anonymous factory":
                service = factory(http).anonymous().access
            else:
                content = ContentService(SharingClient(http, PORTAL), ReferenceExtractor(PORTAL))
                service = AccessService(DependencyService(content))
            return await service.investigate(APP, "bob"), await service.investigate(APP)

    named, public = asyncio.run(run())
    assert (named.subject.status, named.subject.group_count) == ("not_checked", None)
    assert findings(named) == {APP: "sharing_allows", SHARED: "unknown", ORG: "unknown", PRIVATE: "unknown"}
    assert {step.group_evidence for step in named.steps} == {"not_checked"}
    assert (public.subject, public.verdict) == (None, "blocked_by_sharing")
    assert findings(public) == {
        APP: "sharing_allows",
        SHARED: "sharing_blocks",
        ORG: "sharing_blocks",
        PRIVATE: "sharing_blocks",
    }
    assert portal.evidence_reads() == []


def test_evidence_budget_includes_waiting_for_the_shared_request_gate(monkeypatch):
    monkeypatch.setattr(MembershipEvidenceService, "EVIDENCE_SECONDS", 0.05)
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))

    async def run():
        gate = asyncio.Semaphore(1)
        await gate.acquire()  # Another investigation holds the only request permit.
        async with httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http:
            lease = Lease()
            graph = SharingClient(http, PORTAL, session=lease)
            queued = SharingClient(http, PORTAL, session=lease, gate=gate)
            evidence = MembershipEvidenceService(
                DirectoryService(DirectoryClient(queued)), AccessEvidenceClient(queued)
            )
            content = ContentService(graph, ReferenceExtractor(PORTAL))
            return await AccessService(DependencyService(content), evidence).investigate(APP, "bob")

    report = asyncio.run(run())
    assert report.subject.status == "unavailable"
    assert any("time budget" in note for note in report.subject.notes)
    assert (step(report, SHARED).finding, report.verdict) == ("unknown", "incomplete")
    assert portal.evidence_reads() == []  # Still queued when the budget ended; nothing was sent.


def test_evidence_time_budget_keeps_finished_reads_and_cancels_pending_ones(monkeypatch):
    monkeypatch.setattr(MembershipEvidenceService, "EVIDENCE_SECONDS", 0.2)
    portal = FakePortal()
    portal.application(item(SHARED, "shared"), item(SHARED2, "shared"))
    portal.shares[SHARED2] = shares(other=[group(G1)])
    portal.profiles["bob"] = profile("bob", [group(G1)])
    cancelled = []

    async def hang(request):
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(request.url.path)
            raise

    portal.overrides[groups_path(SHARED)] = hang

    async def run():
        return await investigate(portal, "bob"), others()

    report, leftovers = asyncio.run(run())
    assert (step(report, SHARED).finding, step(report, SHARED).group_evidence) == ("unknown", "unavailable")
    assert step(report, SHARED2).finding == "sharing_allows"
    assert report.verdict == "incomplete"
    assert len(cancelled) == 1 and leftovers == []


async def hang_forever(request):
    await asyncio.Event().wait()


@pytest.mark.parametrize(
    "sibling",
    [
        lambda request: ok({"error": {"code": 403}}),
        lambda request: ok({"admin": None}),
        hang_forever,
    ],
)
@pytest.mark.parametrize(
    "rejection",
    [
        lambda request: httpx.Response(498),
        lambda request: httpx.Response(401),
        lambda request: ok({"error": {"code": 499}}),
    ],
)
def test_ended_session_outranks_concurrent_evidence_failures(sibling, rejection):
    portal = FakePortal()
    portal.application(item(SHARED, "shared"), item(SHARED2, "shared"))
    portal.profiles["bob"] = profile("bob", [group(G1)])

    async def rejected_later(request):
        await asyncio.sleep(0.01)  # The sibling has already failed or is still waiting.
        return rejection(request)

    portal.overrides[groups_path(SHARED)] = sibling
    portal.overrides[groups_path(SHARED2)] = rejected_later
    lease = Lease()

    async def run():
        # Prompt: the ended session cancels waiting siblings rather than outlasting the evidence budget.
        async with asyncio.timeout(MembershipEvidenceService.EVIDENCE_SECONDS / 5):
            with pytest.raises(PortalAuthenticationError):
                await investigate(portal, "bob", lease)
        return others()

    assert asyncio.run(run()) == []
    assert lease.rejected is True


@pytest.mark.parametrize("path", ["community/users/bob", "portals/self", groups_path(SHARED)])
def test_sign_out_during_an_evidence_read_withholds_the_report(path):
    portal = FakePortal()
    portal.application(item(SHARED, "shared"), item(ORG, "org"))
    portal.profiles["bob"] = profile("bob", [group(G1)], orgId="org2")
    lease = Lease()

    async def run():
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(request):
            entered.set()
            await release.wait()
            return portal.default(request)

        portal.overrides[path] = held
        pending = asyncio.create_task(investigate(portal, "bob", lease))
        await entered.wait()
        lease.live = False  # Signed out while Portal was still answering.
        release.set()
        with pytest.raises(PortalAuthenticationError):
            await pending

    asyncio.run(run())
    assert lease.rejected is False


def test_sign_out_before_the_evidence_budget_ends_is_not_reported(monkeypatch):
    monkeypatch.setattr(MembershipEvidenceService, "EVIDENCE_SECONDS", 0.1)
    portal = FakePortal()
    portal.application(item(SHARED, "shared"))
    portal.profiles["bob"] = profile("bob", [group(G1)])
    lease = Lease()

    async def run():
        entered = asyncio.Event()

        async def held(request):
            entered.set()
            await asyncio.Event().wait()

        portal.overrides[groups_path(SHARED)] = held
        pending = asyncio.create_task(investigate(portal, "bob", lease))
        await entered.wait()
        lease.live = False
        with pytest.raises(PortalAuthenticationError):
            await pending

    asyncio.run(run())


def test_cancelled_investigation_leaves_no_evidence_reads_running():
    portal = FakePortal()
    portal.application(item(SHARED, "shared"), item(SHARED2, "shared"))
    portal.profiles["bob"] = profile("bob", [group(G1)])
    entered, cancelled = [], []

    async def hang(request):
        entered.append(request.url.path)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(request.url.path)
            raise

    portal.overrides[groups_path(SHARED)] = portal.overrides[groups_path(SHARED2)] = hang

    async def run():
        pending = asyncio.create_task(investigate(portal, "bob"))
        async with asyncio.timeout(5):
            while len(entered) < 2:
                await asyncio.sleep(0)
        pending.cancel()
        with pytest.raises(asyncio.CancelledError):
            await pending
        return others()

    assert asyncio.run(run()) == []
    assert sorted(cancelled) == sorted(entered)


def test_item_group_reads_are_bounded_by_graph_nodes_and_the_request_gate():
    children = [item(f"{index:032x}", "shared") for index in range(1, 31)]
    portal = FakePortal()
    portal.application(*children)
    portal.profiles["bob"] = profile("bob", [group(G1)])
    active = peak = 0

    async def slow(request):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        try:
            await asyncio.sleep(0.01)
            return portal.default(request)
        finally:
            active -= 1

    for child in children:
        portal.overrides[groups_path(child["id"])] = slow

    report = asyncio.run(investigate(portal, "bob"))
    reads = portal.evidence_reads()
    group_reads = [path for path in reads if path.endswith("/groups")]
    assert len(report.steps) == 25
    assert len(group_reads) == len(set(group_reads)) == 24
    assert reads.count("community/users/bob") == 1 and "portals/self" not in reads
    # Group reads run concurrently, but never beyond the request gate shared with the graph.
    assert peak == portal.peak == 4
    assert report.verdict == "incomplete"


# Session-scoped API behavior through the real application lifespan and ConnectionFactory.


@pytest.fixture
def portal(monkeypatch) -> FakePortal:
    fake = FakePortal()
    real_client = httpx.AsyncClient

    def mocked_client(**options):
        options.setdefault("transport", httpx.MockTransport(fake))
        return real_client(**options)

    monkeypatch.setattr("app.main.httpx.AsyncClient", mocked_client)
    return fake


def scenario(test, settings: Settings | None = None) -> None:
    async def run():
        app = create_app(settings or Settings(_env_file=None, portal_url=PORTAL, console_origin=ORIGIN))
        async with app.router.lifespan_context(app):
            await test(app)

    asyncio.run(run())


def browser(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="http://127.0.0.1",
        headers={"X-Console-Request": "1"},
    )


def mutation(csrf: str, origin: str = ORIGIN) -> dict:
    return {"Origin": origin, "Sec-Fetch-Site": "same-origin", "X-CSRF-Token": csrf}


async def sign_in(client, username: str = "alice", password: str = PASSWORD, origin: str = ORIGIN) -> None:
    csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
    response = await client.post(
        "/api/auth/login", json={"username": username, "password": password}, headers=mutation(csrf, origin)
    )
    assert response.status_code == 200


async def sign_out(client) -> None:
    csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
    assert (await client.post("/api/auth/logout", headers=mutation(csrf))).status_code == 200


async def session_state(client) -> str:
    return (await client.get("/api/auth/session")).json()["state"]


def test_signed_in_investigation_compares_the_subject_as_the_session_identity(portal):
    portal.application(item(SHARED, "shared"), item(ORG, "org"))
    portal.shares[SHARED] = shares(member=[group(G1)])
    portal.profiles["bob"] = profile("bob", [group(G1)])

    async def test(app):
        async with browser(app) as client:
            await sign_in(client, "alice")
            response = await client.get(f"/api/access/{APP}", params={"username": "bob"})
        body = response.json()
        assert response.status_code == 200 and body["scope"] == "Signed-in Portal user alice"
        assert {row["node_key"]: (row["finding"], row["group_evidence"]) for row in body["steps"]} == {
            APP: ("sharing_allows", "not_checked"),
            SHARED: ("sharing_allows", "observed"),
            ORG: ("sharing_allows", "not_checked"),
        }
        assert (body["verdict"], body["subject"]["status"], body["effective_access_tested"]) == (
            "sharing_consistent",
            "observed",
            False,
        )
        assert {row["node_key"]: (row["observed_sharing"], row["item_type"]) for row in body["steps"]} == {
            APP: ("public", "Web Experience"),
            SHARED: ("shared", "Web Map"),
            ORG: ("org", "Web Map"),
        }
        assert not any(secret in response.text for secret in SECRETS)
        evidence = [
            request for request in portal.calls if FakePortal.path(request) in portal.evidence_reads()
        ]
        assert [FakePortal.path(request) for request in evidence] == [
            "community/users/bob",
            "portals/self",
            groups_path(SHARED),
        ]
        for request in evidence:
            assert request.method == "GET" and request.url.host == "example.test"
            assert request.headers["X-Esri-Authorization"] == "Bearer synthetic-token-alice"
            assert request.headers["Referer"] == ORIGIN and dict(request.url.params) == {"f": "json"}

    scenario(test)


def test_anonymous_unnamed_and_blank_investigations_make_no_membership_requests(portal):
    portal.application(item(SHARED, "shared"), item(ORG, "org"), item(PRIVATE, "private"))

    async def test(app):
        async with browser(app) as anonymous:
            named = (await anonymous.get(f"/api/access/{APP}", params={"username": "bob"})).json()
            public = (await anonymous.get(f"/api/access/{APP}")).json()
        async with browser(app) as client:
            await sign_in(client)
            unnamed = (await client.get(f"/api/access/{APP}")).json()
            blank = (await client.get(f"/api/access/{APP}", params={"username": "   "})).json()
        assert (named["subject"]["status"], named["verdict"]) == ("not_checked", "incomplete")
        for report in (public, unnamed, blank):
            assert (report["audience"], report["subject"], report["verdict"]) == (
                "public",
                None,
                "blocked_by_sharing",
            )
            assert {row["finding"] for row in report["steps"] if row["node_key"] != APP} == {"sharing_blocks"}
        assert portal.evidence_reads() == []

    scenario(test)


@pytest.mark.parametrize(
    "username", ["DOMAIN\\jdoe", "名前@例え.jp", "  padded.user  ", "first.last+ops@example.org", "x" * 128]
)
def test_access_subjects_are_normalized_and_sent_as_one_encoded_segment(portal, username):
    portal.application(item(SHARED, "shared"))

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            body = (await client.get(f"/api/access/{APP}", params={"username": username})).json()
        assert body["username"] == body["subject"]["username"] == username.strip()
        assert body["subject"]["status"] == "observed"
        [request] = [
            request for request in portal.calls if FakePortal.path(request).startswith("community/users/")
        ]
        raw_path = request.url.raw_path.split(b"?", 1)[0].decode("ascii")
        assert raw_path == f"{REST}community/users/{quote(username.strip(), safe='')}"

    scenario(test)


@pytest.mark.parametrize("username", ["a/b", "../roles", "..", "a?b", "a#b", "a%2Fb", "a\x00b", "a\nb", "a​b"])
def test_invalid_access_subjects_are_rejected_before_any_portal_read(portal, username):
    async def test(app):
        async with browser(app) as client:
            for signed_in in (False, True):
                if signed_in:
                    await sign_in(client)
                response = await client.get(f"/api/access/{APP}", params={"username": username})
                assert (response.status_code, response.json()) == (
                    422,
                    {"detail": "Enter a valid Portal username.", "code": "INVALID_INPUT"},
                )
                assert response.headers["cache-control"] == "no-store"
        assert portal.reads() == []

    scenario(test)


@pytest.mark.parametrize(
    "respond",
    [
        lambda request: httpx.Response(401),
        lambda request: httpx.Response(498),
        lambda request: ok({"error": {"code": 498, "message": "private-detail"}}),
        lambda request: ok({"error": {"code": 499}}),
    ],
)
@pytest.mark.parametrize("path", ["community/users/bob", "portals/self", groups_path(SHARED)])
def test_rejected_session_token_during_evidence_ends_the_session(portal, path, respond):
    portal.application(item(SHARED, "shared"), item(ORG, "org"))
    portal.profiles["bob"] = profile("bob", [group(G1)], orgId="org2")
    portal.overrides[path] = respond

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            rejected = await client.get(f"/api/access/{APP}", params={"username": "bob"})
            assert (rejected.status_code, rejected.json()["code"]) == (401, "SESSION_EXPIRED")
            assert not any(text in rejected.text for text in ("bob", "Item", "private"))
            assert await session_state(client) == "expired"
            calls = len(portal.calls)
            assert (await client.get(f"/api/access/{APP}", params={"username": "bob"})).status_code == 401
            assert len(portal.calls) == calls

    scenario(test)


def test_sign_out_during_membership_evidence_withholds_the_report(portal):
    portal.application(item(SHARED, "shared"))
    portal.profiles["bob"] = profile("bob", [group(G1)])

    async def test(app):
        entered, release = asyncio.Event(), asyncio.Event()

        async def held(request):
            entered.set()
            await release.wait()
            return portal.default(request)

        portal.overrides[groups_path(SHARED)] = held
        async with browser(app) as client:
            await sign_in(client)
            pending = asyncio.create_task(client.get(f"/api/access/{APP}", params={"username": "bob"}))
            await entered.wait()
            await sign_out(client)
            release.set()
            late = await pending
            assert (late.status_code, late.json()["code"]) == (401, "SESSION_EXPIRED")
            assert "bob" not in late.text and "Item" not in late.text

    scenario(test)


def test_ui_fixture_membership_paths_use_real_access_decisions():
    from tests import ui_fixture
    from tests.directory_fixture import PLANNING, PRIVATE, PUBLIC

    origin = ui_fixture.settings.console_origin
    review, operations, restricted = ui_fixture.REVIEW, ui_fixture.OPERATIONS, ui_fixture.RESTRICTED_REVIEW

    async def run():
        app = ui_fixture.app
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as reader:
            await sign_in(owner, "fixture-owner", "fixture-password", origin)
            await sign_in(reader, "fixture-reader", "fixture-password", origin)

            async def report(client, username):
                response = await client.get(f"/api/access/{ui_fixture.F}", params={"username": username})
                assert response.status_code == 200
                return response.json()

            return {
                "reader": await report(owner, "fixture-reader"),
                "analyst": await report(owner, "fixture-analyst"),
                "private": await report(owner, "fixture-private"),
                "missing": await report(owner, "fixture-missing"),
                "self": await report(reader, "fixture-reader"),
                "hidden": await report(reader, "fixture-analyst"),
            }

    reports = asyncio.run(run())

    def outcome(body, key):
        row = next(row for row in body["steps"] if row["node_key"] == key)
        return row["finding"], [group["id"] for group in row["matched_groups"]]

    reader, analyst, private = reports["reader"], reports["analyst"], reports["private"]
    assert outcome(reader, review) == ("sharing_allows", [PLANNING])
    assert outcome(reader, operations) == ("sharing_allows", [])
    assert outcome(reader, restricted) == ("unknown", [])
    assert outcome(reader, ui_fixture.D) == ("unknown", [])
    # The analyst's public-group membership is attributed to another account but still reported.
    assert outcome(analyst, review) == ("sharing_allows", [PLANNING, PUBLIC])
    assert outcome(private, restricted) == ("sharing_allows", [PRIVATE])
    assert outcome(private, review) == ("unknown", [])
    assert (private["subject"]["disabled"], private["verdict"]) == (True, "incomplete")
    assert reports["missing"]["subject"]["status"] == "unavailable"
    assert outcome(reports["self"], review) == ("sharing_allows", [PLANNING])
    assert reports["hidden"]["subject"]["status"] == "unavailable"
    assert outcome(reports["hidden"], restricted) == ("unknown", [])
    assert all("synthetic fixture" in body["scope"].lower() for body in reports.values())
