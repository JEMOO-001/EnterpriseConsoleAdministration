"""Closed public preview/record projections; backend witnesses never leave storage."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import Field, field_validator, model_validator

from app.content.sharing_action_models import (
    GovernedSharingItemType,
    Identifier,
    SharingActionOriginal,
    SharingDependencyOriginal,
    SharingProjection,
    SharingStoredRecord,
)
from app.content.sharing_evidence import selected_id
from app.directory.query import normalize_username
from app.operations.policy import OperationsError


def require_subject_is_actor(actor_username: str, username: str) -> None:
    """A sharing preview, impact report or recovery names the operator who acted.

    Acting "for" another user would need its own grant dimension; until one exists
    the subject must be the signed-in actor (case-insensitive), so the durable
    record and the membership evidence can never name the wrong person.
    """
    if username.casefold() != actor_username.casefold():
        raise OperationsError(
            403,
            "GROUP_SHARING_SUBJECT_MISMATCH",
            "Group sharing records the signed-in operator only. Choose your own username.",
        )


class SharingApplyRequest(SharingProjection):
    """Literal once-only confirmation; no other field may select an operation, grant or target."""

    confirmed: Literal[True]


class SharingPreviewRequest(SharingProjection):
    item_id: Identifier
    group_id: Identifier
    username: Annotated[str, Field(min_length=1, max_length=128)]
    # Share previews adding the group to the item's observed groups, keeping
    # any groups already shared; unshare previews removing this group while
    # any other groups stay shared. Defaults to share so existing callers
    # keep their behaviour.
    operation: Literal["share", "unshare"] = "share"

    @field_validator("item_id", "group_id")
    @classmethod
    def exact_id(cls, value: str) -> str:
        return selected_id(value)

    @field_validator("username")
    @classmethod
    def subject(cls, value: str) -> str:
        return normalize_username(value)


class SharingRequestView(SharingProjection):
    id: Identifier
    preview_id: Identifier
    operation: Literal["share", "unshare"]
    state: Literal["preview", "unknown", "receipt_observed"]
    item_id: Identifier
    item_title: str
    item_type: GovernedSharingItemType
    group_id: Identifier
    group_title: str
    group_owner: str
    group_access: Literal["private", "org", "public"]
    username: str
    # Administrator context, stored with the original and reported here so
    # the frontend can show "Acting as Portal Administrator on behalf of
    # <owner>". True only when the preview was prepared under an
    # administrator override; admin_note names the item owner then, and is
    # null otherwise. Defaults cover records saved before the backend
    # reported it: not an administrator, no note. Never decided by the
    # frontend — the backend is the authority.
    is_admin: bool = False
    admin_note: str | None = None
    membership: Literal["reported_member", "not_reported", "unavailable"]
    memberships_truncated: bool
    before_groups: tuple[Identifier, ...]
    requested_groups: tuple[Identifier, ...]
    dependencies: tuple[SharingDependencyOriginal, ...] = Field(max_length=24)
    dependency_edges: int = Field(ge=0, le=80)
    dependencies_truncated: bool
    created_at: datetime
    expires_at: datetime
    claimed_at: datetime | None
    intent_at: datetime | None
    completed_at: datetime | None
    native_receipt: Literal["accepted", "refused", "unknown"] | None
    confirmation_consumed: bool
    # True only while the saved preview is still unconsumed: one literal confirmation
    # applies it once through POST /requests/{id}/apply. Claimed, completed and
    # unknown records cannot be applied again.
    apply_available: bool = False
    consent_restored: Literal[False] = False
    sharing_state_verified: Literal[False] = False
    effective_access_tested: Literal[False] = False
    limitations: tuple[str, ...] = (
        "This is the saved original preview or request, not a fresh sharing-state observation.",
        "The proposed change concerns only the selected root item; dependencies remain unchanged.",
        "Reported membership and bounded dependencies do not prove effective user or service access.",
        "A native receipt does not establish current sharing, health, or who caused an observed change.",
        "Reading a record restores no consent and sends no change; missing records do not prove noncommit.",
        "Apply a saved preview once through its confirmation endpoint; the Console never retries it.",
    )

    @model_validator(mode="after")
    def admin_context(self) -> "SharingRequestView":
        # A note names an administrator acting for another owner; without
        # the administrator flag it would misattribute the record.
        if not self.is_admin and self.admin_note is not None:
            raise ValueError("An administrator note requires an administrator preview.")
        return self


RecheckReason = Literal["read_failed", "groups_unavailable", "groups_truncated", "state_mismatch"]


class SharingApplyView(SharingProjection):
    """The single apply outcome: saved request, projected native receipt and live recheck.

    The recheck is a fresh observation made immediately after dispatch, never a
    stored verdict: a later read of the same request reports it as unknown again.
    """

    request: SharingRequestView
    native_receipt: Literal["accepted", "refused", "unknown"]
    recheck: Literal["verified", "unverified", "not_attempted"]
    recheck_checked_at: datetime | None
    recheck_reason: RecheckReason | None = None
    limitations: tuple[str, ...] = (
        "A native receipt is Portal's reply to one request, not current sharing or proof of who caused an observed change.",
        "A verified recheck only observed the expected group list at that moment; it does not test effective user or service access.",
        "An unverified or unknown outcome leaves the item fenced; do not repeat the apply. Inspect the saved request and use the supported recovery path.",
        "Recovery is a new explicit unshare, not guaranteed rollback after external edits.",
    )


class SharingRequestsPage(SharingProjection):
    records: tuple[SharingRequestView, ...] = Field(max_length=20)
    next_start: int | None
    limited: bool


def after_groups(original: SharingActionOriginal) -> tuple[Identifier, ...]:
    """The group list the change leaves behind.

    A share adds the target to the observed list, keeping every group the
    item already had; an unshare removes only the target. The preview's
    After line and sentence read this, never a single group, so a
    multi-group item shows the groups that stay shared. The same
    (before minus removes) plus adds shape is what a future final-set
    change — pick the groups the item should end up shared with — needs.
    """
    if original.operation == "share":
        return tuple(dict.fromkeys((*original.before_groups, original.group_id)))
    return tuple(group for group in original.before_groups if group != original.group_id)


def public_record(record: SharingStoredRecord) -> SharingRequestView:
    original = record.original
    state = "preview" if record.state == "preview" else "unknown"
    if record.state == "completed" and record.receipt in ("accepted", "refused"):
        state = "receipt_observed"
    return SharingRequestView(
        id=record.id,
        preview_id=record.preview_id,
        operation=original.operation,
        state=state,
        item_id=original.item_id,
        item_title=original.item_title,
        item_type=original.item_type,
        group_id=original.group_id,
        group_title=original.group_title,
        group_owner=original.group_owner,
        group_access=original.group_access,
        username=original.subject,
        is_admin=original.is_admin,
        admin_note=original.admin_note,
        membership=original.membership,
        memberships_truncated=original.memberships_truncated,
        before_groups=original.before_groups,
        requested_groups=after_groups(original),
        dependencies=original.dependencies,
        dependency_edges=original.dependency_edges,
        dependencies_truncated=original.dependencies_truncated,
        created_at=record.created_at,
        expires_at=record.expires_at,
        claimed_at=record.claimed_at,
        intent_at=record.intent_at,
        completed_at=record.completed_at,
        native_receipt=record.receipt,
        confirmation_consumed=record.state != "preview",
        apply_available=record.state == "preview",
    )
