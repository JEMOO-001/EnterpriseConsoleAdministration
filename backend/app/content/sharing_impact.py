"""Bounded read-only inspection before a future governed group-sharing action.

This service reports a named user's membership evidence and current dependency facts.
It never changes sharing, predicts effective access, or makes dependency items compatible.
"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from app.access.service import AccessService
from app.clients.sharing import SharingError
from app.content.models import DependencyNode, GroupSharingImpactReport, SharingImpactDependency
from app.content.sharing_authority import (
    NativeSharingEvidence,
    SharingEvidenceReader,
    SharingItem,
    stale,
    unverified,
)
from app.content.sharing_evidence import selected_id
from app.content.sharing_preview_models import require_subject_is_actor
from app.dependencies.service import DependencyService
from app.directory.query import normalize_username
from app.inventory.client import InventoryClient
from app.operations.policy import OperationsError
from app.operations.records import Actor


@dataclass(frozen=True, repr=False)
class GroupSharingInspection:
    report: GroupSharingImpactReport
    native: NativeSharingEvidence


class GroupSharingImpactService:
    DEADLINE_SECONDS = 25.0

    def __init__(
        self,
        evidence: SharingEvidenceReader,
        dependencies: DependencyService,
        access: AccessService,
        actor: Actor,
        current: Callable[[], None],
    ):
        self._evidence = evidence
        self._dependencies = dependencies
        self._access = access
        self._actor = actor
        self._current = current

    def dispatch_client(self) -> InventoryClient:
        """Session-bound native client for the one fixed dispatch POST, via the evidence reader."""
        return self._evidence.native_client()

    async def inspect(
        self,
        item_id: str,
        group_id: str,
        username: str,
        operation: str = "share",
        *,
        include_dependencies: bool = True,
    ) -> GroupSharingImpactReport:
        return (
            await self.prepare(
                item_id, group_id, username, operation, include_dependencies=include_dependencies
            )
        ).report

    async def prepare(
        self,
        item_id: str,
        group_id: str,
        username: str,
        operation: str = "share",
        *,
        include_dependencies: bool = True,
    ) -> GroupSharingInspection:
        """Retain the same private evidence/freshness witness for preview persistence."""
        self._current()
        try:
            item_id, group_id = selected_id(item_id), selected_id(group_id)
            username = normalize_username(username)
        except ValueError:
            raise SharingError("INVALID_INPUT", "Choose one valid item, group, and username.", 422) from None
        # The membership evidence below is only meaningful for the operator who acts:
        # a preview for another username would misattribute the record and the
        # "reported member" prerequisite. This also binds the standalone impact
        # endpoint and the apply-time re-evidence, which both flow through here.
        require_subject_is_actor(self._actor.username, username)
        deadline = asyncio.timeout(self.DEADLINE_SECONDS)
        try:
            async with deadline:
                async with asyncio.TaskGroup() as tasks:
                    candidate_task = tasks.create_task(
                        self._evidence.observe(self._actor, item_id, group_id, operation)
                    )
                    dependency_task = (
                        tasks.create_task(self._dependencies.inspect(item_id))
                        if include_dependencies
                        else None
                    )
                    membership_task = tasks.create_task(self._access.group_membership(username, group_id))
        except BaseExceptionGroup as failure:
            raise _first_failure(failure) from None
        except TimeoutError:
            if not deadline.expired():
                raise
            self._current()
            raise OperationsError(
                504,
                "GROUP_SHARING_IMPACT_TIMEOUT",
                "The bounded group-sharing impact inspection exceeded its time limit.",
            ) from None

        candidate = candidate_task.result()
        subject = membership_task.result()
        candidate.confirm_current()
        self._current()

        if operation == "share" and candidate.snapshot.item.owner != self._actor.username:
            # An administrator sharing on the owner's behalf: the share can
            # only work if the OWNER is a member of the target group — the
            # group read reports the caller's membership, not the owner's,
            # so the owner's own profile is the evidence. A publisher never
            # reaches this: the owner is the actor, whose membership the
            # group evidence already proved.
            owner_state = await self._access.group_membership(candidate.snapshot.item.owner, group_id)
            if owner_state.state == "not_reported":
                raise _owner_not_member(
                    candidate.snapshot.item.owner, candidate.snapshot.group.title, group_id
                )
            if owner_state.state != "reported_member":
                raise unverified()
            candidate.confirm_current()
            self._current()

        if dependency_task is None:
            # Apply-time re-evidence: the dependency tree was already inspected
            # for the preview, and the native fingerprint below covers the root
            # item, so re-walking it would only repeat the same Portal reads.
            # The root sharing follows from the evidence itself: the candidate
            # lists its observed groups, empty for a private item.
            dependency_rows: list[SharingImpactDependency] = []
            dependency_edges, dependencies_truncated = 0, False
            scope = "root_only"
            observed_item_sharing = "shared" if candidate.snapshot.item.groups else "private"
            dependency_limitation = (
                "Dependencies were not re-inspected at apply; the native evidence "
                "fingerprint already covers the root item."
            )
        else:
            dependency_report = dependency_task.result()
            root = next((node for node in dependency_report.nodes if node.key == item_id), None)
            if not _same_private_root(root, candidate.snapshot.item, operation):
                raise stale()
            dependency_rows = [_dependency(node) for node in dependency_report.nodes if node.key != item_id]
            dependency_edges = len(dependency_report.edges)
            dependencies_truncated = dependency_report.truncated
            scope = dependency_report.scope
            observed_item_sharing = (
                "shared"
                if root is not None and root.item is not None and root.item.sharing == "shared"
                else "private"
            )
            dependency_limitation = (
                "Dependency evidence is bounded to 25 nodes, 80 links, depth 3 and 20 seconds; "
                "truncation is explicit."
            )

        report = GroupSharingImpactReport(
            item_id=item_id,
            item_title=candidate.snapshot.item.title,
            item_type=candidate.snapshot.item.kind,
            observed_item_sharing=observed_item_sharing,
            group_id=group_id,
            group_title=candidate.snapshot.group.title,
            group_access=candidate.snapshot.group.access,
            subject=subject,
            dependencies=dependency_rows,
            dependency_edges=dependency_edges,
            dependencies_truncated=dependencies_truncated,
            checked_at=datetime.now(UTC),
            scope=scope,
            limitations=(
                "Read-only inspection only: no share, unshare, grant, or other Portal change was requested.",
                "A reported group membership is only a sharing prerequisite; it does not test sign-in or effective access.",
                "Only the selected root item is a future change candidate. Dependency items remain unchanged.",
                dependency_limitation,
                "Service security, custom code, embedded resources, hidden references, and native external edits are not tested.",
                "Dependency URLs are not contacted, and their raw addresses are not included in this report.",
            ),
        )
        return GroupSharingInspection(report, candidate)


def _owner_not_member(owner: str, group_title: str, group_id: str) -> OperationsError:
    """The item owner is not a member of the target group, so Portal cannot
    share the item with it. Names the owner and the group, and the fix, so
    the operator is never left with the coarse evidence error."""
    return OperationsError(
        409,
        "GROUP_SHARING_OWNER_NOT_GROUP_MEMBER",
        f"Item owner {owner} is not a member of the {group_title} group ({group_id}). "
        "Add the owner to the group first, then share again.",
    )


def _same_private_root(node: DependencyNode | None, candidate: SharingItem, operation: str = "share") -> bool:
    item = node.item if node is not None else None
    # The evidence reader already proved the exact group list for this operation;
    # the dependency root only has to cohere with the same item. Either
    # operation may now see a group-shared root ("shared", or "private" where
    # Portal keeps the item access private while listing the group).
    expected_sharing = ("private", "shared")
    return bool(
        node is not None
        and node.state == "observed"
        and item is not None
        and item.id == candidate.id
        and item.owner == candidate.owner
        and item.title == candidate.title
        and item.item_type == candidate.kind
        and item.modified_ms == candidate.modified_ms
        and item.sharing in expected_sharing
    )


def _dependency(node: DependencyNode) -> SharingImpactDependency:
    if node.kind == "url":
        return SharingImpactDependency(
            key=node.key,
            kind="url",
            depth=node.depth,
            state=node.state,
            note="External or service address was not contacted; its access remains unknown.",
        )
    item = node.item
    if item is None:
        note = "Item metadata was unavailable; dependency access remains unknown."
    elif item.sharing in ("public", "org"):
        note = (
            "Portal reports broad item sharing. This is not a test of service access or proof "
            "that the selected user can use this dependency."
        )
    else:
        note = (
            "Dependency sharing remains unchanged. Group membership and hidden ACLs were not "
            "compared for this dependency."
        )
    return SharingImpactDependency(
        key=node.key,
        kind="item",
        depth=node.depth,
        state=node.state,
        title=item.title if item is not None else None,
        sharing=item.sharing if item is not None else None,
        note=note,
    )


def _first_failure(group: BaseExceptionGroup) -> BaseException:
    failure = group.exceptions[0]
    return _first_failure(failure) if isinstance(failure, BaseExceptionGroup) else failure
