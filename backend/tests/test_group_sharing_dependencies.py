"""Share-with-dependencies plan: per-dependency group state and block reasons.

Synthetic plan projection; no live Portal or sharing mutation.
"""

import asyncio
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI

from app.api.auth import register_auth_errors
from app.api.group_sharing import router as group_sharing_router
from app.api.operations import reader
from app.clients.sharing import SharingError
from app.content.models import (
    DependencyNode,
    DependencyReport,
    DependencySharingPlan,
    ItemSharingReport,
    PortalItem,
    Sharing,
    VisibleItemGroup,
)
from app.content.sharing_dependencies import DependencySharingPlanService, _classify
from app.content.sharing_permissions import ConfiguredGroupSharingGrant, GroupSharingPolicy
from app.operations.policy import OperationsError
from app.operations.records import Actor
from tests.test_group_sharing_store import ALICE, PORTAL, claimed, storage

ITEM, GROUP, OTHER = "a" * 32, "b" * 32, "c" * 32
NOW = datetime(2026, 10, 26, 8, tzinfo=UTC)

# Dependency ids: shareable, layer types, unsupported type, not owned, other
# groups, broad, already in group, unreadable groups, no grant, fenced.
SHAREABLE, LAYER, FOREIGN, ELSEWHERE = "d" * 32, "e" * 32, "f" * 32, "1" * 32
MAPSVC, IMAGESVC, VECTORSVC, SCENE = "ab" * 16, "cd" * 16, "ef" * 16, "12" * 16
BROAD, IN_GROUP, UNREADABLE, UNGRANTED, FENCED = "2" * 32, "3" * 32, "4" * 32, "5" * 32, "6" * 32


def _item(
    item_id: str,
    *,
    title: str,
    item_type: str = "Web Map",
    owner: str = "alice",
    sharing: Sharing = "private",
) -> PortalItem:
    return PortalItem(
        id=item_id,
        title=title,
        item_type=item_type,
        owner=owner,
        sharing=sharing,
        modified_ms=100,
        portal_item_url="https://portal.example/home/item.html?id=" + item_id,
    )


