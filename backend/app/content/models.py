from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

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
