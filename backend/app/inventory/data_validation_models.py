"""Operator-declared Data Store validation configuration, private records and browser contracts.

A configured machine selector names a fixed native path on one configured Server. Its kind is
declared by the backend operator; nothing here is discovered topology. Browser contracts carry
aliases, closed vocabularies and Console timestamps only: never native paths, machine names,
addresses, connection strings or messages.
"""

import re
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, field_validator, model_validator

from app.inventory.targets import TrustedTarget

ValidationOperation = Literal["validate_all", "machine"]
DeclaredKind = Literal["relational", "tile_cache", "spatiotemporal", "graph", "object"]
Alias = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
HexId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
Digest = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]

# The documented Windows 11.4 roots. The configured kind selects one; configuration never
# supplies the root text itself.
ROOTS: dict[str, str] = {
    "relational": "enterpriseDatabases",
    "tile_cache": "nosqlDatabases",
    "spatiotemporal": "nosqlDatabases",
    "graph": "nosqlDatabases",
    "object": "cloudStores",
}
KIND_LABELS: dict[str, str] = {
    "relational": "Relational (declared)",
    "tile_cache": "Tile cache (declared)",
    "spatiotemporal": "Spatiotemporal (declared)",
    "graph": "Graph (declared)",
    "object": "Object (declared)",
}
# Path selectors, not destinations: ASCII letters, digits, underscore, dot and hyphen, including
# legitimate Windows underscore host names. Full-match only; traversal is refused separately.
_ITEM = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
_MACHINE = re.compile(r"[A-Za-z0-9_](?:[A-Za-z0-9_.-]{0,251}[A-Za-z0-9_])?")
_ALIAS = re.compile(r"[a-z][a-z0-9_-]{0,47}")


def selector_segment(value: object, pattern: re.Pattern[str]) -> str:
    if type(value) is not str or pattern.fullmatch(value) is None or ".." in value:
        raise ValueError("A configured Data Store selector segment is invalid.")
    return value


def item_segment(value: object) -> str:
    return selector_segment(value, _ITEM)


def machine_segment(value: object) -> str:
    return selector_segment(value, _MACHINE)


def alias(value: object) -> str:
    if type(value) is not str or _ALIAS.fullmatch(value) is None:
        raise ValueError("A configured alias is invalid.")
    return value


