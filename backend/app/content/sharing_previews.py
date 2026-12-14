"""Current-policy and native-evidence-bound saved previews; no native mutation transport."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from hashlib import sha256

from app.auth.connections import ConnectionFactory
from app.auth.store import SessionLease
from app.clients.observer import RequestObserver
from app.clients.sharing import PortalAuthenticationError
from app.content.sharing_action_models import (
    SharingActionOriginal,
    SharingDependencyOriginal,
    admin_note_for,
)
from app.content.sharing_action_store import GroupSharingActionStore
from app.content.sharing_approval_models import ApprovalKey
from app.content.sharing_approval_service import GroupSharingApprovalService
from app.content.sharing_approval_store import GroupSharingApprovalStore
from app.content.sharing_dependencies import DependencySharingPlanService
from app.content.sharing_dispatch import GroupSharingDispatchService
from app.content.sharing_impact import GroupSharingImpactService, GroupSharingInspection
from app.content.sharing_permissions import GroupSharingPolicy
from app.content.sharing_preview_models import (
    SharingPreviewRequest,
    SharingRequestsPage,
    SharingRequestView,
    public_record,
)
from app.core.clock import Clock
from app.core.config import Settings
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor
from app.storage.database import Database, StorageUnavailable

log = logging.getLogger("enterprise_console.content")


def changed() -> OperationsError:
    return OperationsError(
        409,
        "GROUP_SHARING_CONFIGURATION_CHANGED",
        "Current sharing configuration changed. Read a new preview.",
    )


@dataclass(frozen=True, repr=False)
class SavedSharingPreview:
    view: SharingRequestView
    confirm_current: Callable[[], None]


class GroupSharingPreviewService:
    def __init__(
        self,
        store: GroupSharingActionStore,
        actor: Actor,
        session_ref: str,
        impact: GroupSharingImpactService,
        owner: Callable[[], Settings],
        approvals: GroupSharingApprovalStore | None = None,
    ):
        self._store, self._actor, self._session_ref = store, actor, session_ref
        self._impact, self._owner = impact, owner
        self._approvals = approvals

    async def _approved_keys(self) -> frozenset[ApprovalKey]:
        if self._approvals is None:
            return frozenset()
        return await self._approvals.approved_keys(self._actor)

    def _policy(self, request: SharingPreviewRequest, approved: frozenset[ApprovalKey]) -> GroupSharingPolicy:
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
            raise changed() from None
        # Recovery capacity is reserved later at claim; establish its current exact grant now too.
        for operation in ("share", "unshare"):
            policy.require(self._actor, request.item_id, request.group_id, operation)
        return policy

    async def preview(self, request: SharingPreviewRequest) -> SavedSharingPreview:
        approved = await self._approved_keys()
        policy = self._policy(request, approved)
        if request.operation == "share":
            # Fail fast on a fenced item before any Portal evidence read, so a
            # preview that can never apply is never saved. A stale fence (its
            # owning unshare already completed accepted) is released by this
            # check instead of refused. Unshare previews are not gated: the
            # fence must exist for a recovery or direct unshare to claim.
            await self._store.check_shareable(self._actor, request.item_id)
        inspection = await self._impact.prepare(
            request.item_id, request.group_id, request.username, request.operation
        )

        def current() -> None:
            # The approval set is frozen at preview start: a revocation after
            # the preview was saved is caught at apply, which reloads it.
            if self._policy(request, approved).fingerprint != policy.fingerprint:
                raise changed()
            inspection.native.confirm_current()

        current()
        original = _original(request, inspection, policy.fingerprint)
        record = await self._store.create_preview(self._actor, self._session_ref, original, confirm=current)
        current()
        # Audit link only: a failed attach never invalidates the saved preview.
        if self._approvals is not None:
            try:
                await self._approvals.attach(
                    self._actor,
                    request.item_id,
                    request.group_id,
                    request.operation,
                    preview_id=record.id,
                )
            except (OperationsError, StorageUnavailable) as error:
                log.warning(
                    "Sharing preview saved, but approval audit linkage failed: %s", type(error).__name__
                )
        return SavedSharingPreview(public_record(record), current)

    async def status(self, identifier: str) -> SharingRequestView:
        return public_record(await self._store.owned(self._actor, identifier, confirm=self._owner))

    async def history(self, start: int) -> SharingRequestsPage:
        page = await self._store.history(self._actor, start=start, confirm=self._owner)
        return SharingRequestsPage(
            records=tuple(public_record(row) for row in page.records),
            next_start=page.next_start,
            limited=page.limited,
        )


def _original(
    request: SharingPreviewRequest, inspection: GroupSharingInspection, policy_ref: str
) -> SharingActionOriginal:
    report, native = inspection.report, inspection.native
    item, group = native.snapshot.item, native.snapshot.group
    if (
        (item.id, group.id, report.item_id, report.group_id, report.subject.username, report.subject.group_id)
        != (
            request.item_id,
            request.group_id,
            request.item_id,
            request.group_id,
            request.username,
            request.group_id,
        )
        # A share adds the target to the observed list; an unshare removes
        # it. Either way the observed list is the before-state the preview
        # records, including a non-empty list for an additive share.
        or (request.operation == "share" and request.group_id in item.groups)
        or (request.operation == "unshare" and request.group_id not in item.groups)
    ):
        raise OperationsError(
            409, "GROUP_SHARING_EVIDENCE_UNVERIFIED", "Selected sharing evidence is unverified."
        )
    return SharingActionOriginal(
        operation=request.operation,
        item_id=item.id,
        group_id=group.id,
        subject=request.username,
        # The administrator context comes from the same native evidence
        # that verified the item: the signed-in user's Portal role, never
        # a frontend claim. An administrator acting for another owner is
        # named in the note; any other case reports no note.
        is_admin=native.snapshot.principal.is_admin,
        admin_note=admin_note_for(native.snapshot.principal.is_admin, item.owner, request.username),
        item_title=item.title,
        item_type=item.kind,
        item_modified_ms=item.modified_ms,
        group_modified_ms=group.modified_ms,
        group_title=group.title,
        group_owner=group.owner,
        group_access=group.access,
        caller_membership=group.caller_membership,
        before_groups=tuple(item.groups),
        membership=report.subject.state,
        memberships_truncated=report.subject.memberships_truncated,
        dependencies=tuple(
            SharingDependencyOriginal(
                key=sha256(row.key.encode("utf-8")).hexdigest() if row.kind == "url" else row.key,
                kind=row.kind,
                state=row.state,
                depth=row.depth,
                sharing=row.sharing,
            )
            for row in report.dependencies
        ),
        dependency_edges=report.dependency_edges,
        dependencies_truncated=report.dependencies_truncated,
        policy_ref=policy_ref,
        evidence_ref=native.fingerprint,
    )


class GroupSharingPreviewFactory:
    def __init__(
        self,
        database: Database,
        connections: ConnectionFactory,
        current_settings: Callable[[], Settings],
        *,
        clock: Clock | None = None,
    ):
        self._database, self._connections, self._settings = database, connections, current_settings
        self._clock = clock or Clock()
        initial = current_settings()
        self._portal, self._origin = TrustedTarget(initial.portal_url), initial.console_origin

    def _session_scope(self, lease: SessionLease):
        """Actor, session reference and current-settings fence for one signed-in lease."""
        if not isinstance(lease, SessionLease):
            raise PortalAuthenticationError()
        actor = Actor(self._portal.base_url, lease.username)
        session_ref = lease.session_reference()

        def owner() -> Settings:
            lease.confirm()
            settings = self._settings()
            try:
                same = (
                    TrustedTarget(settings.portal_url) == self._portal
                    and settings.console_origin == self._origin
                )
            except ValueError:
                same = False
            if not same:
                raise changed()
            if lease.username != actor.username or lease.session_reference() != session_ref:
                raise not_found()
            return settings

        owner()
        return actor, session_ref, owner

    def for_session(
        self, lease: SessionLease, observer: RequestObserver | None = None
    ) -> GroupSharingPreviewService:
        actor, session_ref, owner = self._session_scope(lease)
        impact = self._connections.for_session(
            lease, observer, sharing_clock=self._clock
        ).group_sharing_impact
        if impact is None:
            raise RuntimeError("Signed-in group-sharing evidence is required.")
        return GroupSharingPreviewService(
            GroupSharingActionStore(self._database, self._clock),
            actor,
            session_ref,
            impact,
            owner,
            GroupSharingApprovalStore(self._database),
        )

    def approvals_for_session(self, lease: SessionLease) -> GroupSharingApprovalService:
        """Record/list/revoke service for the same signed-in lease."""
        actor, _session_ref, owner = self._session_scope(lease)
        return GroupSharingApprovalService(GroupSharingApprovalStore(self._database), actor, owner)

    def plan_for_session(
        self, lease: SessionLease, observer: RequestObserver | None = None
    ) -> DependencySharingPlanService:
        """Read-only share-with-dependencies plan for the same signed-in lease."""
        actor, _session_ref, owner = self._session_scope(lease)
        services = self._connections.for_session(lease, observer, sharing_clock=self._clock)
        if services.dependencies is None or services.item_sharing is None:
            raise RuntimeError("Signed-in group-sharing evidence is required.")
        return DependencySharingPlanService(
            GroupSharingActionStore(self._database, self._clock),
            actor,
            services.dependencies,
            services.item_sharing,
            owner,
            GroupSharingApprovalStore(self._database),
        )

    def actions_for_session(
        self, lease: SessionLease, observer: RequestObserver | None = None
    ) -> GroupSharingDispatchService:
        """One-shot apply/recovery service for the same signed-in lease."""
        actor, session_ref, owner = self._session_scope(lease)
        services = self._connections.for_session(lease, observer, sharing_clock=self._clock)
        if services.group_sharing_impact is None or services.item_sharing is None:
            raise RuntimeError("Signed-in group-sharing evidence is required.")
        return GroupSharingDispatchService(
            GroupSharingActionStore(self._database, self._clock),
            actor,
            session_ref,
            services.group_sharing_impact,
            services.item_sharing,
            owner,
            clock=self._clock,
            approvals=GroupSharingApprovalStore(self._database),
        )
