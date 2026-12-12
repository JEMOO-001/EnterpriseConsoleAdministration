"""Private accepted evaluation requests, not assertions of commit or noncommit."""

from datetime import timedelta

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, Preview, RecordId

REQUEST_OWNER_LIMIT = 2500
REQUEST_GLOBAL_LIMIT = 125_000


class EvaluationRequest(ClosedModel):
    id: RecordId
    requested_at: AwareDatetime
    proposal: Preview
    outcome: Preview | None
    limited: bool = False

    @model_validator(mode="after")
    def coherent(self):
        original = self.proposal
        if (
            self.id != original.id
            or original.state != "preview"
            or original.result is not None
            or original.expires_at - original.created_at != timedelta(minutes=2)
            or not original.created_at <= self.requested_at < original.expires_at
        ):
            raise ValueError("The original evaluation request cannot be verified.")
        if self.outcome is not None and (
            self.limited
            or self.outcome.state != "applied"
            or self.outcome.result is None
            or self.outcome.model_copy(update={"state": "preview", "result": None}) != original
            or self.outcome.result.evaluated_at < self.requested_at
        ):
            raise ValueError("The saved outcome does not match its original request.")
        return self


class EvaluationRequestPage(ClosedModel):
    records: list[EvaluationRequest] = Field(max_length=20)
    start: int = Field(ge=0, le=REQUEST_OWNER_LIMIT)
    next_start: int
    limited: bool
    checked_at: AwareDatetime
