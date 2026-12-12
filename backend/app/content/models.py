from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints, model_validator

from app.directory.models import GroupId

ItemId = Annotated[str, StringConstraints(pattern=r"^[a-fA-F0-9]{32}$")]
Sharing = Literal["public", "org", "shared", "private", "unknown"]


class PortalItem(BaseModel):
    id: ItemId
    title: str
    item_type: str
    owner: str
    sharing: Sharing
    modified_ms: int | None = None
    created_ms: int | None = None
    # Folder title from the owner's folder list. "" means the item is in the
    # owner's root folder (no folder); None means the title could not be
    # established (folder list unreadable, id not found, malformed payload).
    # The two must stay distinct: a failed lookup is never shown as "no folder".
    folder: str | None = None
    tags: list[str] = Field(default_factory=list)
    url: str | None = None
    portal_item_url: str


class Reference(BaseModel):
    kind: Literal["item", "url"]
    target: str
    path: str


class ItemMetadataCheck(BaseModel):
    field: Literal["title", "tags", "summary", "description", "thumbnail", "credits", "terms"]
    state: Literal["provided", "missing", "unknown"]


class ItemDetail(BaseModel):
    item: PortalItem
    references: list[Reference]
    data_status: Literal["parsed", "not_applicable", "unsupported", "unavailable"]
    notes: list[str]
    checked_at: datetime
    scope: str
    metadata_checks: Annotated[tuple[ItemMetadataCheck, ...], Field(min_length=7, max_length=7)] | None = None


class ContentPage(BaseModel):
    items: list[PortalItem]
    total: int
    next_start: int
    start: int
    scope: str
    checked_at: datetime


class DependencyNode(BaseModel):
    key: str
    kind: Literal["item", "url"]
    target: str
    depth: int
    state: Literal["observed", "unavailable", "unverified"] = "unverified"
    item: PortalItem | None = None
    data_status: str = "not_inspected"
    message: str = "This reference has not been inspected."


class DependencyEdge(BaseModel):
    source: str
    target: str
    path: str


class DependencySharingCheck(BaseModel):
    source: str
    target: str
    state: Literal["compatible", "review", "unknown"]
    reason: Literal[
        "public_dependency",
        "organization_dependency",
        "public_audience_gap",
        "organization_audience_gap",
        "metadata_unavailable",
        "group_or_private_audience",
    ]


class ReferenceCoverage(BaseModel):
    """How much of one dependency inspection was actually resolved.

    `references` counts distinct non-root nodes. `inspected` counts observed
    item nodes and service addresses that answered the probe. URL nodes the
    probe could not check stay `unverified`. `complete` is true only when
    the inspection was not bounded and every reference was inspected.
    """

    references: int = Field(default=0, ge=0)
    inspected: int = Field(default=0, ge=0)
    unavailable: int = Field(default=0, ge=0)
    unverified: int = Field(default=0, ge=0)
    complete: bool = False


class DependencyReport(BaseModel):
    root_id: str
    nodes: list[DependencyNode]
    edges: list[DependencyEdge]
    truncated: bool
    warnings: list[str]
    scope: str
    checked_at: datetime
    max_depth: int
    max_nodes: int = 25
    sharing_checks: list[DependencySharingCheck] | None = None
    # Summary of which references were actually inspected; older constructions without it
    # still validate, and the per-node states remain the detailed evidence.
    coverage: ReferenceCoverage = Field(default_factory=ReferenceCoverage)


class ValidationCheck(BaseModel):
    """One fixed content-validation finding; `detail` is a fixed sentence, never raw Portal text."""

    subject: str
    state: Literal["ok", "attention", "unknown", "broken"]
    detail: str


