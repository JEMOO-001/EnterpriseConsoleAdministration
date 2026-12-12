"""Allowlisted immutable originals for the unfinished governed sharing writer."""

import json
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.content.sharing_evidence import (
    GOVERNED_SHARING_ITEM_TYPES,
    MAX_INTEGER,
    MAX_ITEM_GROUPS,
    selected_id,
    text,
)
from app.operations.records import Actor

Identifier = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
MAX_ORIGINAL_BYTES = 64 * 1024
# The governed-sharing item type, derived from the single allowlist in
# sharing_evidence.py — never a second hardcoded copy of the type list.
GovernedSharingItemType = Literal[*GOVERNED_SHARING_ITEM_TYPES]


class SharingProjection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, hide_input_in_errors=True)


class SharingDependencyOriginal(SharingProjection):
    # URL references retain only an opaque digest, never their address.
    key: Annotated[str, Field(pattern=r"^(?:[0-9a-f]{32}|[0-9a-f]{64})$")]
    kind: Literal["item", "url"]
    state: Literal["observed", "unavailable", "unverified"]
    depth: int = Field(ge=1, le=3)
    sharing: Literal["private", "org", "public", "shared", "unknown"] | None

    @model_validator(mode="after")
    def key_kind(self):
        if len(self.key) != (32 if self.kind == "item" else 64):
            raise ValueError("Dependency identity does not match its kind.")
        if self.kind == "url" and self.sharing is not None:
            raise ValueError("An address has no observed item sharing.")
        return self


ADMIN_NOTE_PREFIX = "Acting as Portal Administrator on behalf of "


def admin_note_for(is_admin: bool, owner: str, subject: str) -> str | None:
    """The administrator note for a preview, or None.

    Only a Portal Administrator (``org_admin`` only, established from
    Portal) acting on behalf of another owner is named: the note names
    the item owner, so the frontend can show who the administrator acted
    for. An administrator sharing their own item, a non-administrator,
    or an unestablishable administrator (never admin, fail closed) gets
    no note. The note carries only the owner's username — no credentials,
    tokens, request bodies, or upstream errors.
    """
    if not is_admin or owner.casefold() == subject.casefold():
        return None
    return f"{ADMIN_NOTE_PREFIX}{owner}."


