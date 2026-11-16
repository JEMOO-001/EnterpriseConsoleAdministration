"""In-Console approval service: record, list, and revoke sharing approvals.

Recording an approval is the Console-side permission for one exact sharing
change; it never reads Portal evidence and never authorizes a change by
itself. The subject of every approval is the signed-in actor, so one operator
can never approve a change for someone else.
"""

from collections.abc import Callable

from app.content.sharing_approval_models import (
    SharingApprovalRequest,
    SharingApprovalsPage,
    SharingApprovalView,
    approval_view,
)
from app.content.sharing_approval_store import GroupSharingApprovalStore
from app.content.sharing_preview_models import require_subject_is_actor
from app.core.config import Settings
from app.operations.policy import not_found
from app.operations.records import Actor


class GroupSharingApprovalService:
    def __init__(
        self,
        store: GroupSharingApprovalStore,
        actor: Actor,
        owner: Callable[[], Settings],
    ) -> None:
        self._store, self._actor, self._owner = store, actor, owner

    async def record(self, request: SharingApprovalRequest) -> SharingApprovalView:
        """Record one exact approval for the signed-in actor's own change."""
        self._owner()
        require_subject_is_actor(self._actor.username, request.username)
        record = await self._store.record(
            self._actor,
            request.item_id,
            request.group_id,
            request.operation,
            item_title=request.item_title,
            group_title=request.group_title,
        )
        return approval_view(record)

    async def record_pair(
        self,
        item_id: str,
        group_id: str,
        username: str,
        *,
        item_title: str | None = None,
        group_title: str | None = None,
    ) -> tuple[SharingApprovalView, SharingApprovalView]:
        """Record the share AND unshare approvals for one item and group.

        A governed preview has always required both legs (the unshare leg is
        the recovery capacity for the share), and the .env workflow always
        wrote the pair. The Console confirm tick records the same pair as two
        separate per-operation records; each can be revoked independently.
        """
        self._owner()
        require_subject_is_actor(self._actor.username, username)
        share, unshare = await self._store.record_pair(
            self._actor, item_id, group_id, item_title=item_title, group_title=group_title
        )
        return approval_view(share), approval_view(unshare)

    async def list(self) -> SharingApprovalsPage:
        self._owner()
        records, limited = await self._store.list_for_actor(self._actor)
        return SharingApprovalsPage(approvals=tuple(approval_view(row) for row in records), limited=limited)

    async def revoke(self, identifier: str) -> SharingApprovalView:
        self._owner()
        if type(identifier) is not str:
            raise not_found()
        record = await self._store.revoke(self._actor, identifier)
        return approval_view(record)
