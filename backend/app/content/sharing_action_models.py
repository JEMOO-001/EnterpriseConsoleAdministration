"""Allowlisted immutable originals for the unfinished governed sharing writer."""

import json
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.content.sharing_evidence import GOVERNED_SHARING_ITEM_TYPES, MAX_INTEGER, selected_id, text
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


class SharingActionOriginal(SharingProjection):
    operation: Literal["share", "unshare"]
    item_id: Identifier
    group_id: Identifier
    subject: Annotated[str, Field(min_length=1, max_length=128)]
    item_title: Annotated[str, Field(min_length=1, max_length=256)]
    item_type: GovernedSharingItemType
    item_modified_ms: int = Field(ge=0, le=MAX_INTEGER)
    group_modified_ms: int = Field(ge=0, le=MAX_INTEGER)
    group_title: Annotated[str, Field(min_length=1, max_length=256)]
    group_owner: Annotated[str, Field(min_length=1, max_length=128)]
    group_access: Literal["private", "org", "public"]
    caller_membership: Literal["owner", "admin", "member"]
    before_groups: tuple[Identifier, ...] = Field(max_length=1)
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

    @model_validator(mode="after")
    def selected_change(self):
        if self.operation == "share":
            if self.before_groups or self.recovery_of is not None:
                raise ValueError("Primary sharing requires an observed private item.")
        # An unshare always removes exactly the selected group. A recovery
        # unshare names its completed accepted share in recovery_of; a direct
        # unshare preview has no parent and claims the reserved recovery at
        # apply time instead (see GroupSharingActionStore.claim).
        elif self.before_groups != (self.group_id,):
            raise ValueError("Unshare requires the exact selected group before the change.")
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
