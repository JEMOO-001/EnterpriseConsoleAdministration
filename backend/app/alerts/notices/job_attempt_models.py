"""Durable request evidence; Unknown never means a failed or absent commit."""

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, RecordId
from app.alerts.notices.job_notice_models import JobNoticePreview

ATTEMPT_OWNER_LIMIT = 1250
ATTEMPT_GLOBAL_LIMIT = 12_500
ATTEMPT_LAST_START = (ATTEMPT_OWNER_LIMIT - 1) // 20 * 20


class JobNoticeAttempt(ClosedModel):
    id: RecordId
    requested_at: AwareDatetime
    proposal: JobNoticePreview
    outcome: JobNoticePreview | None
    limited: bool = False

    @model_validator(mode="after")
    def coherent(self):
        original = self.proposal
        if (
            self.id != original.id
            or original.state != "preview"
            or original.result is not None
            or not original.created_at <= self.requested_at < original.expires_at
        ):
            raise ValueError("The original request cannot be verified.")
        if self.outcome is not None:
            if (
                self.limited
                or self.outcome.state != "applied"
                or self.outcome.model_copy(update={"state": "preview", "result": None}) != original
                or self.outcome.result.evaluated_at < self.requested_at
            ):
                raise ValueError("The outcome is not bound to its original request.")
        return self


class JobAttemptHistory(ClosedModel):
    records: list[JobNoticeAttempt] = Field(max_length=20)
    start: int = Field(ge=0, le=ATTEMPT_LAST_START)
    next_start: int
    limited: bool
    checked_at: AwareDatetime
