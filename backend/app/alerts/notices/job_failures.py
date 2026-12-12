"""Explicit private failure evidence reads; never evaluates health or sends a notice."""

import re
from collections.abc import Callable
from datetime import datetime

from pydantic import ValidationError
from sqlalchemy import Row

from app.alerts.notices.job_failure_models import FAILURE_PAGE, FAILURE_START_MAX, JobFailure, JobFailurePage
from app.alerts.notices.job_failure_store import JobFailureRepository
from app.core.clock import Clock
from app.operations.records import Actor
from app.storage.database import Database


def project(row: Row, checked_at: datetime) -> JobFailure:
    matched = (
        isinstance(row.matched_trace_id, str)
        and re.fullmatch(r"[0-9a-f]{32}", row.matched_trace_id) is not None
        and row.trace_operation == f"jobs.{row.kind}"
        and row.trace_status == "failed"
        and row.trace_job_id == row.id
        and row.trace_started_at == row.started_at
        and row.trace_finished_at == row.finished_at
    )
    evidence = "matched_failed" if matched else "missing" if row.matched_trace_id is None else "inconsistent"
    record = JobFailure(
        id=row.id,
        kind=row.kind,
        attempt=row.attempt,
        created_at=row.created_at,
        started_at=row.started_at,
        finished_at=row.finished_at,
        trace_evidence=evidence,
        trace_id=row.matched_trace_id if matched else None,
    )
    if record.finished_at > checked_at:
        raise ValueError("A future job outcome is not historical failure evidence.")
    return record


class JobFailureService:
    def __init__(self, database: Database, clock: Clock, repository: JobFailureRepository | None = None):
        self.database, self.clock = database, clock
        self.repository = repository or JobFailureRepository()

    async def page(self, actor: Actor, start: int, confirm: Callable[[], None]) -> JobFailurePage:
        checked_at = self.clock.now()
        async with self.database.transaction() as session:
            rows = await self.repository.page(session, actor, start)
            records = []
            for row in rows[:FAILURE_PAGE]:
                try:
                    records.append(project(row, checked_at))
                except (ValueError, TypeError, ValidationError):
                    # The position is consumed; omitted metadata never becomes a healthy/no-failure verdict.
                    continue
            confirm()
        confirm()
        at_limit = len(rows) > FAILURE_PAGE and start == FAILURE_START_MAX
        return JobFailurePage(
            records=records,
            start=start,
            next_start=start + FAILURE_PAGE if len(rows) > FAILURE_PAGE and not at_limit else -1,
            examined=min(len(rows), FAILURE_PAGE),
            limited=at_limit
            or len(records) < min(len(rows), FAILURE_PAGE)
            or any(row.trace_evidence != "matched_failed" for row in records),
            at_limit=at_limit,
            checked_at=checked_at,
        )
