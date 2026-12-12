"""Bounded Console diagnostics from this exact operator's durable operation history."""

import re
from collections.abc import Callable
from datetime import UTC, timedelta

from app.core.clock import Clock
from app.inventory.models import Observation
from app.monitoring.logs.log_models import DiagnosticLog, LogSourceResult
from app.monitoring.logs.log_projection import LEVELS, group_logs
from app.monitoring.models import LogInspection, LogRequest
from app.operations.catalog import GUIDANCE, OPERATION_TITLES, ErrorClass, Operation
from app.operations.records import Actor
from app.operations.trace_store import TraceLogRecord, TraceRepository
from app.storage.database import Database

SOURCE = "console/trace-history"
TRACE_ID = re.compile(r"[a-fA-F0-9]{32}")
STATUS = {
    "succeeded": ("INFO", "console_succeeded", "Console operation completed."),
    "running": ("INFO", "console_running", "Console operation is running; no completed outcome is recorded."),
    "cancelled": ("WARNING", "console_cancelled", GUIDANCE[ErrorClass.CANCELLED][0]),
    "interrupted": ("WARNING", "console_interrupted", GUIDANCE[ErrorClass.INTERRUPTED][0]),
    "failed": (
        "SEVERE",
        "console_failed_unknown",
        "Console operation failed; a classified cause is unavailable.",
    ),
}


def _project(record: TraceLogRecord) -> DiagnosticLog | None:
    if not TRACE_ID.fullmatch(record.id) or record.status not in STATUS:
        return None
    level, pattern, sentence = STATUS[record.status]
    if record.status == "failed":
        try:
            error_class = ErrorClass(record.error_class)
        except (ValueError, TypeError):
            pass
        else:
            pattern = f"console_failed_{error_class.value.lower()}"
            sentence = GUIDANCE[error_class][0]
    try:
        operation = Operation(record.operation)
    except (ValueError, TypeError):
        title, operation_pattern = "Console operation", "unknown_operation"
    else:
        title, operation_pattern = OPERATION_TITLES[operation], operation.value
    duration = record.duration_ms
    if type(duration) is not int or not 0 <= duration <= 9_223_372_036_854_775_807:
        duration = None
    return DiagnosticLog(
        key=f"Console:{record.id}",
        target="Console",
        time=record.observed_at,
        level=level,
        code=None,
        source=SOURCE,
        machine_ref=None,
        request_ref=f"trace-{record.id}",
        # Groups must not attribute several operation types to the first one's label.
        pattern=f"{pattern}:{operation_pattern}",
        message=f"{title}: {sentence}",
        pattern_inferred=False,
        elapsed_value=duration,
        elapsed_unit="ms",
    )


class ConsoleLogReader:
    MAX_RECORDS = 200

    def __init__(
        self,
        database: Database,
        traces: TraceRepository,
        actor: Actor,
        confirm: Callable[[], None],
        *,
        clock: Clock | None = None,
        retention_days: int = 30,
        traces_per_actor: int = 5000,
        exclude_trace_id: str | None = None,
    ):
        self._database, self._traces = database, traces
        self._actor, self._confirm = actor, confirm
        self._clock = clock or Clock()
        self._retention_days, self._traces_per_actor = retention_days, traces_per_actor
        if exclude_trace_id is not None and (
            not isinstance(exclude_trace_id, str) or TRACE_ID.fullmatch(exclude_trace_id) is None
        ):
            raise ValueError("An internal Console collection exclusion requires an exact trace ID.")
        self._exclude_trace_id = exclude_trace_id

    def _query(self, query: LogRequest) -> LogRequest:
        # Revalidate even an internal model_construct/model_copy before touching storage.
        query = LogRequest.model_validate(query.model_dump())
        query = query.model_copy(
            update={"from_time": query.from_time.astimezone(UTC), "to_time": query.to_time.astimezone(UTC)}
        )
        if not timedelta(0) < query.to_time - query.from_time <= timedelta(hours=24):
            raise ValueError("Console log queries require an increasing UTC window of at most 24 hours.")
        if query.source != "Console":
            raise ValueError("Console diagnostics require the Console log source.")
        if query.codes or query.machine or query.service or query.user or query.component:
            raise ValueError(
                "Console diagnostics do not support native codes, machine, service, user or component filters."
            )
        if query.request_id and not TRACE_ID.fullmatch(query.request_id):
            raise ValueError("Console diagnostics require an exact 32-hex operation trace ID.")
        now = self._clock.now()
        if query.to_time > now or query.from_time < now - timedelta(days=90):
            raise ValueError(
                "Console log queries must fall within the last 90 days and cannot be in the future."
            )
        return query

    async def read(self, query: LogRequest) -> LogInspection:
        query = self._query(query)
        self._confirm()
        checked_at = self._clock.now()
        cutoff = checked_at - timedelta(days=self._retention_days)
        async with self._database.transaction() as session:
            self._confirm()
            records = await self._traces.window(
                session,
                self._actor,
                query.from_time,
                query.to_time,
                self.MAX_RECORDS + 1,
                trace_id=query.request_id or None,
                finished_cutoff=cutoff,
                **(
                    {"exclude_trace_id": self._exclude_trace_id} if self._exclude_trace_id is not None else {}
                ),
            )
            self._confirm()
        self._confirm()
        result = LogSourceResult(target="Console", complete=True, scanned=min(len(records), self.MAX_RECORDS))
        result.limitations.append(
            f"Finished Console operation history is retained for {self._retention_days} days and capped at "
            f"{self._traces_per_actor} finished traces per exact Portal account; expired or capped records are unavailable."
        )
        if query.from_time < cutoff:
            result.complete = False
            result.limitations.append("The requested window extends beyond finished Console trace retention.")
        if len(records) > self.MAX_RECORDS:
            result.complete = False
            result.limitations.append(
                "Only the newest 200 Console operation records in the window were scanned; additional records were omitted."
            )
        for record in records[: self.MAX_RECORDS]:
            projected = _project(record)
            if projected is None:
                result.complete = False
                note = "Malformed Console operation records were omitted; coverage is incomplete."
                if note not in result.limitations:
                    result.limitations.append(note)
                continue
            if record.omitted_steps:
                result.complete = False
                note = "Some recorded operations omitted request steps; their total durations remain operation spans."
                if note not in result.limitations:
                    result.limitations.append(note)
            if LEVELS.index(projected.level) > LEVELS.index(query.level):
                continue
            if query.text and query.text.casefold() not in projected.message.casefold():
                continue
            result.logs.append(projected)
        result.observations.append(
            Observation(
                source=SOURCE,
                checked_at=checked_at,
                availability="observed" if result.complete else "limited",
                message="Private Console operation history was read; original stored messages and subjects are withheld.",
            )
        )
        inspection = LogInspection(
            checked_at=checked_at,
            from_time=query.from_time,
            to_time=query.to_time,
            scope="Private Console operation history for this exact signed-in Portal account.",
            result=result,
            patterns=group_logs(result.logs),
            interpretation=[
                "Console diagnostics are fixed operation status and failure classifications, not runtime log text.",
                "Times are recorded completion times, or start times while running; durations are native total Console operation spans in milliseconds.",
                "Opaque trace references link only to this account's operation record; they are not individual HTTP exchanges or end-to-end network traces.",
                "Level and text filters apply only to the newest 200 scanned records; text searches safe diagnostic wording only.",
                "A complete result covers available bounded history and does not establish system health or recover expired or capped records.",
            ],
        )
        self._confirm()
        return inspection
