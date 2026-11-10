"""Forward, owned query attempts sealed atomically with their actual trace outcome."""

import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import get_args

from pydantic import ValidationError
from sqlalchemy import LargeBinary, and_, case, cast, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.operations.job_store import lock_admission
from app.operations.policy import OperationsError, not_found
from app.operations.records import Actor, new_id
from app.performance.cohort_domain import build_cohort_baseline, capture_reason
from app.performance.cohort_history_models import CohortHistory, CohortHistoryRequest
from app.performance.cohort_history_storage import CohortHistoryStorage
from app.performance.cohort_models import (
    COHORT_VERSION,
    MAX_QUERY_DURATION_MS,
    CohortBaseline,
    CohortCapture,
    CohortReason,
    CohortReport,
    CohortSample,
)
from app.storage.database import Database, shielded
from app.storage.schema import service_query_cohort_attempts as attempts
from app.storage.schema import service_query_cohort_heads as heads
from app.storage.schema import trace_steps, traces

COHORT_OPERATION = "performance.observed_service_query"
MAX_CAPTURE_BYTES = 32_768
MAX_UNRESOLVED = 200
MAX_CHAIN = 200
_ID = re.compile(r"[a-f0-9]{32}")
_DIGEST = re.compile(r"[a-f0-9]{64}")
_ALIAS = re.compile(r"[a-z][a-z0-9_-]{0,47}")
_REASONS = frozenset(get_args(CohortReason))
_SCALARS = tuple(column for column in attempts.c if column.name != "payload")


def _conflict() -> OperationsError:
    return OperationsError(409, "COHORT_RECORD_CHANGED", "The private query attempt could not be confirmed.")


def _utc(value: object) -> bool:
    return type(value) is datetime and value.tzinfo is not None and value.utcoffset() == timedelta(0)


def _owner(table, actor: Actor):
    return and_(table.c.portal == actor.portal, table.c.actor_key == actor.key)


def _scope(table, actor: Actor, probe: str):
    return and_(_owner(table, actor), table.c.probe == probe, table.c.version == COHORT_VERSION)


