"""Bounded original archive requests; absence never establishes noncommit."""

from typing import Annotated

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, RecordId
from app.alerts.rules.archive_binding import original_matches, result_matches
from app.alerts.rules.archive_models import ArchivePreview, ArchiveResult

REQUEST_OWNER_LIMIT = 2500
REQUEST_GLOBAL_LIMIT = 12_500


class ArchiveRequestRecord(ClosedModel):
    id: RecordId
    requested_at: AwareDatetime
    proposal: ArchivePreview
    outcome: ArchiveResult | None
    limited: bool = False

    @model_validator(mode="after")
    def coherent(self):
        if (
            self.id != self.proposal.id
            or not original_matches(self.proposal)
            or not self.proposal.created_at <= self.requested_at < self.proposal.expires_at
            or self.outcome is not None
            and (
                self.limited
                or not result_matches(self.proposal, self.outcome)
                or self.outcome.archived_at < self.requested_at
            )
        ):
            raise ValueError("The archive request and outcome cannot be correlated.")
        return self


class ArchiveRequestPage(ClosedModel):
    records: list[ArchiveRequestRecord] = Field(max_length=20)
    start: Annotated[int, Field(ge=0, le=REQUEST_OWNER_LIMIT)]
    next_start: int
    limited: bool
    checked_at: AwareDatetime