class ConfiguredDataValidationGrant(BaseModel):
    """A Console permission for one operation on one configured Server; no native authority."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: Alias
    operation: ValidationOperation
    portal_url: str = Field(min_length=1, max_length=2048, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)

    @field_validator("portal_url")
    @classmethod
    def canonical_portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def exact_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("An exact printable Data Store validation operator account is required.")
        return value


class ConfiguredDataStoreMachine(BaseModel):
    """One backend-configured machine selector. Item and machine names stay backend-only."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    key: str
    label: str = Field(min_length=1, max_length=80)
    source: Alias
    kind: DeclaredKind
    item_name: str = Field(repr=False, exclude=True)
    machine: str = Field(repr=False, exclude=True)

    @field_validator("key")
    @classmethod
    def valid_key(cls, value: object) -> str:
        return alias(value)

    @field_validator("label")
    @classmethod
    def printable_label(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("A printable selector label is required.")
        return value

    @field_validator("item_name")
    @classmethod
    def valid_item(cls, value: object) -> str:
        return item_segment(value)

    @field_validator("machine")
    @classmethod
    def valid_machine(cls, value: object) -> str:
        return machine_segment(value)

    @property
    def root(self) -> str:
        return ROOTS[self.kind]

    @property
    def path(self) -> str:
        return f"/{self.root}/{self.item_name}"


# ---- Private durable record and receipts; never API responses or browser input. ----

ActionState = Literal["preview", "claimed", "abandoned", "intent_recorded", "settled"]
AbandonReason = Literal[
    "admission_refused",
    "configuration_changed",
    "session_ended",
    "cancelled",
    "timeout",
    "storage",
    "console_failure",
    "stale_claim",
]
Outcome = Literal["response_admitted", "native_error", "refused", "fence_refused", "unknown"]
UnknownReason = Literal[
    "timeout",
    "connection",
    "http_response",
    "invalid_response",
    "response_limit",
    "cancelled",
    "response_withheld",
    "console_failure",
    # The Console clock moved backwards around the response; no observation time is claimed.
    "clock_changed",
]
SendFence = Literal["passed", "not_passed"]
# A bounded configured display label captured at preview; never a native name.
Label = Annotated[str, Field(min_length=1, max_length=80)]

Acknowledgement = Literal["acknowledged", "not_reported", "unrecognized"]
Association = Literal[
    "not_applicable", "machine_listed", "node_listed", "reported_unavailable", "not_listed", "withheld"
]
Role = Literal["PRIMARY", "STANDBY", "CLUSTER_MEMBER", "not_reported", "unrecognized"]
MachineStatus = Literal["Started", "Stopped", "not_reported", "unrecognized"]
Health = Literal["Healthy", "HealthyWithWarning", "Unhealthy", "not_reported", "unrecognized"]
ClusterStatus = Literal["GREEN", "YELLOW", "RED", "not_reported", "unrecognized"]


class ValidationFacts(BaseModel):
    """Closed-vocabulary source facts; None means not admitted for this association."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)
    acknowledgement: Acknowledgement
    association: Association
    role: Role | None = None
    machine_status: MachineStatus | None = None
    machine_health: Health | None = None
    store_health: Health | None = None
    cluster_status: ClusterStatus | None = None

    @model_validator(mode="after")
    def associated_only(self) -> "ValidationFacts":
        machine = (self.role, self.machine_status, self.machine_health)
        if self.association != "machine_listed" and any(value is not None for value in machine):
            raise ValueError("Machine facts require a listed selected machine.")
        if self.association not in ("machine_listed", "node_listed", "reported_unavailable") and (
            self.store_health is not None or self.cluster_status is not None
        ):
            raise ValueError("Store facts require an established selected association.")
        return self


# Associations each declared kind's documented carriers can establish. Spatiotemporal reports
# node names only (no per-node role/status/health); only tile cache documents an unavailable list;
# only spatiotemporal reports a cluster colour.
_ASSOCIATIONS = {
    "relational": ("machine_listed", "not_listed", "withheld"),
    "tile_cache": ("machine_listed", "reported_unavailable", "not_listed", "withheld"),
    "spatiotemporal": ("node_listed", "not_listed", "withheld"),
    "graph": ("machine_listed", "not_listed", "withheld"),
    "object": ("machine_listed", "not_listed", "withheld"),
}


def facts_consistent(operation: str, kind: str | None, facts: ValidationFacts) -> bool:
    """Operation and declared-kind invariants for retained facts."""
    if operation == "validate_all":
        return kind is None and facts == ValidationFacts(
            acknowledgement=facts.acknowledgement, association="not_applicable"
        )
    if kind not in _ASSOCIATIONS or facts.association not in _ASSOCIATIONS[kind]:
        return False
    return kind == "spatiotemporal" or facts.cluster_status is None


class DataValidationRecord(BaseModel):
    """One stored action; validated on every read."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    id: HexId
    portal: str = Field(min_length=1, max_length=512, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)
    session_ref: Digest = Field(repr=False, exclude=True)
    operation: ValidationOperation
    source: Alias
    selector: Alias | None
    kind: DeclaredKind | None
    # Display labels captured at preview. None only for actions saved before labels existed.
    source_label: Label | None
    selector_label: Label | None
    physical_ref: Digest = Field(repr=False)
    admission_ref: Digest = Field(repr=False)
    preview_trace: HexId | None
    apply_trace: HexId | None
    captured_at: AwareDatetime
    created_at: AwareDatetime
    expires_at: AwareDatetime
    updated_at: AwareDatetime
    claimed_at: AwareDatetime | None
    claim_until: AwareDatetime | None
    intent_at: AwareDatetime | None
    settled_at: AwareDatetime | None
    observed_at: AwareDatetime | None
    state: ActionState
    version: int = Field(ge=0, le=3, strict=True)
    abandon_reason: AbandonReason | None
    send_fence: SendFence | None
    outcome: Outcome | None
    unknown_reason: UnknownReason | None
    native_code: int | None = Field(ge=0, le=99_999, strict=True)
    http_status: int | None = Field(ge=100, le=599, strict=True)
    duration_ms: int | None = Field(ge=0, le=600_000, strict=True)
    facts: ValidationFacts | None


class ClaimReceipt(BaseModel):
    """Private capability for the claimant to abandon or record intent; never browser input."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    action_id: HexId
    portal: str = Field(min_length=1, max_length=512, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)
    session_ref: Digest = Field(repr=False, exclude=True)
    physical_ref: Digest = Field(repr=False)
    admission_ref: Digest = Field(repr=False)
    claimed_at: AwareDatetime
    claim_mono: float = Field(repr=False)


class IntentReceipt(BaseModel):
    """Private capability to settle one recorded intent, even after the browser session ends."""

    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    action_id: HexId
    portal: str = Field(min_length=1, max_length=512, repr=False, exclude=True)
    username: str = Field(min_length=1, max_length=128, repr=False, exclude=True)
    session_ref: Digest = Field(repr=False, exclude=True)
    physical_ref: Digest = Field(repr=False)
    admission_ref: Digest = Field(repr=False)
    intent_at: AwareDatetime


class Settlement(BaseModel):
    """One fixed outcome for an intent receipt."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)
    outcome: Outcome
    send_fence: SendFence
    unknown_reason: UnknownReason | None = None
    native_code: int | None = Field(default=None, ge=0, le=99_999)
    http_status: int | None = Field(default=None, ge=100, le=599)
    duration_ms: int | None = Field(default=None, ge=0, le=600_000)
    facts: ValidationFacts | None = None
    # When the Console admitted the response, captured as the client returned; never the
    # later storage time. The native sample time is not reported.
    observed_at: AwareDatetime | None = None

    @model_validator(mode="after")
    def consistent(self) -> "Settlement":
        admitted = self.outcome == "response_admitted"
        if admitted != (self.facts is not None) or (admitted and self.http_status != 200):
            raise ValueError("Only an admitted HTTP 200 response carries facts.")
        if admitted != (self.observed_at is not None):
            raise ValueError("Only an admitted response carries its Console observation time.")
        if (self.outcome == "unknown") != (self.unknown_reason is not None):
            raise ValueError("Unknown outcomes require one fixed reason.")
        if (self.outcome == "fence_refused") != (self.send_fence == "not_passed"):
            raise ValueError("Only a refused final fence records a not-passed send fence.")
        if self.outcome == "native_error" and self.native_code is None:
            raise ValueError("A native error records its integer code.")
        if self.outcome == "fence_refused" and (self.http_status is not None or self.native_code is not None):
            raise ValueError("No response exists when the final fence refused.")
        return self


# ---- Browser contracts. ----

Progress = Literal[
    "awaiting_apply",
    "preview_expired",
    "claim_pending",
    "claim_unresolved",
    "no_intent_recorded",
    "observing",
    "outcome_not_established",
    "settled",
]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True, hide_input_in_errors=True)


