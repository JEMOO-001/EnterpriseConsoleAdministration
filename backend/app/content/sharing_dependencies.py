"""Read-only share-with-dependencies plan for one item and one group.

Portal shares items individually: sharing a Web Map does not share its feature
layers, and sharing an app does not share its web maps or layers. This service
reports, per dependency, whether the chosen group can already reach it and
whether the Console could share it through the existing governed per-item
preview path. It never changes sharing, grants, or fences: a row marked to
share still needs its own saved preview, confirmation, apply, and recheck, and
a row marked blocked is never previewed by the batch.
"""

import asyncio
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal

from app.content.models import (
    DependencyNode,
    DependencyPlanReason,
    DependencyReport,
    DependencySharingPlan,
    DependencySharingPlanRow,
    VisibleItemGroup,
)
from app.content.sharing import ItemSharingService
from app.content.sharing_action_store import GroupSharingActionStore
from app.content.sharing_approval_models import ApprovalKey
from app.content.sharing_approval_store import GroupSharingApprovalStore
from app.content.sharing_evidence import GOVERNED_SHARING_ITEM_TYPES, selected_id
from app.content.sharing_permissions import GroupSharingPolicy
from app.content.sharing_preview_models import require_subject_is_actor
from app.core.config import Settings
from app.dependencies.service import DependencyService
from app.directory.query import normalize_username
from app.operations.policy import OperationsError
from app.operations.records import Actor

# Cooperative budget for the whole plan; rows that never finish inside it are
# reported unknown, never dropped.
READ_SECONDS = 25.0
# Rows run concurrently, bounded so one plan cannot starve interactive reads.
ROW_CONCURRENCY = 4
LIMITATIONS = (
    "Read-only plan only: no share, unshare, grant, or other Portal change was requested.",
    "Each item marked to share still needs its own saved preview, confirmation, apply, and recheck; this plan does not prove the preview will succeed.",
    "A blocked item is never shared by the batch; share it in Portal itself or fix the named reason first.",
    "A hosted service goes through the same per-item preview, confirmation, apply, and recheck as a referenced service; the dependency plan marks it to share and its own preview is the check that decides.",
    "Dependency evidence is bounded to 25 nodes, 80 links, depth 3 and 25 seconds; truncation is explicit.",
    "Group sharing state comes from the groups Portal reported for each item; hidden groups may exist.",
    "Service security, custom code, embedded resources, hidden references, and native external edits are not tested.",
)


def _changed() -> OperationsError:
    return OperationsError(
        409,
        "GROUP_SHARING_CONFIGURATION_CHANGED",
        "Current sharing configuration changed. Read a new plan.",
    )


