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


class ItemDetail(BaseModel):
    item: PortalItem
    references: list[Reference]
    data_status: Literal["parsed", "not_applicable", "unsupported", "unavailable"]
    notes: list[str]
    checked_at: datetime
    scope: str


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


class AccessGroup(BaseModel):
    """A group in both the item's visible sharing and the subject's reported memberships."""

    id: GroupId
    title: Annotated[str, StringConstraints(min_length=1, max_length=1024)]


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
