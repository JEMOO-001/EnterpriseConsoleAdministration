"""Closed public contracts and the stored record for in-Console sharing approvals.

An approval is the in-Console equivalent of one .env grant line: the signed-in
operator's recorded approval for one exact (portal, username, item, group,
operation) change. It authorizes the grant check only — never evidence,
ownership, or the per-item fence — and revoking it blocks further
previews/applies for that tuple without touching Portal sharing state.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator

from app.content.sharing_action_models import Identifier, SharingProjection
from app.content.sharing_evidence import selected_id, text
from app.core.config_models import SharingOperation
from app.directory.query import normalize_username

# One exact approval scope: (portal, username, item_id, group_id, operation).
# The portal comes from the signed-in actor, never from submitted input.
ApprovalKey = tuple[str, str, str, str, SharingOperation]


@dataclass(frozen=True, repr=False)
class SharingApprovalRecord:
    id: str
    portal: str
    actor: str
    item_id: str
    group_id: str
    operation: SharingOperation
    item_title: str | None
    group_title: str | None
    preview_id: str | None
    request_id: str | None
    created_at: datetime
    revoked_at: datetime | None = None

    @property
    def revoked(self) -> bool:
        return self.revoked_at is not None

    @property
    def key(self) -> ApprovalKey:
        return (self.portal, self.actor, self.item_id, self.group_id, self.operation)


class SharingApprovalRequest(SharingProjection):
    """One exact approval: the operator, item, group, and operation it covers.

    The username must be the signed-in actor (case-insensitive); the portal is
    the actor's Portal, never a submitted value. Titles are display-only, taken
    from the picker the operator used, and are never used as identity.
    """

    item_id: Identifier
    group_id: Identifier
    username: Annotated[str, Field(min_length=1, max_length=128)]
    operation: Literal["share", "unshare"]
    item_title: Annotated[str, Field(min_length=1, max_length=256)] | None = None
    group_title: Annotated[str, Field(min_length=1, max_length=256)] | None = None

    @field_validator("item_id", "group_id")
    @classmethod
    def exact_id(cls, value: str) -> str:
        return selected_id(value)

    @field_validator("username")
    @classmethod
    def subject(cls, value: str) -> str:
        return normalize_username(value)

    @field_validator("item_title", "group_title")
    @classmethod
    def plain_title(cls, value: str | None) -> str | None:
        return text(value, 256) if value is not None else None


class SharingApprovalView(SharingProjection):
    id: Identifier
    item_id: Identifier
    group_id: Identifier
    operation: Literal["share", "unshare"]
    username: str
    item_title: str | None
    group_title: str | None
    preview_id: Identifier | None
    request_id: Identifier | None
    created_at: datetime
    revoked_at: datetime | None
    revoked: bool


class SharingApprovalsPage(SharingProjection):
    approvals: tuple[SharingApprovalView, ...] = Field(max_length=100)
    limited: bool


def approval_view(record: SharingApprovalRecord) -> SharingApprovalView:
    return SharingApprovalView(
        id=record.id,
        item_id=record.item_id,
        group_id=record.group_id,
        operation=record.operation,
        username=record.actor,
        item_title=record.item_title,
        group_title=record.group_title,
        preview_id=record.preview_id,
        request_id=record.request_id,
        created_at=record.created_at,
        revoked_at=record.revoked_at,
        revoked=record.revoked,
    )