class DependencySharingPlanService:
    def __init__(
        self,
        store: GroupSharingActionStore,
        actor: Actor,
        dependencies: DependencyService,
        item_sharing: ItemSharingService,
        owner: Callable[[], Settings],
        approvals: GroupSharingApprovalStore | None = None,
    ) -> None:
        self._store, self._actor = store, actor
        self._dependencies, self._item_sharing = dependencies, item_sharing
        self._owner = owner
        self._approvals = approvals

    async def _approved_keys(self) -> frozenset[ApprovalKey]:
        if self._approvals is None:
            return frozenset()
        return await self._approvals.approved_keys(self._actor)

    def _policy(self, approved: frozenset[ApprovalKey]) -> GroupSharingPolicy:
        settings = self._owner()
        try:
            policy = GroupSharingPolicy(
                settings.group_sharing_enabled,
                settings.group_sharing_read_only,
                settings.portal_url,
                settings.group_sharing_grants,
                approved,
            )
        except ValueError:
            raise _changed() from None
        policy.require_writable()
        return policy

    async def plan(self, item_id: str, group_id: str, username: str) -> DependencySharingPlan:
        try:
            item_id, group_id = selected_id(item_id), selected_id(group_id)
            username = normalize_username(username)
        except ValueError:
            raise OperationsError(
                422, "INVALID_INPUT", "Choose one valid item, group, and username."
            ) from None
        require_subject_is_actor(self._actor.username, username)
        policy = self._policy(await self._approved_keys())
        report, rows = await self._read_rows(item_id, group_id, policy)
        root, dependencies = _split_root(report, rows, item_id)
        return DependencySharingPlan(
            item_id=item_id,
            group_id=group_id,
            username=username,
            root=root,
            dependencies=dependencies,
            dependencies_truncated=report.truncated,
            checked_at=datetime.now(UTC),
            scope=report.scope,
            limitations=LIMITATIONS,
        )

    async def _read_rows(
        self, item_id: str, group_id: str, policy: GroupSharingPolicy
    ) -> tuple[DependencyReport, list[DependencySharingPlanRow]]:
        report: DependencyReport | None = None
        rows: list[DependencySharingPlanRow | None] = []
        deadline = asyncio.timeout(READ_SECONDS)
        try:
            async with deadline:
                report = await self._dependencies.inspect(item_id)
                rows = [None] * len(report.nodes)
                semaphore = asyncio.Semaphore(ROW_CONCURRENCY)
                async with asyncio.TaskGroup() as tasks:
                    for index, node in enumerate(report.nodes):
                        tasks.create_task(self._bounded_row(index, node, group_id, policy, semaphore, rows))
        except TimeoutError:
            if not deadline.expired():
                raise
        if report is None:
            # The dependency inspection itself never finished inside the budget.
            raise OperationsError(
                504,
                "GROUP_SHARING_PLAN_TIMEOUT",
                "The dependency sharing plan exceeded its time limit.",
            )
        return report, [
            _unknown(node) if row is None else row for node, row in zip(report.nodes, rows, strict=True)
        ]

    async def _bounded_row(
        self,
        index: int,
        node: DependencyNode,
        group_id: str,
        policy: GroupSharingPolicy,
        semaphore: asyncio.Semaphore,
        rows: list[DependencySharingPlanRow | None],
    ) -> None:
        async with semaphore:
            rows[index] = await self._row(node, group_id, policy)

    async def _row(
        self, node: DependencyNode, group_id: str, policy: GroupSharingPolicy
    ) -> DependencySharingPlanRow:
        if node.kind == "url":
            return DependencySharingPlanRow(
                key=node.key,
                kind="url",
                depth=node.depth,
                group_sharing="unknown",
                plan="blocked",
                plan_reason="external_reference",
                note=(
                    "This is a service or external address, not a Portal item. "
                    "It cannot be shared through the Console; its own sharing decides who can reach it."
                ),
            )
        item = node.item
        if node.state != "observed" or item is None:
            return _blocked(
                node,
                "unknown",
                "evidence_unavailable",
                "Portal did not report this item, so sharing with the group could not be checked.",
            )
        try:
            sharing = await self._item_sharing.read(node.key)
        except Exception:
            return _blocked(
                node,
                "unknown",
                "evidence_unavailable",
                "Portal did not report this item's groups, so sharing with the group could not be checked.",
            )
        row = _classify(node, sharing.groups, sharing.group_evidence, group_id, policy, self._actor)
        if row.plan != "share":
            return row
        try:
            fenced = await self._store.fenced(self._actor, node.key)
        except Exception:
            # The fence peek is advisory: the per-item preview refuses a fenced
            # item with a clear error, and that failure is reported per item.
            return row
        if not fenced:
            return row
        return _blocked(
            node,
            "not_shared",
            "fenced",
            "This item is fenced by an earlier sharing action and cannot be shared again yet.",
        )