class ContentValidationReport(BaseModel):
    """Read-only validation of one item's metadata and references.

    Verdict `ok` means every check passed. `needs_attention` means a reference is broken or
    metadata is missing. `incomplete` means something could not be determined (unknown
    metadata, an unreadable configuration, or an unverified/unresolved reference) and no
    check was worse. External URL references are never fetched, so they are always unverified.
    """

    item_id: ItemId
    item_title: str
    item_type: str
    sharing: Sharing
    verdict: Literal["ok", "needs_attention", "incomplete"]
    checks: list[ValidationCheck]
    references_total: int = Field(ge=0)
    references_resolved: int = Field(ge=0)
    references_broken: int = Field(ge=0)
    references_unverified: int = Field(ge=0)
    scope: str
    checked_at: datetime
    limitations: tuple[str, ...]


class SharingMatrixColumn(BaseModel):
    """One sharing-matrix audience: a broad level, or one group observed on any listed item."""

    key: str
    label: str
    kind: Literal["audience", "group"]
    group_id: GroupId | None = None


class SharingMatrixRow(BaseModel):
    """One item's observed sharing across every matrix column.

    A cell is `observed` when the item is shared with that audience or group, `not_observed`
    when the item's sharing is known and the audience or group is not among it, and
    `unavailable` when the evidence for that row or column could not be read.
    """

    item_id: ItemId
    title: str | None = None
    sharing: Sharing | None = None
    item_evidence: Literal["observed", "unavailable"]
    group_evidence: Literal["observed", "unavailable"]
    groups_truncated: bool = False
    cells: dict[str, Literal["observed", "not_observed", "unavailable"]]


class SharingMatrixReport(BaseModel):
    """Bounded, read-only items-by-audience sharing matrix from current visible evidence.

    Only groups visible to the signed-in operator appear as columns; absent groups may be
    hidden. This is not a complete sharing ACL and never tests effective access.
    """

    columns: list[SharingMatrixColumn]
    rows: list[SharingMatrixRow]
    items_requested: int = Field(ge=0)
    items_observed: int = Field(ge=0)
    items_unavailable: int = Field(ge=0)
    groups_truncated: bool = False
    scope: str
    checked_at: datetime
    limitations: tuple[str, ...]


class AccessGroup(BaseModel):
    """A group in both the item's visible sharing and the subject's reported memberships."""

    id: GroupId
    title: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class VisibleItemGroup(BaseModel):
    """One group Portal reports as sharing this item, visible to the operator."""

    id: GroupId
    title: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


class ItemSharingReport(BaseModel):
    item_id: ItemId
    # Title from the same item read that produced the sharing evidence; callers must not
    # re-fetch the item just for it (see SharingMatrixService).
    title: str | None = None
    sharing: Sharing
    groups: list[VisibleItemGroup] = Field(max_length=100)
    group_evidence: Literal["observed", "unavailable"]
    groups_truncated: bool
    sharing_complete: Literal[False] = False
    effective_access_tested: Literal[False] = False
    scope: str
    checked_at: datetime
    limitations: tuple[str, ...]


class AccessSubject(BaseModel):
    """Allowlisted facts about the investigated user; never a full profile or privilege list."""

    username: str
    status: Literal["observed", "unavailable", "not_checked"]
    disabled: bool | None = None
    org_id: str | None = None
    group_count: int | None = None
    groups_truncated: bool = False
    checked_at: datetime | None = None
    notes: list[str] = Field(default_factory=list)


class SelectedGroupMembership(BaseModel):
    """A positive reported membership fact, never an effective-access verdict."""

    username: str
    group_id: GroupId
    state: Literal["reported_member", "not_reported", "unavailable"]
    memberships_truncated: bool = False
    checked_at: datetime | None = None
    limitation: str = (
        "This is only the membership list Portal reported to the signed-in operator; "
        "an unreported group does not prove the user lacks access."
    )


class SharingImpactDependency(BaseModel):
    """Bounded, allowlisted dependency facts for a proposed root-item group share."""

    key: str
    kind: Literal["item", "url"]
    depth: int
    state: Literal["observed", "unavailable", "unverified"]
    title: str | None = None
    sharing: Sharing | None = None
    note: str