def _no_duplicates(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate private capture fields are unavailable.")
        result[key] = value
    return result


def _nonfinite(value: str) -> None:
    raise ValueError("Nonfinite private capture fields are unavailable.")


@dataclass(frozen=True, repr=False)
class CohortReceipt:
    attempt_id: str
    trace_id: str
    probe: str
    source: str
    version: str
    started_at: datetime
    head_revision: int
    portal: str
    actor_key: str


class BoundCohortWriter:
    def __init__(self, store: "CohortStore", actor: Actor, trace_id: str, confirm: Callable[[], None]):
        self._store, self._actor, self._trace_id, self._confirm = store, actor, trace_id, confirm

    async def begin(self, probe: str, source: str) -> CohortReceipt:
        return await self._store.begin(self._actor, self._trace_id, probe, source, confirm=self._confirm)

    async def stage(self, receipt: CohortReceipt, capture: CohortCapture) -> None:
        if not isinstance(receipt, CohortReceipt) or (
            receipt.trace_id,
            receipt.portal,
            receipt.actor_key,
        ) != (self._trace_id, self._actor.portal, self._actor.key):
            raise not_found()
        await self._store.stage(receipt, capture, confirm=self._confirm)


class CohortStore:
    def __init__(
        self,
        database: Database,
        clock: Clock,
        retention_days: int = 30,
        *,
        max_attempts_per_actor: int = 1000,
    ):
        if type(retention_days) is not int or not 1 <= retention_days <= 365:
            raise ValueError("Cohort history requires bounded retention.")
        if type(max_attempts_per_actor) is not int or not 1 <= max_attempts_per_actor <= 10_000:
            raise ValueError("Cohort history requires a bounded owner row cap.")
        self._database, self._clock = database, clock
        self._retention_days, self._max_attempts = retention_days, max_attempts_per_actor

    def writer(self, actor: Actor, trace_id: str, confirm: Callable[[], None]) -> BoundCohortWriter:
        return BoundCohortWriter(self, actor, trace_id, confirm)

    async def history(
        self, actor: Actor, query: CohortHistoryRequest, *, confirm: Callable[[], None]
    ) -> CohortHistory:
        return await CohortHistoryStorage(self._database, self._clock, self._retention_days).read(
            actor, query, confirm=confirm
        )

    @staticmethod
    def applies(operation: str | None) -> bool:
        return operation == COHORT_OPERATION

    @asynccontextmanager
    async def _transaction(self) -> AsyncIterator[AsyncSession]:
        transaction = self._database.transaction()
        session = await transaction.__aenter__()
        error: BaseException | None = None
        try:
            yield session
        except BaseException as caught:
            error = caught
            raise
        finally:
            await shielded(
                transaction.__aexit__(
                    None if error is None else type(error),
                    error,
                    None if error is None else error.__traceback__,
                )
            )

    def _now(self) -> datetime:
        now = self._clock.now()
        if not _utc(now):
            raise OperationsError(
                409, "COHORT_CLOCK_CHANGED", "The UTC recording clock could not be confirmed."
            )
        return now

    @staticmethod
    async def _trace(session: AsyncSession, actor: Actor, trace_id: str):
        if type(trace_id) is not str or _ID.fullmatch(trace_id) is None:
            raise not_found()
        row = (
            (
                await session.execute(
                    select(traces).where(traces.c.id == trace_id, _owner(traces, actor)).with_for_update()
                )
            )
            .mappings()
            .first()
        )
        if row is None or row.operation != COHORT_OPERATION:
            raise not_found()
        return row

    @staticmethod
    async def _head(session: AsyncSession, actor: Actor, probe: str):
        row = (
            (await session.execute(select(heads).where(_scope(heads, actor, probe)).with_for_update()))
            .mappings()
            .first()
        )
        if row is not None and (
            type(row.revision) is not int
            or not 1 <= row.revision < 2**31 - 1
            or not _utc(row.highwater)
            or type(row.latest_attempt) is not str
            or _ID.fullmatch(row.latest_attempt) is None
        ):
            raise _conflict()
        return row

    @staticmethod
    def _receipt_matches(receipt: CohortReceipt, row) -> bool:
        return isinstance(receipt, CohortReceipt) and (
            receipt.attempt_id == receipt.trace_id == row.trace_id
            and receipt.portal == row.portal
            and receipt.actor_key == row.actor_key
            and receipt.probe == row.probe
            and receipt.source == row.source
            and receipt.version == row.version == COHORT_VERSION
            and type(receipt.head_revision) is int
            and type(row.revision) is int
            and receipt.head_revision == row.revision
            and _utc(receipt.started_at)
            and receipt.started_at == row.started_at
        )

    async def begin(
        self,
        actor: Actor,
        trace_id: str,
        probe: str,
        source: str,
        *,
        confirm: Callable[[], None] = lambda: None,
    ) -> CohortReceipt:
        confirm()
        if any(type(value) is not str or _ALIAS.fullmatch(value) is None for value in (probe, source)):
            raise ValueError("A bounded configured probe and source are required.")
        async with self._transaction() as session:
            await lock_admission(session)
            confirm()
            trace = await self._trace(session, actor, trace_id)
            confirm()
            if trace.status != "running":
                raise not_found()
            if (
                await session.execute(select(attempts.c.trace_id).where(attempts.c.trace_id == trace_id))
            ).first():
                raise _conflict()
            count = (
                await session.execute(
                    select(func.count()).select_from(attempts).where(_owner(attempts, actor))
                )
            ).scalar_one()
            if count >= self._max_attempts:
                raise OperationsError(
                    429, "COHORT_OWNER_LIMIT", "Private query history reached its recording limit."
                )
            unresolved = (
                (
                    await session.execute(
                        select(attempts.c.trace_id, traces.c.status, traces.c.finished_at)
                        .join(traces, traces.c.id == attempts.c.trace_id)
                        .where(
                            _scope(attempts, actor, probe),
                            _owner(traces, actor),
                            attempts.c.sealed.is_(False),
                        )
                        .limit(MAX_UNRESOLVED + 1)
                    )
                )
                .mappings()
                .all()
            )
            if len(unresolved) > MAX_UNRESOLVED:
                raise OperationsError(
                    429, "COHORT_UNRESOLVED_LIMIT", "Too many private query attempts remain unresolved."
                )
            active = []
            for old in unresolved:
                if old.status == "running":
                    active.append(old.trace_id)
                else:
                    await session.execute(
                        update(attempts)
                        .where(attempts.c.trace_id == old.trace_id)
                        .values(
                            sealed=True,
                            state="ineligible",
                            reason="trace_not_successful",
                            finished_at=old.finished_at,
                            segment=None,
                        )
                    )
            head = await self._head(session, actor, probe)
            confirm()
            now = self._now()
            if not _utc(trace.started_at):
                raise _conflict()
            if head is not None and (
                type(head.revision) is not int
                or not 1 <= head.revision < 2**31 - 1
                or not _utc(head.highwater)
            ):
                raise _conflict()
            revision = 1 if head is None else head.revision + 1
            clock_changed = now < trace.started_at or head is not None and now < head.highwater
            if active:
                await session.execute(
                    update(attempts).where(attempts.c.trace_id.in_(active)).values(overlap=True)
                )
            await session.execute(
                insert(attempts).values(
                    trace_id=trace_id,
                    portal=actor.portal,
                    actor_key=actor.key,
                    actor=actor.username,
                    probe=probe,
                    source=source,
                    version=COHORT_VERSION,
                    predecessor_ref=None if head is None else head.latest_attempt,
                    revision=revision,
                    started_at=now,
                    sealed=False,
                    overlap=bool(active),
                    state="reserved",
                    reason="clock_changed" if clock_changed else "pending",
                )
            )
            values = dict(
                revision=revision,
                latest_attempt=trace_id,
                segment=None,
                highwater=max(now, head.highwater) if head is not None else now,
            )
            if head is None:
                await session.execute(
                    insert(heads).values(
                        portal=actor.portal,
                        actor_key=actor.key,
                        probe=probe,
                        version=COHORT_VERSION,
                        **values,
                    )
                )
            else:
                changed = await session.execute(
                    update(heads)
                    .where(_scope(heads, actor, probe), heads.c.revision == head.revision)
                    .values(**values)
                )
                if changed.rowcount != 1:
                    raise _conflict()
            confirm()
            receipt = CohortReceipt(
                trace_id, trace_id, probe, source, COHORT_VERSION, now, revision, actor.portal, actor.key
            )
        confirm()
        return receipt

    async def stage(
        self, receipt: CohortReceipt, capture: CohortCapture, *, confirm: Callable[[], None] = lambda: None
    ) -> None:
        confirm()
        if not isinstance(receipt, CohortReceipt):
            raise not_found()
        try:
            if not isinstance(capture, CohortCapture):
                raise ValueError("A typed private capture is required.")
            capture = CohortCapture.model_validate(capture.model_dump(warnings=False), strict=True)
            payload = capture.model_dump_json()
            if len(payload.encode("utf-8")) > MAX_CAPTURE_BYTES:
                raise ValueError("The private capture exceeds its size bound.")
        except (ValidationError, ValueError, TypeError, UnicodeError):
            raise ValueError("A bounded validated private capture is required.") from None
        actor = Actor(receipt.portal, receipt.actor_key)
        async with self._transaction() as session:
            await lock_admission(session)
            confirm()
            trace = await self._trace(session, actor, receipt.trace_id)
            confirm()
            row = (
                (await session.execute(select(*_SCALARS).where(attempts.c.trace_id == receipt.trace_id)))
                .mappings()
                .first()
            )
            if trace.status != "running" or row is None or not self._receipt_matches(receipt, row):
                raise not_found()
            if row.sealed or row.state != "reserved":
                raise _conflict()
            if capture.query is not None and (
                capture.query.probe,
                capture.query.source,
                capture.query.version,
            ) != (row.probe, row.source, row.version):
                raise ValueError("The capture must match its private reservation.")
            now = self._now()
            reason = capture_reason(capture)
            if (
                row.reason == "clock_changed"
                or capture.started_at < row.started_at
                or capture.completed_at > now
            ):
                reason = "clock_changed"
            await session.execute(
                update(attempts)
                .where(
                    attempts.c.trace_id == row.trace_id,
                    attempts.c.state == "reserved",
                    attempts.c.sealed.is_(False),
                )
                .values(
                    state="staged",
                    reason=reason,
                    completed_at=capture.completed_at,
                    before_digest=capture.before_digest,
                    after_digest=capture.after_digest,
                    query_duration_ms=None
                    if capture.query is None or capture.query.duration_ms is None
                    else int(capture.query.duration_ms),
                    payload=payload,
                )
            )
            head = await self._head(session, actor, row.probe)
            if head is not None:
                await session.execute(
                    update(heads)
                    .where(_scope(heads, actor, row.probe))
                    .values(highwater=max(now, head.highwater))
                )
            confirm()
        confirm()

    @staticmethod
    def _payload_column(session: AsyncSession):
        size = (
            func.octet_length(attempts.c.payload)
            if session.get_bind().dialect.name == "postgresql"
            else func.length(cast(attempts.c.payload, LargeBinary))
        )
        return case((size <= MAX_CAPTURE_BYTES, attempts.c.payload), else_=None).label("payload")

    async def _captures(self, session: AsyncSession, ids: list[str]) -> dict[str, CohortCapture]:
        if not ids:
            return {}
        rows = (
            await session.execute(
                select(attempts.c.trace_id, self._payload_column(session)).where(attempts.c.trace_id.in_(ids))
            )
        ).all()
        result = {}
        for row in rows:
            payload = row.payload
            try:
                if (
                    type(payload) is not str
                    or len(payload) > MAX_CAPTURE_BYTES
                    or len(payload.encode("utf-8")) > MAX_CAPTURE_BYTES
                ):
                    continue
                json.loads(payload, object_pairs_hook=_no_duplicates, parse_constant=_nonfinite)
                result[row.trace_id] = CohortCapture.model_validate_json(payload, strict=True)
            except (ValidationError, ValueError, TypeError, UnicodeError, RecursionError):
                continue
        return result

    @staticmethod
    def _capture_matches(row, capture: CohortCapture | None) -> bool:
        if capture is None or capture.query is None:
            return False
        query = capture.query
        duration = None if query.duration_ms is None else int(query.duration_ms)
        return (
            (query.probe, query.source, query.version) == (row.probe, row.source, row.version)
            and capture.before_digest == row.before_digest
            and capture.after_digest == row.after_digest
            and capture.completed_at == row.completed_at
            and (
                duration is None
                and row.query_duration_ms is None
                or type(row.query_duration_ms) is int
                and duration == row.query_duration_ms
            )
        )

    @staticmethod
    def _consistent(row, capture: CohortCapture | None) -> bool:
        if not CohortStore._capture_matches(row, capture) or capture_reason(capture) != "admitted":
            return False
        query = capture.query
        return (
            query.duration_ms is not None
            and row.started_at <= capture.started_at <= query.checked_at <= capture.completed_at
        )

    @staticmethod
    def _eligible(row) -> bool:
        return (
            row.sealed is True
            and row.state == "eligible"
            and row.reason == "admitted"
            and not row.overlap
            and row.version == COHORT_VERSION
            and type(row.segment) is str
            and _ID.fullmatch(row.segment) is not None
            and type(row.before_digest) is str
            and _DIGEST.fullmatch(row.before_digest) is not None
            and row.before_digest == row.after_digest
            and type(row.query_duration_ms) is int
            and 0 <= row.query_duration_ms <= MAX_QUERY_DURATION_MS
            and _utc(row.started_at)
            and _utc(row.completed_at)
            and _utc(row.finished_at)
            and row.started_at <= row.completed_at <= row.finished_at
        )

    @staticmethod
    async def before_close(session: AsyncSession) -> None:
        await lock_admission(session)

    async def after_close(
        self, session: AsyncSession, trace_id: str, closed: bool, finished_at: datetime
    ) -> None:
        row = (
            (await session.execute(select(*_SCALARS).where(attempts.c.trace_id == trace_id)))
            .mappings()
            .first()
        )
        if row is None or row.sealed:
            return
        actor = Actor(row.portal, row.actor_key)
        trace = await self._trace(session, actor, trace_id)
        head = await self._head(session, actor, row.probe)
        current = head is not None and head.latest_attempt == trace_id and head.revision == row.revision
        captures = await self._captures(session, [trace_id])
        capture = captures.get(trace_id)
        reason: CohortReason = "admitted"
        if (
            not closed
            or trace.status != "succeeded"
            or trace.finished_at != finished_at
            or trace.failed_steps
            or trace.omitted_steps
        ):
            reason = "trace_not_successful"
        elif (
            await session.execute(
                select(func.count())
                .select_from(trace_steps)
                .where(trace_steps.c.trace_id == trace_id, trace_steps.c.status != "ok")
            )
        ).scalar_one():
            reason = "trace_not_successful"
        elif not current:
            reason = "superseded"
        elif row.overlap:
            reason = "overlap"
        elif (
            row.reason == "clock_changed"
            or not _utc(finished_at)
            or finished_at < row.started_at
            or finished_at < head.highwater
        ):
            reason = "clock_changed"
        elif row.state != "staged" or capture is None:
            reason = "capture_missing"
        elif capture_reason(capture) != "admitted":
            reason = capture_reason(capture)
        elif not self._consistent(row, capture) or capture.completed_at > finished_at:
            reason = "clock_changed"
        segment = None
        if reason == "admitted":
            segment = new_id()
            if row.predecessor_ref is not None:
                parent = (
                    (
                        await session.execute(
                            select(*_SCALARS).where(
                                attempts.c.trace_id == row.predecessor_ref,
                                _scope(attempts, actor, row.probe),
                                attempts.c.source == row.source,
                            )
                        )
                    )
                    .mappings()
                    .first()
                )
                if (
                    parent is not None
                    and self._eligible(parent)
                    and parent.before_digest == row.before_digest
                    and parent.finished_at < row.started_at
                ):
                    parent_trace = await self._trace(session, actor, parent.trace_id)
                    parent_capture = (await self._captures(session, [parent.trace_id])).get(parent.trace_id)
                    if (
                        self._consistent(parent, parent_capture)
                        and parent_trace.status == "succeeded"
                        and parent_trace.finished_at == parent.finished_at
                        and not parent_trace.failed_steps
                        and not parent_trace.omitted_steps
                    ):
                        segment = parent.segment
        await session.execute(
            update(attempts)
            .where(attempts.c.trace_id == trace_id, attempts.c.sealed.is_(False))
            .values(
                sealed=True,
                state="eligible" if reason == "admitted" else "ineligible",
                reason=reason,
                segment=segment,
                finished_at=trace.finished_at if _utc(trace.finished_at) else finished_at,
            )
        )
        if current:
            await session.execute(
                update(heads)
                .where(_scope(heads, actor, row.probe), heads.c.revision == row.revision)
                .values(
                    segment=segment,
                    highwater=max(head.highwater, finished_at),
                )
            )

    async def read(
        self, actor: Actor, trace_id: str, *, confirm: Callable[[], None] = lambda: None
    ) -> CohortReport:
        confirm()
        async with self._transaction() as session:
            await lock_admission(session)
            confirm()
            trace = await self._trace(session, actor, trace_id)
            confirm()
            now = self._now()
            cutoff = now - timedelta(days=self._retention_days)
            if trace.status != "running" and (not _utc(trace.finished_at) or trace.finished_at < cutoff):
                raise not_found()
            row = (
                (
                    await session.execute(
                        select(*_SCALARS).where(attempts.c.trace_id == trace_id, _owner(attempts, actor))
                    )
                )
                .mappings()
                .first()
            )
            if row is None:
                raise not_found()
            capture = (await self._captures(session, [trace_id])).get(trace_id)
            confirm()
            query = capture.query if self._capture_matches(row, capture) else None
            pending = not row.sealed and trace.status == "running"
            eligible = (
                self._eligible(row)
                and self._consistent(row, capture)
                and trace.status == "succeeded"
                and trace.finished_at == row.finished_at
                and not trace.omitted_steps
                and not trace.failed_steps
            )
            reason = (
                "pending"
                if pending
                else "admitted"
                if eligible
                else row.reason
                if row.reason in _REASONS and row.reason not in ("admitted", "pending")
                else "capture_missing"
                if row.state == "reserved"
                else "observation_unavailable"
                if capture is None
                else "trace_not_successful"
            )
            baseline = CohortBaseline(
                status="unavailable",
                reason="pending"
                if pending
                else "capture_missing"
                if reason == "capture_missing"
                else "selected_ineligible",
            )
            if eligible:
                baseline_cutoff = max(cutoff, row.started_at - timedelta(days=30))
                candidates = (
                    (
                        await session.execute(
                            select(
                                *_SCALARS,
                                traces.c.status.label("trace_status"),
                                traces.c.finished_at.label("trace_finished_at"),
                                traces.c.failed_steps,
                                traces.c.omitted_steps,
                            )
                            .join(traces, traces.c.id == attempts.c.trace_id)
                            .where(
                                _scope(attempts, actor, row.probe),
                                _owner(traces, actor),
                                attempts.c.source == row.source,
                                attempts.c.trace_id != trace_id,
                                attempts.c.started_at <= row.started_at,
                                traces.c.finished_at >= baseline_cutoff,
                                traces.c.finished_at < row.started_at,
                            )
                            .order_by(attempts.c.started_at.desc(), attempts.c.trace_id.desc())
                            .limit(MAX_CHAIN)
                        )
                    )
                    .mappings()
                    .all()
                )
                confirm()
                by_id = {item.trace_id: item for item in candidates}
                chain, cursor, seen = [], row.predecessor_ref, {trace_id}
                for _ in range(MAX_CHAIN):
                    parent = by_id.get(cursor)
                    if (
                        parent is None
                        or cursor in seen
                        or not self._eligible(parent)
                        or parent.segment != row.segment
                        or parent.before_digest != row.before_digest
                        or parent.trace_status != "succeeded"
                        or parent.trace_finished_at != parent.finished_at
                        or parent.failed_steps
                        or parent.omitted_steps
                        or not baseline_cutoff <= parent.finished_at < row.started_at
                    ):
                        break
                    chain.append(parent)
                    seen.add(cursor)
                    cursor = parent.predecessor_ref
                    if len(chain) == 50:
                        break
                prior_captures = await self._captures(session, [item.trace_id for item in chain])
                confirm()
                samples = []
                for parent in chain:
                    if not self._consistent(parent, prior_captures.get(parent.trace_id)):
                        break
                    samples.append(
                        CohortSample(
                            trace_id=parent.trace_id,
                            completed_at=parent.finished_at,
                            duration_ms=parent.query_duration_ms,
                        )
                    )
                baseline = build_cohort_baseline(
                    row.query_duration_ms, samples, selected_started_at=row.started_at
                )
            finished_at = None if pending else row.finished_at if _utc(row.finished_at) else trace.finished_at
            if not pending and not _utc(finished_at):
                raise not_found()
            report = CohortReport(
                trace_id=trace_id,
                probe=row.probe,
                source=row.source,
                query=query,
                started_at=row.started_at,
                completed_at=finished_at,
                eligibility="pending" if pending else "eligible" if eligible else "ineligible",
                reason=reason,
                baseline=baseline,
            )
            confirm()
            after = self._now()
            if (
                after < now
                or trace.status != "running"
                and trace.finished_at < after - timedelta(days=self._retention_days)
                or baseline.oldest_sample_at is not None
                and baseline.oldest_sample_at < after - timedelta(days=self._retention_days)
            ):
                raise not_found()
        confirm()
        latest = self._now()
        if (
            latest < after
            or trace.status != "running"
            and trace.finished_at < latest - timedelta(days=self._retention_days)
            or baseline.oldest_sample_at is not None
            and baseline.oldest_sample_at < latest - timedelta(days=self._retention_days)
        ):
            raise not_found()
        return report
