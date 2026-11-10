"""Public contracts of the private item-ID reverse-reference index and its lookup.

Index counts are this operator's historical index progress. They never describe current
visibility, the organization's whole content or an exact eligible/remaining/omitted total.
"""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from app.content.models import ItemId, PortalItem

RunId = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{32}$")]
RunStatus = Literal["walking", "walk_finished", "blocked"]
BlockedReason = Literal["tie_limit", "source_cap", "edge_cap"]
SourceState = Literal["parsed", "limited", "unsupported", "unreadable"]
BatchOutcome = Literal["advanced", "page_partial", "finished", "blocked"]
MatchState = Literal["confirmed_now", "not_observed_now", "unknown_now"]

MAX_INDEXES = 16
MAX_SOURCES = 20_000
MAX_EDGES = 100_000
MAX_EDGES_PER_SOURCE = 200
PAGE_SIZE = 50
LOOKUP_PAGE = 10
LOOKUP_START_MAX = MAX_SOURCES

INDEX_LIMITATIONS = (
    "Item-ID references in common app and map configuration only. Layers added by URL without an "
    "item ID, service/layer URL equivalence, relatedItems, resources and custom code are not assessed.",
    "The index follows Portal search results visible to you, ordered by creation time. Search is not an "
    "atomic snapshot: hidden, unindexed, late, migrated or edited items and equal-time ordering can be missed.",
    "Index entries are past observations. Each match is re-read now; no match, or a candidate not observed "
    "now, does not prove the item is unused or safe to delete.",
)


class ReverseSourceCounts(BaseModel):
    parsed: int = Field(ge=0)
    limited: int = Field(ge=0)
    unsupported: int = Field(ge=0)
    unreadable: int = Field(ge=0)


class ReverseIndexRun(BaseModel):
    """One operator's index run; historical progress only."""

    run_id: RunId
    revision: int = Field(ge=0)
    status: RunStatus
    blocked_reason: BlockedReason | None
    tie_uncertain: bool
    pages_completed: int = Field(ge=0)
    sources: ReverseSourceCounts
    edges: int = Field(ge=0, le=MAX_EDGES)
    started_at: datetime
    updated_at: datetime
    finished_at: datetime | None

    @model_validator(mode="after")
    def coherent(self) -> "ReverseIndexRun":
        counts = self.sources
        if counts.parsed + counts.limited + counts.unsupported + counts.unreadable > MAX_SOURCES:
            raise ValueError("Source counts exceed the index bound.")
        if (self.status == "blocked") != (self.blocked_reason is not None):
            raise ValueError("A blocked run needs exactly one reason.")
        if (self.status == "walk_finished") != (self.finished_at is not None):
            raise ValueError("Only a finished walk has a finish time.")
        if self.updated_at < self.started_at:
            raise ValueError("A run cannot be updated before it started.")
        return self


class ReverseIndexStatus(BaseModel):
    run: ReverseIndexRun | None
    page_size: int = PAGE_SIZE
    max_sources: int = MAX_SOURCES
    max_edges: int = MAX_EDGES
    limitations: tuple[str, ...] = INDEX_LIMITATIONS
    checked_at: datetime


class ReverseBatchResult(BaseModel):
    outcome: BatchOutcome
    run: ReverseIndexRun
    checked_at: datetime

    @model_validator(mode="after")
    def coherent(self) -> "ReverseBatchResult":
        if (self.outcome == "blocked") != (self.run.status == "blocked"):
            raise ValueError("A blocked outcome must leave the run blocked.")
        if self.outcome == "finished" and self.run.status != "walk_finished":
            raise ValueError("A finished outcome must leave the walk finished.")
        return self


class StartRequest(BaseModel):
    """Start takes no input: the backend generates the run and binds it to the verified operator."""

    model_config = ConfigDict(extra="forbid")


class BatchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    run_id: RunId
    revision: int = Field(ge=0)


class RefreshRequest(BatchRequest):
    source_id: ItemId


class ReverseRefreshResult(BaseModel):
    source_id: ItemId
    run: ReverseIndexRun
    checked_at: datetime


class DestructiveRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    run_id: RunId
    revision: int = Field(ge=0)
    confirm: Literal[True]


class ReverseMatch(BaseModel):
    source: PortalItem
    state: MatchState
    paths: list[Annotated[str, StringConstraints(max_length=4096)]] = Field(max_length=3)
    observed_at: datetime
    paths_truncated: bool = Field(default=False, strict=True)

    @model_validator(mode="after")
    def coherent(self) -> "ReverseMatch":
        if self.paths_truncated and (self.state != "confirmed_now" or len(self.paths) != 3):
            raise ValueError("Omitted observed paths require a full confirmed display sample.")
        if self.paths and self.state != "confirmed_now":
            raise ValueError("Only a currently confirmed reference has current paths.")
        if self.state == "confirmed_now" and not self.paths:
            raise ValueError("A confirmed reference names where it was observed.")
        return self


class ReverseReferenceReport(BaseModel):
    target: PortalItem
    run_id: RunId | None
    index: ReverseIndexRun | None
    matches: list[ReverseMatch] = Field(max_length=LOOKUP_PAGE)
    start: int = Field(ge=0, le=LOOKUP_START_MAX)
    next_start: int | None
    withheld: bool
    partial: bool
    limitations: tuple[str, ...] = INDEX_LIMITATIONS
    scope: str
    checked_at: datetime

    @model_validator(mode="after")
    def coherent(self) -> "ReverseReferenceReport":
        if (self.run_id is None) != (self.index is None) or (
            self.index is not None and self.index.run_id != self.run_id
        ):
            raise ValueError("The report must name the run it read.")
        if self.next_start is not None and self.next_start != self.start + LOOKUP_PAGE:
            raise ValueError("The next page must follow this page.")
        if self.index is None and (self.matches or self.next_start is not None or self.withheld):
            raise ValueError("Without an index there are no candidates.")
        ids = [match.source.id for match in self.matches]
        if len(set(ids)) != len(ids) or self.target.id in ids:
            raise ValueError("Matches must be distinct sources other than the target.")
        return self