class GroupSharingImpactReport(BaseModel):
    """Read-only evidence; this report never authorizes or performs a sharing change."""

    item_id: ItemId
    item_title: str
    item_type: str
    observed_item_sharing: Literal["private", "shared"]
    group_id: GroupId
    group_title: str
    group_access: Literal["private", "org", "public"]
    subject: SelectedGroupMembership
    dependencies: list[SharingImpactDependency] = Field(max_length=24)
    dependency_edges: int = Field(ge=0, le=80)
    dependencies_truncated: bool
    checked_at: datetime
    scope: str
    sharing_applied: Literal[False] = False
    effective_access_tested: Literal[False] = False
    limitations: tuple[str, ...]


DependencyPlanReason = Literal[
    "already_shared",
    "broad_sharing",
    "not_owned",
    "unsupported_type",
    "shared_with_other_groups",
    "not_granted",
    "fenced",
    "evidence_unavailable",
    "external_reference",
]


class DependencySharingPlanRow(BaseModel):
    """One item in a share-with-dependencies plan: its sharing with the chosen group and what the batch would do.

    `plan` is advisory only: a row marked `share` still goes through its own saved
    preview, which re-verifies ownership, grants, fence and evidence before any
    Portal change. A row marked `blocked` is never previewed; the reason names why.
    """

    key: str
    item_id: ItemId | None = None
    title: str | None = None
    item_type: str | None = None
    kind: Literal["item", "url"]
    depth: int = Field(ge=0, le=3)
    group_sharing: Literal["shared", "not_shared", "unknown"]
    plan: Literal["share", "none", "blocked"]
    plan_reason: DependencyPlanReason | None = None
    note: str

    @model_validator(mode="after")
    def plan_reason_matches_plan(self) -> "DependencySharingPlanRow":
        if self.plan == "share" and self.plan_reason is not None:
            raise ValueError("A row to share carries no blocking reason.")
        if self.plan == "blocked" and self.plan_reason is None:
            raise ValueError("A blocked row must name its reason.")
        if self.plan == "none" and self.plan_reason not in ("already_shared", "broad_sharing"):
            raise ValueError("A row needing no change names why it already works.")
        if self.kind == "url" and self.item_id is not None:
            raise ValueError("An external reference is not a Portal item.")
        if self.kind == "item" and self.item_id is None:
            raise ValueError("An item row names its Portal item.")
        return self


class DependencySharingPlan(BaseModel):
    """Read-only plan for sharing one item together with its dependencies.

    This plan never authorizes or performs a sharing change. Sharing happens only
    through the existing per-item preview, confirm, apply and recheck path, one
    item at a time, with a per-item result.
    """

    item_id: ItemId
    group_id: GroupId
    username: str
    root: DependencySharingPlanRow
    dependencies: list[DependencySharingPlanRow] = Field(max_length=24)
    dependencies_truncated: bool
    checked_at: datetime
    scope: str
    sharing_applied: Literal[False] = False
    effective_access_tested: Literal[False] = False
    limitations: tuple[str, ...]


class AccessStep(BaseModel):
    node_key: str
    title: str
    path: list[str]
    finding: Literal["sharing_allows", "sharing_blocks", "unknown"]
    evidence: str
    next_step: str
    observed_sharing: Sharing | None = None
    item_type: str | None = None
    matched_groups: list[AccessGroup] = Field(default_factory=list)
    group_evidence: Literal["not_checked", "observed", "unavailable"] = "not_checked"
    groups_truncated: bool = False
    # Outcome of the credential-free service probe, for URL nodes only:
    # "responding" means the address answered when checked, "blocked"
    # means it was contacted and did not give a usable answer, and
    # "not_checked" means the probe could not run for it. None means the
    # node was not a probed address (an item, or no probe was wired in).
    service_probe: Literal["responding", "blocked", "not_checked"] | None = None


class AccessReport(BaseModel):
    item_id: str
    audience: Literal["public", "named_user"]
    username: str | None
    verdict: Literal["blocked_by_sharing", "incomplete", "sharing_consistent"]
    steps: list[AccessStep]
    limitations: list[str]
    effective_access_tested: bool = False
    checked_at: datetime
    scope: str
    subject: AccessSubject | None = None
