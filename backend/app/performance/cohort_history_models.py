"""Bounded private capture indexes; operation timestamps are not query measurements."""

from datetime import datetime, timedelta
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from app.operations.models import TraceStatus
from app.performance.cohort_models import (
    COHORT_VERSION,
    CohortAlias,
    CohortId,
    CohortModel,
    CohortTime,
    CohortVersion,
)

MAX_COHORT_HISTORY_ITEMS = 200
MAX_COHORT_HISTORY_DAYS = 30


class CohortHistoryRequest(CohortModel):
    hour_start: CohortTime

    @model_validator(mode="after")
    def aligned_hour(self) -> Self:
        if (self.hour_start.minute, self.hour_start.second, self.hour_start.microsecond) != (0, 0, 0):
            raise ValueError("Capture history requires an aligned UTC hour.")
        return self


class CohortHistoryItem(CohortModel):
    trace_id: CohortId
    probe: CohortAlias
    source: CohortAlias
    started_at: CohortTime
    finished_at: CohortTime | None
    status: TraceStatus

    @model_validator(mode="after")
    def coherent_operation_times(self) -> Self:
        if self.status == "running":
            if self.finished_at is not None:
                raise ValueError("A running capture operation cannot have a finish time.")
        elif self.finished_at is None or self.finished_at < self.started_at:
            raise ValueError("A terminal capture operation requires a coherent finish time.")
        return self


class CohortHistory(CohortModel):
    version: CohortVersion = COHORT_VERSION
    hour_start: CohortTime
    hour_end: CohortTime
    checked_at: CohortTime
    retention_days: Annotated[int, Field(strict=True, ge=1, le=MAX_COHORT_HISTORY_DAYS)]
    items: Annotated[list[CohortHistoryItem], Field(max_length=MAX_COHORT_HISTORY_ITEMS)]
    truncated: bool
    unverified_records: bool
    time_basis: Literal["console_capture_started_at"] = "console_capture_started_at"
    query_evidence: Literal["not_evaluated"] = "not_evaluated"
    target_association: Literal["not_established"] = "not_established"
    coverage: Literal["not_established"] = "not_established"

    @model_validator(mode="after")
    def coherent_window(self) -> Self:
        query = CohortHistoryRequest(hour_start=self.hour_start)
        completed_history_request(query, self.checked_at, self.retention_days)
        if self.hour_end != self.hour_start + timedelta(hours=1):
            raise ValueError("Capture history requires one completed UTC hour.")
        identities = [item.trace_id for item in self.items]
        if len(set(identities)) != len(identities):
            raise ValueError("A capture index cannot contain repeated operations.")
        if self.items != sorted(self.items, key=lambda item: (item.started_at, item.trace_id)):
            raise ValueError("Capture history must preserve reservation order.")
        for item in self.items:
            if not self.hour_start <= item.started_at < self.hour_end:
                raise ValueError("Capture reservations must belong to the selected UTC hour.")
            if item.finished_at is not None and item.finished_at > self.checked_at:
                raise ValueError("Capture finishes cannot follow the history read.")
        return self


def history_utc(value: object) -> datetime:
    if type(value) is not datetime or value.tzinfo is None or value.utcoffset() != timedelta(0):
        raise ValueError("Capture history requires an aware UTC recording clock.")
    return value


def completed_history_request(
    query: CohortHistoryRequest, now: datetime, retention_days: int
) -> CohortHistoryRequest:
    """Reopen typed values so copied/constructed models cannot bypass admission."""
    if not isinstance(query, CohortHistoryRequest):
        raise ValueError("A typed capture history selection is required.")
    query = CohortHistoryRequest.model_validate(query.model_dump(warnings=False), strict=True)
    now = history_utc(now)
    if type(retention_days) is not int or not 1 <= retention_days <= MAX_COHORT_HISTORY_DAYS:
        raise ValueError("Capture history requires bounded retention.")
    try:
        cutoff, end = now - timedelta(days=retention_days), query.hour_start + timedelta(hours=1)
    except OverflowError:
        raise ValueError("Capture history requires a bounded completed UTC hour.") from None
    if query.hour_start < cutoff:
        raise ValueError("The selected capture hour is outside retained history.")
    if end > now:
        raise ValueError("Capture history requires a completed UTC hour.")
    return query
