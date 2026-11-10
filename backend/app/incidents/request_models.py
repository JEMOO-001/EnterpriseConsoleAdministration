"""Bounded original incident requests; recording limits never strand operator close."""

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, RecordId
from app.incidents.binding import original_valid, result_matches
from app.incidents.models import IncidentPreview, IncidentRecord

REQUEST_OWNER_LIMIT = 12_500
REQUEST_GLOBAL_LIMIT = 125_000


class IncidentRequestRecord(ClosedModel):
    id: RecordId
    requested_at: AwareDatetime
    proposal: IncidentPreview
    outcome: IncidentRecord | None
    limited: bool = False

    @model_validator(mode="after")
    def coherent(self):
        if (
            self.id != self.proposal.id
            or not original_valid(self.proposal)
            or not self.proposal.created_at <= self.requested_at < self.proposal.expires_at
            or self.outcome is not None
            and (
                self.limited
                or not result_matches(self.proposal, self.outcome)
                or self.outcome.changed_at < self.requested_at
            )
        ):
            raise ValueError("The operator request and saved outcome cannot be correlated.")
        return self


class IncidentRequestPage(ClosedModel):
    records: list[IncidentRequestRecord] = Field(max_length=20)
    start: int = Field(ge=0, le=REQUEST_OWNER_LIMIT)
    next_start: int
    limited: bool
    checked_at: AwareDatetime
