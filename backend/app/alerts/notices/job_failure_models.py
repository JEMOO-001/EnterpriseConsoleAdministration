"""Read-only historical failed-job evidence, separate from health and notice state."""

from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, RecordId
from app.operations.policy import MAX_ATTEMPTS

FAILURE_PAGE = 20
FAILURE_START_MAX = 10_000
JobKind = Literal["portal_health", "enterprise_inventory", "monitoring_collection", "metric_collection"]


class JobFailure(ClosedModel):
    id: RecordId
    kind: JobKind
    attempt: int = Field(ge=1, le=MAX_ATTEMPTS, strict=True)
    created_at: AwareDatetime
    started_at: AwareDatetime
    finished_at: AwareDatetime
    trace_evidence: Literal["matched_failed", "missing", "inconsistent"]
    trace_id: RecordId | None

    @model_validator(mode="after")
    def coherent(self):
        if not self.created_at <= self.started_at <= self.finished_at:
            raise ValueError("The historical job timeline could not be verified.")
        if (self.trace_evidence == "matched_failed") != (self.trace_id is not None):
            raise ValueError("Only a matched owned failed trace may be linked.")
        return self


class JobFailurePage(ClosedModel):
    records: list[JobFailure] = Field(max_length=FAILURE_PAGE)
    start: int = Field(ge=0, le=FAILURE_START_MAX, strict=True)
    next_start: int
    examined: int = Field(ge=0, le=FAILURE_PAGE, strict=True)
    limited: bool
    at_limit: bool
    checked_at: AwareDatetime

    @model_validator(mode="after")
    def coherent(self):
        if self.start % FAILURE_PAGE or self.next_start not in (-1, self.start + FAILURE_PAGE):
            raise ValueError("Use an aligned bounded failure-evidence page.")
        if (self.next_start != -1 or self.at_limit) and self.examined != FAILURE_PAGE:
            raise ValueError("A continuation requires a full examined page.")
        if self.next_start > FAILURE_START_MAX or len(self.records) > self.examined:
            raise ValueError("The failure-evidence page exceeds its bounds.")
        if self.at_limit and (self.start != FAILURE_START_MAX or self.next_start != -1):
            raise ValueError("Only the final bounded page may reach the inspection limit.")
        expected_limited = (
            self.at_limit
            or len(self.records) < self.examined
            or any(row.trace_evidence != "matched_failed" for row in self.records)
        )
        keys = [(row.finished_at, row.id) for row in self.records]
        if (
            self.limited != expected_limited
            or len({row.id for row in self.records}) != len(self.records)
            or keys != sorted(keys, reverse=True)
            or any(row.finished_at > self.checked_at for row in self.records)
        ):
            raise ValueError("The failure-evidence page could not be verified.")
        return self
