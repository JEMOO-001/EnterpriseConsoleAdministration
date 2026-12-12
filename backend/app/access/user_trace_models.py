"""Per-user sharing trace: one item and every dependency, in plain terms.

A trace answers "TestUser1 opens the app but cannot reach the data — where does
the flow cut?" It never claims effective access: a step with no observed sharing
route is reported as "none" (no route was observed), never as proof the user
cannot open the item — hidden shares, unreported memberships, and privileges
can still grant access.
"""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.content.models import AccessGroup, AccessSubject, ItemId, Sharing


class UserTraceStep(BaseModel):
    """One node on the path from the item through its dependencies."""

    node_key: str
    item_id: ItemId | None = None
    title: str
    depth: int = Field(ge=0)
    path: list[str] = Field(default_factory=list)
    kind: Literal["item", "url"]
    access: Literal["allows", "none", "unknown"]
    how: Literal["direct", "group", "org", "everyone", "none", "unknown"]
    how_detail: str
    sentence: str
    next_step: str
    matched_groups: list[AccessGroup] = Field(default_factory=list)
    observed_sharing: Sharing | None = None
    item_type: str | None = None
    is_cut: bool = False


class UserAccessTrace(BaseModel):
    """The whole trace for one named user and one item."""

    item_id: ItemId
    username: str
    verdict: Literal["can_reach", "blocked", "incomplete"]
    cut_node_key: str | None = None
    cut_title: str | None = None
    steps: list[UserTraceStep] = Field(min_length=1)
    subject: AccessSubject | None = None
    limitations: list[str] = Field(default_factory=list)
    effective_access_tested: Literal[False] = False
    checked_at: datetime
    scope: str
