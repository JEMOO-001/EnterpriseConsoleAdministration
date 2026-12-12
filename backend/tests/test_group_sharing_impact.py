"""Synthetic group-sharing impact projection; no live Portal or sharing mutation."""

import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from app.access.evidence import MembershipEvidenceService
from app.api.content import router as content_router
from app.api.dependencies import signed_in_services
from app.clients.sharing import SharingError
from app.content.models import (
    DependencyNode,
    DependencyReport,
    GroupSharingImpactReport,
    PortalItem,
    SelectedGroupMembership,
)
from app.content.sharing_authority import (
    NativeSharingEvidence,
    SharingGroup,
    SharingItem,
    SharingPrincipal,
    SharingSnapshot,
)
from app.content.sharing_impact import GroupSharingImpactService
from app.operations.policy import OperationsError
from app.operations.records import Actor

ITEM, GROUP = "a" * 32, "b" * 32
NOW = datetime(2026, 10, 26, 8, tzinfo=UTC)


class Evidence:
    def __init__(self):
        self.confirmed = 0

    async def observe(self, actor, item_id, group_id, operation="share"):
        assert actor == Actor("https://portal.example/portal", "alice")
        assert (item_id, group_id) == (ITEM, GROUP)
        return NativeSharingEvidence(
            SharingSnapshot(
                "org_example",
                SharingPrincipal("alice", "publisher", None, ("portal:user:shareToGroup",)),
                SharingItem(
                    ITEM,
                    "alice",
                    "Private map",
                    "Web Map",
                    100,
                    ("Web Map",),
                    (GROUP,) if operation == "unshare" else (),
                ),
                SharingGroup(GROUP, "bob", "Planning", 100, "org", "member", False),
            ),
            "f" * 64,
            NOW,
            self.confirm,
        )

    def confirm(self):
        self.confirmed += 1


class Dependencies:
    def __init__(self, *, root_sharing="private", url="https://service.example/private/path"):
        self.root_sharing = root_sharing
        self.url = url
        self.calls = 0

    async def inspect(self, item_id):
        self.calls += 1
        root = PortalItem(
            id=ITEM,
            title="Private map",
            item_type="Web Map",
            owner="alice",
            sharing=self.root_sharing,
            modified_ms=100,
            portal_item_url="https://portal.example/home/item.html?id=" + ITEM,
        )
        child = PortalItem(
            id="c" * 32,
            title="Service map",
            item_type="Feature Service",
            owner="bob",
            sharing="org",
            modified_ms=200,
            portal_item_url="https://portal.example/home/item.html?id=" + "c" * 32,
        )
        nodes = [
            DependencyNode(key=ITEM, kind="item", target=ITEM, depth=0, state="observed", item=root),
            DependencyNode(key=child.id, kind="item", target=child.id, depth=1, state="observed", item=child),
            DependencyNode(
                key="url:0123456789abcdef0123", kind="url", target=self.url, depth=1, state="unverified"
            ),
        ]
        return DependencyReport(
            root_id=item_id,
            nodes=nodes,
            edges=[],
            truncated=False,
            warnings=[],
            scope="synthetic",
            checked_at=NOW,
            max_depth=3,
            sharing_checks=[],
        )


class Access:
    def __init__(self):
        self.calls = 0

    async def group_membership(self, username, group_id):
        self.calls += 1
        return SelectedGroupMembership(
            username=username,
            group_id=group_id,
            state="not_reported",
            memberships_truncated=True,
            checked_at=NOW,
        )


def test_impact_report_keeps_candidate_before_state_and_never_promises_access():
    async def run():
        evidence = Evidence()
        service = GroupSharingImpactService(
            evidence, Dependencies(), Access(), Actor("https://portal.example/portal", "alice"), lambda: None
        )
        report = await service.inspect(ITEM, GROUP, "alice")
        assert isinstance(report, GroupSharingImpactReport)
        assert report.observed_item_sharing == "private"
        assert report.sharing_applied is False and report.effective_access_tested is False
        assert report.subject.state == "not_reported" and report.subject.memberships_truncated
        assert report.dependencies[0].sharing == "org"
        assert report.dependencies[0].note.startswith("Portal reports broad item sharing")
        assert report.dependencies[1].key == "url:0123456789abcdef0123"
        assert "service.example" not in report.model_dump_json()
        assert evidence.confirmed == 1

    asyncio.run(run())


def test_impact_report_for_unshare_keeps_shared_before_state():
    async def run():
        evidence = Evidence()
        service = GroupSharingImpactService(
            evidence,
            Dependencies(root_sharing="shared"),
            Access(),
            Actor("https://portal.example/portal", "alice"),
            lambda: None,
        )
        report = await service.inspect(ITEM, GROUP, "alice", "unshare")
        assert isinstance(report, GroupSharingImpactReport)
        assert report.observed_item_sharing == "shared"
        assert report.sharing_applied is False and report.effective_access_tested is False
        assert evidence.confirmed == 1

    asyncio.run(run())