def _split_root(
    report: DependencyReport, rows: list[DependencySharingPlanRow], item_id: str
) -> tuple[DependencySharingPlanRow, list[DependencySharingPlanRow]]:
    for node, row in zip(report.nodes, rows, strict=True):
        if node.key == item_id:
            return row, [other for other in rows if other is not row]
    return (
        DependencySharingPlanRow(
            key=item_id,
            item_id=item_id,
            kind="item",
            depth=0,
            group_sharing="unknown",
            plan="blocked",
            plan_reason="evidence_unavailable",
            note="Portal did not report the selected item, so sharing with the group could not be checked.",
        ),
        rows,
    )


def _blocked(
    node: DependencyNode,
    group_sharing: Literal["shared", "not_shared", "unknown"],
    reason: DependencyPlanReason,
    note: str,
) -> DependencySharingPlanRow:
    item = node.item
    return DependencySharingPlanRow(
        key=node.key,
        item_id=node.key if node.kind == "item" else None,
        title=item.title if item is not None else None,
        item_type=item.item_type if item is not None else None,
        kind=node.kind,
        depth=node.depth,
        group_sharing=group_sharing,
        plan="blocked",
        plan_reason=reason,
        note=note,
    )


def _unknown(node: DependencyNode) -> DependencySharingPlanRow:
    return _blocked(
        node,
        "unknown",
        "evidence_unavailable",
        "The plan time limit ended before this item's sharing could be checked.",
    )


def _classify(
    node: DependencyNode,
    groups: list[VisibleItemGroup],
    group_evidence: str,
    group_id: str,
    policy: GroupSharingPolicy,
    actor: Actor,
) -> DependencySharingPlanRow:
    item = node.item
    assert item is not None
    group_ids = {entry.id for entry in groups}
    title, item_type = item.title, item.item_type

    def row(
        group_sharing: Literal["shared", "not_shared", "unknown"],
        plan: Literal["share", "none", "blocked"],
        reason: DependencyPlanReason | None,
        note: str,
    ) -> DependencySharingPlanRow:
        return DependencySharingPlanRow(
            key=node.key,
            item_id=node.key,
            title=title,
            item_type=item_type,
            kind="item",
            depth=node.depth,
            group_sharing=group_sharing,
            plan=plan,
            plan_reason=reason,
            note=note,
        )

    if group_id in group_ids:
        return row("shared", "none", "already_shared", "Already shared with the selected group.")
    if group_evidence == "unavailable":
        return row(
            "unknown",
            "blocked",
            "evidence_unavailable",
            "Portal did not report this item's groups, so sharing with the group could not be checked.",
        )
    if item.sharing in ("public", "org"):
        audience = "everyone" if item.sharing == "public" else "everyone in the organization"
        return row(
            "not_shared",
            "none",
            "broad_sharing",
            f"Shared with {audience}, so group members can already open it.",
        )
    if group_ids:
        return row(
            "not_shared",
            "blocked",
            "shared_with_other_groups",
            "Shared with other groups, but not this one. Governed sharing only shares a private item with no groups yet.",
        )
    if item.sharing == "unknown":
        return row(
            "unknown",
            "blocked",
            "evidence_unavailable",
            "Portal did not report this item's sharing, so sharing with the group could not be checked.",
        )
    if item.owner != actor.username:
        return row(
            "not_shared",
            "blocked",
            "not_owned",
            f"Owned by {item.owner}. Only the owner can share it through the Console.",
        )
    if item_type not in GOVERNED_SHARING_ITEM_TYPES:
        supported = ", ".join(GOVERNED_SHARING_ITEM_TYPES)
        return row(
            "not_shared",
            "blocked",
            "unsupported_type",
            f"Governed sharing supports {supported} items only. A {item_type} must be shared in Portal itself.",
        )
    if not policy.granted(actor, node.key, group_id, "share") or not policy.granted(
        actor, node.key, group_id, "unshare"
    ):
        return row(
            "not_shared",
            "blocked",
            "not_granted",
            "No Console grant or in-Console approval covers sharing this item with the selected group, for both share and unshare. Approve it in the Console to share it.",
        )
    return row(
        "not_shared",
        "share",
        None,
        "Private and not shared with the selected group yet.",
    )