class Dependencies:
    def __init__(self) -> None:
        self.calls = 0

    async def inspect(self, item_id: str) -> DependencyReport:
        self.calls += 1
        nodes = [
            DependencyNode(
                key=ITEM,
                kind="item",
                target=ITEM,
                depth=0,
                state="observed",
                item=_item(ITEM, title="Root map"),
            ),
            DependencyNode(
                key=SHAREABLE,
                kind="item",
                target=SHAREABLE,
                depth=1,
                state="observed",
                item=_item(SHAREABLE, title="Owned map"),
            ),
            DependencyNode(
                key=LAYER,
                kind="item",
                target=LAYER,
                depth=1,
                state="observed",
                item=_item(LAYER, title="Owned layer", item_type="Feature Service"),
            ),
            DependencyNode(
                key=MAPSVC,
                kind="item",
                target=MAPSVC,
                depth=1,
                state="observed",
                item=_item(MAPSVC, title="Owned map service", item_type="Map Service"),
            ),
            DependencyNode(
                key=IMAGESVC,
                kind="item",
                target=IMAGESVC,
                depth=1,
                state="observed",
                item=_item(IMAGESVC, title="Owned image service", item_type="Image Service"),
            ),
            DependencyNode(
                key=VECTORSVC,
                kind="item",
                target=VECTORSVC,
                depth=1,
                state="observed",
                item=_item(VECTORSVC, title="Owned vector tiles", item_type="Vector Tile Service"),
            ),
            DependencyNode(
                key=SCENE,
                kind="item",
                target=SCENE,
                depth=1,
                state="observed",
                item=_item(SCENE, title="Scene service", item_type="Scene Service"),
            ),
            DependencyNode(
                key=FOREIGN,
                kind="item",
                target=FOREIGN,
                depth=1,
                state="observed",
                item=_item(FOREIGN, title="Someone else's map", owner="bob"),
            ),
            DependencyNode(
                key=ELSEWHERE,
                kind="item",
                target=ELSEWHERE,
                depth=1,
                state="observed",
                item=_item(ELSEWHERE, title="Shared elsewhere", sharing="shared"),
            ),
            DependencyNode(
                key=BROAD,
                kind="item",
                target=BROAD,
                depth=1,
                state="observed",
                item=_item(BROAD, title="Org map", sharing="org"),
            ),
            DependencyNode(
                key=IN_GROUP,
                kind="item",
                target=IN_GROUP,
                depth=1,
                state="observed",
                item=_item(IN_GROUP, title="Already in group", sharing="shared"),
            ),
            DependencyNode(key="7" * 32, kind="item", target="7" * 32, depth=2, state="unavailable"),
            DependencyNode(
                key="url:0123456789abcdef0123",
                kind="url",
                target="https://service.example/private/path",
                depth=1,
                state="unverified",
            ),
            DependencyNode(
                key=UNREADABLE,
                kind="item",
                target=UNREADABLE,
                depth=1,
                state="observed",
                item=_item(UNREADABLE, title="Unreadable groups"),
            ),
            DependencyNode(
                key=UNGRANTED,
                kind="item",
                target=UNGRANTED,
                depth=1,
                state="observed",
                item=_item(UNGRANTED, title="No grant map"),
            ),
            DependencyNode(
                key=FENCED,
                kind="item",
                target=FENCED,
                depth=1,
                state="observed",
                item=_item(FENCED, title="Fenced map"),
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


class ItemSharing:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def _report(
        self,
        item_id: str,
        sharing: Sharing,
        groups: list[tuple[str, str]],
        evidence: str = "observed",
    ) -> ItemSharingReport:
        return ItemSharingReport(
            item_id=item_id,
            title=None,
            sharing=sharing,
            groups=[VisibleItemGroup(id=key, title=value) for key, value in groups],
            group_evidence=evidence,  # type: ignore[arg-type]
            groups_truncated=False,
            scope="synthetic",
            checked_at=NOW,
            limitations=(),
        )

    async def read(self, item_id: str) -> ItemSharingReport:
        self.calls.append(item_id)
        if item_id == UNREADABLE:
            raise SharingError(
                "ITEM_SHARING_TIMEOUT", "The item sharing observation exceeded its time budget.", 504
            )
        groups = {
            ITEM: [],
            SHAREABLE: [],
            LAYER: [],
            MAPSVC: [],
            IMAGESVC: [],
            VECTORSVC: [],
            SCENE: [],
            FOREIGN: [],
            ELSEWHERE: [(OTHER, "Other group")],
            BROAD: [],
            IN_GROUP: [(GROUP, "Planning")],
            UNGRANTED: [],
            FENCED: [],
        }[item_id]
        sharing = {
            ITEM: "private",
            SHAREABLE: "private",
            LAYER: "private",
            MAPSVC: "private",
            IMAGESVC: "private",
            VECTORSVC: "private",
            SCENE: "private",
            FOREIGN: "private",
            ELSEWHERE: "shared",
            BROAD: "org",
            IN_GROUP: "shared",
            UNGRANTED: "private",
            FENCED: "private",
        }[item_id]
        return self._report(item_id, sharing, groups)  # type: ignore[arg-type]


class Store:
    def __init__(self, *, fenced_ids: Iterable[str] = ()) -> None:
        self.fenced_ids = set(fenced_ids)

    async def fenced(self, actor: Actor, item_id: str) -> bool:
        assert actor == ALICE
        return item_id in self.fenced_ids


def _grants(*item_ids: str) -> list[ConfiguredGroupSharingGrant]:
    grants = []
    for item_id in item_ids:
        for operation in ("share", "unshare"):
            grants.append(
                ConfiguredGroupSharingGrant(
                    portal_url=PORTAL, username="alice", item_id=item_id, group_id=GROUP, operation=operation
                )
            )
    return grants


def _settings(**changes: bool | str | list[ConfiguredGroupSharingGrant]) -> SimpleNamespace:
    values = dict(
        group_sharing_enabled=True,
        group_sharing_read_only=False,
        portal_url=PORTAL,
        group_sharing_grants=_grants(ITEM, SHAREABLE, LAYER, MAPSVC, IMAGESVC, VECTORSVC, FENCED, ELSEWHERE),
    )
    values.update(changes)
    return SimpleNamespace(**values)


def _service(**overrides: object) -> DependencySharingPlanService:
    settings = overrides.pop("settings", _settings())
    return DependencySharingPlanService(
        overrides.pop("store", Store(fenced_ids={FENCED})),
        ALICE,
        overrides.pop("dependencies", Dependencies()),
        overrides.pop("item_sharing", ItemSharing()),
        lambda: settings,
    )


def test_plan_classifies_every_dependency_and_never_promises_a_change() -> None:
    async def run() -> None:
        dependencies, sharing = Dependencies(), ItemSharing()
        service = _service(dependencies=dependencies, item_sharing=sharing)
        plan = await service.plan(ITEM, GROUP, "alice")
        assert isinstance(plan, DependencySharingPlan)
        assert plan.sharing_applied is False and plan.effective_access_tested is False
        assert plan.root.item_id == ITEM and plan.root.plan == "share"
        assert plan.root.group_sharing == "not_shared" and plan.root.plan_reason is None
        rows = {row.key: row for row in plan.dependencies}
        assert len(plan.dependencies) == 15
        assert (rows[SHAREABLE].group_sharing, rows[SHAREABLE].plan, rows[SHAREABLE].plan_reason) == (
            "not_shared",
            "share",
            None,
        )
        # Layer/service types a web map or app depends on are shareable now.
        for layer in (LAYER, MAPSVC, IMAGESVC, VECTORSVC):
            assert (rows[layer].group_sharing, rows[layer].plan, rows[layer].plan_reason) == (
                "not_shared",
                "share",
                None,
            )
        assert (rows[SCENE].plan, rows[SCENE].plan_reason) == ("blocked", "unsupported_type")
        assert (rows[FOREIGN].plan, rows[FOREIGN].plan_reason) == ("blocked", "not_owned")
        # Shared with other groups no longer blocks: the additive share keeps
        # them and adds the target, so a granted elsewhere row is shareable.
        assert (rows[ELSEWHERE].group_sharing, rows[ELSEWHERE].plan, rows[ELSEWHERE].plan_reason) == (
            "not_shared",
            "share",
            None,
        )
        assert (rows[BROAD].group_sharing, rows[BROAD].plan, rows[BROAD].plan_reason) == (
            "not_shared",
            "none",
            "broad_sharing",
        )
        assert (rows[IN_GROUP].group_sharing, rows[IN_GROUP].plan, rows[IN_GROUP].plan_reason) == (
            "shared",
            "none",
            "already_shared",
        )
        assert (rows["7" * 32].group_sharing, rows["7" * 32].plan, rows["7" * 32].plan_reason) == (
            "unknown",
            "blocked",
            "evidence_unavailable",
        )
        url = rows["url:0123456789abcdef0123"]
        assert url.kind == "url" and url.item_id is None
        assert (url.group_sharing, url.plan, url.plan_reason) == ("unknown", "blocked", "external_reference")
        assert (rows[UNREADABLE].group_sharing, rows[UNREADABLE].plan, rows[UNREADABLE].plan_reason) == (
            "unknown",
            "blocked",
            "evidence_unavailable",
        )
        assert (rows[UNGRANTED].plan, rows[UNGRANTED].plan_reason) == ("blocked", "not_granted")
        assert (rows[FENCED].plan, rows[FENCED].plan_reason) == ("blocked", "fenced")
        # The unreadable group read never leaks a service address, and every
        # blocked row names its reason instead of silently skipping the item.
        assert "service.example" not in plan.model_dump_json()
        assert all(row.plan_reason is not None for row in plan.dependencies if row.plan == "blocked")
        assert all(row.plan_reason is None for row in plan.dependencies if row.plan == "share")
        assert dependencies.calls == 1
        assert set(sharing.calls) == {
            ITEM,
            SHAREABLE,
            LAYER,
            MAPSVC,
            IMAGESVC,
            VECTORSVC,
            SCENE,
            FOREIGN,
            ELSEWHERE,
            BROAD,
            IN_GROUP,
            UNREADABLE,
            UNGRANTED,
            FENCED,
        }

    asyncio.run(run())


def _classify_policy(*item_ids: str) -> GroupSharingPolicy:
    return GroupSharingPolicy(True, False, PORTAL, _grants(*item_ids))


def _elsewhere_node() -> DependencyNode:
    return DependencyNode(
        key=ELSEWHERE,
        kind="item",
        target=ELSEWHERE,
        depth=1,
        state="observed",
        item=_item(ELSEWHERE, title="Shared elsewhere", sharing="shared"),
    )


def test_classify_shared_with_other_groups_and_target_absent_is_share() -> None:
    # Gap 2: the backend no longer returns `shared_with_other_groups` as a
    # block. A granted row shared with another group but not the target falls
    # through to the ownership, type and grant checks and is marked `share`
    # with no reason — never `none` + `shared_with_other_groups`, which the
    # frontend validator would refuse.
    row = _classify(
        _elsewhere_node(),
        [VisibleItemGroup(id=OTHER, title="Other group")],
        "observed",
        GROUP,
        _classify_policy(ELSEWHERE),
        ALICE,
    )
    assert (row.group_sharing, row.plan, row.plan_reason) == ("not_shared", "share", None)
    assert row.note == "Not shared with the selected group yet; sharing adds this group and keeps any others."


def test_classify_shared_with_other_groups_and_target_present_is_none_already_shared() -> None:
    # Only the target already being shared blocks with a no-change row.
    row = _classify(
        _elsewhere_node(),
        [
            VisibleItemGroup(id=OTHER, title="Other group"),
            VisibleItemGroup(id=GROUP, title="Planning"),
        ],
        "observed",
        GROUP,
        _classify_policy(ELSEWHERE),
        ALICE,
    )
    assert (row.group_sharing, row.plan, row.plan_reason) == ("shared", "none", "already_shared")


def test_classify_shared_with_other_groups_without_a_grant_stays_blocked() -> None:
    # Sharing elsewhere does not bypass the checks below it: without a grant
    # for the target the row still blocks, with the grant reason — not with
    # `shared_with_other_groups`.
    row = _classify(
        _elsewhere_node(),
        [VisibleItemGroup(id=OTHER, title="Other group")],
        "observed",
        GROUP,
        _classify_policy(),
        ALICE,
    )
    assert (row.group_sharing, row.plan, row.plan_reason) == ("not_shared", "blocked", "not_granted")


def test_plan_for_another_username_is_refused_before_any_portal_read() -> None:
    async def run() -> None:
        dependencies = Dependencies()
        service = _service(dependencies=dependencies)
        with pytest.raises(OperationsError) as error:
            await service.plan(ITEM, GROUP, "bob")
        assert error.value.code == "GROUP_SHARING_SUBJECT_MISMATCH"
        assert dependencies.calls == 0

    asyncio.run(run())


@pytest.mark.parametrize(
    "changes,code",
    [
        (dict(group_sharing_enabled=False), "GROUP_SHARING_DISABLED"),
        (dict(group_sharing_read_only=True), "GROUP_SHARING_READ_ONLY"),
    ],
)
def test_plan_refuses_when_governed_sharing_is_not_writable(changes: dict[str, object], code: str) -> None:
    async def run() -> None:
        service = _service(settings=_settings(**changes))
        with pytest.raises(OperationsError) as error:
            await service.plan(ITEM, GROUP, "alice")
        assert error.value.code == code

    asyncio.run(run())


def test_policy_grant_check_is_non_raising_and_require_keeps_its_codes() -> None:
    policy = GroupSharingPolicy(True, False, PORTAL, _grants(ITEM))
    assert policy.granted(ALICE, ITEM, GROUP, "share") is True
    assert policy.granted(ALICE, ITEM, GROUP, "unshare") is True
    assert policy.granted(ALICE, SHAREABLE, GROUP, "share") is False
    assert policy.granted(ALICE, ITEM, OTHER, "share") is False
    with pytest.raises(OperationsError) as error:
        policy.require(ALICE, SHAREABLE, GROUP, "share")
    assert error.value.code == "GROUP_SHARING_NOT_GRANTED"
    with pytest.raises(OperationsError) as error:
        GroupSharingPolicy(False, False, PORTAL, []).require_writable()
    assert error.value.code == "GROUP_SHARING_DISABLED"
    with pytest.raises(OperationsError) as error:
        GroupSharingPolicy(True, True, PORTAL, []).require_writable()
    assert error.value.code == "GROUP_SHARING_READ_ONLY"


def test_plan_route_returns_bounded_plan_without_a_write() -> None:
    service = _service()
    app = FastAPI()
    register_auth_errors(app)
    app.include_router(group_sharing_router)
    app.dependency_overrides[reader] = lambda: SimpleNamespace(confirm=lambda: None)

    class Factory:
        def plan_for_session(self, lease: object) -> DependencySharingPlanService:
            return service

    app.state.group_sharing_previews = Factory()

    async def run() -> None:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            response = await client.get(
                f"/api/group-sharing/dependencies?item_id={ITEM}&group_id={GROUP}&username=alice"
            )
            assert response.status_code == 200
            payload = response.json()
            assert payload["item_id"] == ITEM and payload["group_id"] == GROUP
            assert payload["root"]["plan"] == "share"
            assert len(payload["dependencies"]) == 15
            assert payload["sharing_applied"] is False
            refused = await client.get(
                f"/api/group-sharing/dependencies?item_id={ITEM}&group_id={GROUP}&username=alice&extra=1"
            )
            assert refused.status_code == 422

    asyncio.run(run())


def test_store_fenced_peek_reports_a_live_fence_without_releasing_it(tmp_path: Path) -> None:
    async def run() -> None:
        path = tmp_path / "sharing.sqlite3"
        async with storage(path) as (store, _clock, _database):
            assert await store.fenced(ALICE, ITEM) is False
            preview, claim = await claimed(store)
            assert preview.id and claim.id
            assert await store.fenced(ALICE, ITEM) is True
            # The peek is read-only: the fence is still live afterwards.
            assert await store.fenced(ALICE, ITEM) is True
            assert await store.fenced(ALICE, SHAREABLE) is False
            assert await store.fenced(ALICE, ITEM) is True

    asyncio.run(run())