def test_signed_in_group_impact_route_returns_bounded_report_without_a_write():
    evidence = Evidence()
    service = GroupSharingImpactService(
        evidence, Dependencies(), Access(), Actor("https://portal.example/portal", "alice"), lambda: None
    )
    app = FastAPI()
    app.include_router(content_router)
    app.dependency_overrides[signed_in_services] = lambda: SimpleNamespace(group_sharing_impact=service)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get(f"/api/content/{ITEM}/sharing-impact?group_id={GROUP}&username=alice")

        assert response.status_code == 200
        payload = response.json()
        assert payload["item_id"] == ITEM
        assert payload["observed_item_sharing"] == "private"
        assert payload["sharing_applied"] is False
        assert payload["effective_access_tested"] is False
        assert payload["subject"]["state"] == "not_reported"
        assert evidence.confirmed == 1

    asyncio.run(run())


@pytest.mark.parametrize(
    "groups,truncated,expected",
    [
        (
            [SimpleNamespace(group=SimpleNamespace(id=GROUP, title="Planning"), member_type="member")],
            False,
            "reported_member",
        ),
        ([], True, "not_reported"),
        (
            [
                SimpleNamespace(group=SimpleNamespace(id=GROUP, title="Planning"), member_type="member"),
                SimpleNamespace(group=SimpleNamespace(id=GROUP, title="Planning"), member_type="none"),
            ],
            False,
            "unavailable",
        ),
        (None, False, "unavailable"),
    ],
)
def test_selected_membership_is_positive_or_unknown_and_never_a_negative_access_verdict(
    groups, truncated, expected
):
    class Directory:
        async def user_detail(self, username):
            assert username == "carol"
            return SimpleNamespace(
                user=SimpleNamespace(disabled=False, org_id="org_example"),
                groups=groups,
                groups_truncated=truncated,
                checked_at=NOW,
            )

    class Session:
        def __init__(self):
            self.confirmed = 0

        def confirm_session(self):
            self.confirmed += 1

    async def run():
        session = Session()
        service = MembershipEvidenceService(Directory(), session)
        result = await service.group_membership("carol", GROUP)
        assert result.state == expected
        assert result.memberships_truncated is truncated
        assert result.limitation.startswith("This is only the membership list")
        assert session.confirmed == 1

    asyncio.run(run())


@pytest.mark.parametrize("sharing", ["public", "org", "unknown"])
def test_conflicting_root_observation_withholds_impact_report(sharing):
    async def run():
        service = GroupSharingImpactService(
            Evidence(),
            Dependencies(root_sharing=sharing),
            Access(),
            Actor("https://portal.example/portal", "alice"),
            lambda: None,
        )
        with pytest.raises(OperationsError) as error:
            await service.inspect(ITEM, GROUP, "alice")
        assert error.value.code == "GROUP_SHARING_EVIDENCE_STALE"

    asyncio.run(run())


def test_impact_for_share_keeps_a_group_shared_root():
    """A share root already shared with other groups is consistent now: the
    additive share keeps those groups and adds the target."""

    async def run():
        evidence = Evidence()
        service = GroupSharingImpactService(
            evidence,
            Dependencies(root_sharing="shared"),
            Access(),
            Actor("https://portal.example/portal", "alice"),
            lambda: None,
        )
        report = await service.inspect(ITEM, GROUP, "alice")
        assert report.observed_item_sharing == "shared"
        assert report.sharing_applied is False and report.effective_access_tested is False
        assert evidence.confirmed == 1

    asyncio.run(run())


def test_invalid_exact_group_input_is_refused_before_parallel_portal_reads():
    async def run():
        evidence, dependencies, access = Evidence(), Dependencies(), Access()
        service = GroupSharingImpactService(
            evidence, dependencies, access, Actor("https://portal.example/portal", "alice"), lambda: None
        )
        with pytest.raises(SharingError) as error:
            await service.inspect(ITEM, "Z" * 32, "alice")
        assert error.value.code == "INVALID_INPUT"
        assert evidence.confirmed == 0
        assert dependencies.calls == 0
        assert access.calls == 0

    asyncio.run(run())


def test_impact_for_another_username_is_refused_before_any_portal_read():
    async def run():
        evidence, dependencies, access = Evidence(), Dependencies(), Access()
        service = GroupSharingImpactService(
            evidence, dependencies, access, Actor("https://portal.example/portal", "alice"), lambda: None
        )
        with pytest.raises(OperationsError) as error:
            await service.inspect(ITEM, GROUP, "carol")
        assert error.value.status == 403
        assert error.value.code == "GROUP_SHARING_SUBJECT_MISMATCH"
        assert evidence.confirmed == 0
        assert dependencies.calls == 0
        assert access.calls == 0

    asyncio.run(run())