class SharingActionOriginal(SharingProjection):
    operation: Literal["share", "unshare"]
    item_id: Identifier
    group_id: Identifier
    subject: Annotated[str, Field(min_length=1, max_length=128)]
    # Administrator context, established from Portal's own role for the
    # signed-in user (SharingPrincipal.is_admin, org_admin only) at
    # preview time and stored with the original, so every later read of
    # the record — status, history, apply, recovery — reports the same
    # context. The frontend never decides this; it only displays it.
    # is_admin is True when the preview was prepared under an
    # administrator override; admin_note names the item owner when the
    # administrator acted on their behalf, and is null otherwise.
    # Records saved before this field existed decode with the defaults
    # below: not an administrator, no note.
    is_admin: bool = False
    admin_note: Annotated[str, Field(min_length=1, max_length=1024)] | None = None
    item_title: Annotated[str, Field(min_length=1, max_length=256)]
    item_type: GovernedSharingItemType
    item_modified_ms: int = Field(ge=0, le=MAX_INTEGER)
    group_modified_ms: int = Field(ge=0, le=MAX_INTEGER)
    group_title: Annotated[str, Field(min_length=1, max_length=256)]
    group_owner: Annotated[str, Field(min_length=1, max_length=128)]
    group_access: Literal["private", "org", "public"]
    # The signed-in user's membership in the target group as the group read
    # reported it; "none" when an administrator acting for the item owner
    # is not a member of the group at all.
    caller_membership: Literal["owner", "admin", "member", "none"]
    # The item's observed group list before the change: empty for a private
    # item, the full list otherwise (at most MAX_ITEM_GROUPS). A share adds
    # the target to this list; an unshare removes it.
    before_groups: tuple[Identifier, ...] = Field(max_length=MAX_ITEM_GROUPS)
    membership: Literal["reported_member", "not_reported", "unavailable"]
    memberships_truncated: bool
    dependencies: tuple[SharingDependencyOriginal, ...] = Field(max_length=24)
    dependency_edges: int = Field(ge=0, le=80)
    dependencies_truncated: bool
    policy_ref: Digest
    evidence_ref: Digest
    recovery_of: Identifier | None = None

    @field_validator("item_id", "group_id", "recovery_of")
    @classmethod
    def exact_id(cls, value: str | None) -> str | None:
        return selected_id(value) if value is not None else None

    @field_validator("subject", "item_title", "group_title", "group_owner")
    @classmethod
    def plain_text(cls, value: str) -> str:
        return text(value, 256)

    @field_validator("admin_note")
    @classmethod
    def admin_note_text(cls, value: str | None) -> str | None:
        return None if value is None else text(value, 1024)

    @model_validator(mode="after")
    def admin_context(self) -> "SharingActionOriginal":
        # A note names an administrator acting for another owner; without
        # the administrator flag it would misattribute the record.
        if not self.is_admin and self.admin_note is not None:
            raise ValueError("An administrator note requires an administrator preview.")
        return self

    @model_validator(mode="after")
    def selected_change(self):
        # A share adds the selected group to the observed list, so any
        # before_groups is allowed as long as the target is not already in
        # it; a recovery share is never built (recovery is unshare-only).
        if self.operation == "share":
            if self.group_id in self.before_groups or self.recovery_of is not None:
                raise ValueError("Primary sharing requires the selected group not shared yet.")
        # An unshare removes exactly the selected group; any other groups
        # in before_groups stay shared. A recovery unshare names its
        # completed accepted share in recovery_of; a direct unshare preview
        # has no parent and claims the reserved recovery at apply time when
        # one exists, or creates the action directly when the share came
        # from Portal (see GroupSharingActionStore.claim).
        elif self.group_id not in self.before_groups:
            raise ValueError("Unshare requires the selected group before the change.")
        if len({row.key for row in self.dependencies}) != len(self.dependencies):
            raise ValueError("Dependency originals must be distinct.")
        return self

    def encoded(self) -> str:
        payload = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        if len(payload.encode("utf-8")) > MAX_ORIGINAL_BYTES:
            raise ValueError("The sharing original exceeds its storage bound.")
        return payload

    @property
    def fingerprint(self) -> str:
        return sha256(self.encoded().encode("utf-8")).hexdigest()

    @classmethod
    def decode(cls, payload: str) -> "SharingActionOriginal":
        if type(payload) is not str or len(payload.encode("utf-8")) > MAX_ORIGINAL_BYTES:
            raise ValueError("Invalid saved original.")
        # Re-encode a strictly decoded object so Pydantic's JSON tuple handling remains available.
        body = json.loads(payload, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
        return cls.model_validate_json(json.dumps(body))


def _unique_object(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate saved field.")
        result[key] = value
    return result


def _invalid_constant(value: str):
    raise ValueError("Non-JSON saved value.")


@dataclass(frozen=True, repr=False)
class SharingClaim:
    id: str
    preview_id: str
    actor: Actor
    session_ref: str
    original_ref: str
    claimed_at: datetime
    claim_mono: float


@dataclass(frozen=True, repr=False)
class SharingIntent:
    claim: SharingClaim
    intent_at: datetime


@dataclass(frozen=True, repr=False)
class SharingStoredRecord:
    id: str
    preview_id: str
    original: SharingActionOriginal
    created_at: datetime
    expires_at: datetime
    state: Literal["preview", "claimed", "intent", "completed"]
    claimed_at: datetime | None = None
    intent_at: datetime | None = None
    completed_at: datetime | None = None
    receipt: Literal["accepted", "refused", "unknown"] | None = None


@dataclass(frozen=True)
class SharingStoredHistory:
    records: tuple[SharingStoredRecord, ...]
    next_start: int | None
    limited: bool