class DataValidationPreviewRequest(_Strict):
    operation: ValidationOperation
    source: Alias
    selector: Alias | None = None

    @model_validator(mode="after")
    def selector_for_machine(self) -> "DataValidationPreviewRequest":
        if (self.operation == "machine") != (self.selector is not None):
            raise ValueError("Machine validation requires exactly one configured selector.")
        return self


class DataValidationEmptyRequest(_Strict):
    pass


class DataValidationServerOption(_Strict):
    key: Alias
    label: Label
    operations: list[ValidationOperation]


class DataValidationMachineOption(_Strict):
    key: Alias
    label: Label
    source: Alias
    source_label: Label
    kind: DeclaredKind
    kind_label: Label


class DataValidationOptions(_Strict):
    enabled: bool
    servers: list[DataValidationServerOption]
    machines: list[DataValidationMachineOption]


class DataValidationPreview(_Strict):
    id: HexId
    operation: ValidationOperation
    source: Alias
    selector: Alias | None
    kind: DeclaredKind | None
    source_label: Label
    selector_label: Label | None
    native_request: str
    scope: str
    single_attempt: Literal[True] = True
    automatic_retry: Literal[False] = False
    request_timeout_seconds: Literal[60] = 60
    wait_limit_seconds: Literal[150] = 150
    captured_at: AwareDatetime
    created_at: AwareDatetime
    expires_at: AwareDatetime


class DataValidationStatus(_Strict):
    id: HexId
    operation: ValidationOperation
    source: Alias
    selector: Alias | None
    kind: DeclaredKind | None
    # Labels recorded with the action; None means it predates recorded labels.
    source_label: Label | None
    selector_label: Label | None
    state: ActionState
    progress: Progress
    created_at: AwareDatetime
    expires_at: AwareDatetime
    claimed_at: AwareDatetime | None
    intent_at: AwareDatetime | None
    settled_at: AwareDatetime | None
    observed_at: AwareDatetime | None
    abandon_reason: AbandonReason | None
    send_fence: SendFence | None
    outcome: Outcome | None
    unknown_reason: UnknownReason | None
    native_code: int | None
    http_status: int | None
    duration_ms: int | None
    facts: ValidationFacts | None
    preview_trace: HexId | None
    apply_trace: HexId | None


class DataValidationHistory(_Strict):
    actions: list[DataValidationStatus]
