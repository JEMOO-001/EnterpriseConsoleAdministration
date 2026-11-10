"""Durable private reverse-reference index, owned by one verified operator per Portal.

Every write takes the `references` admission gate first (FOR UPDATE on PostgreSQL; SQLite's
BEGIN IMMEDIATE already serializes), so capacity, compare-and-swap, rebuild, delete and
retention cannot interleave across requests or processes. The session lease is confirmed inside
each transaction before any write and again as the last statement before commit; a failed
confirmation rolls the whole unit back. Commit itself can still race a sign-out, in which case
the progress belongs to the same verified operator and the caller withholds the response.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from sqlalchemy import and_, delete, func, insert, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.clock import Clock
from app.dependencies.reverse_models import (
    LOOKUP_PAGE,
    MAX_EDGES,
    MAX_EDGES_PER_SOURCE,
    MAX_INDEXES,
    MAX_SOURCES,
    BatchOutcome,
    BlockedReason,
    ReverseIndexRun,
    ReverseSourceCounts,
    SourceState,
)
from app.operations.policy import OperationsError
from app.operations.records import Actor, new_id
from app.storage.database import Database, shielded
from app.storage.schema import REFERENCES_GATE, admission_gates
from app.storage.schema import reference_edges as edges
from app.storage.schema import reference_runs as runs
from app.storage.schema import reference_sources as sources

STATE_COLUMNS: dict[SourceState, str] = {
    "parsed": "parsed_sources",
    "limited": "limited_sources",
    "unsupported": "unsupported_sources",
    "unreadable": "unreadable_sources",
}


def changed() -> OperationsError:
    # The same answer for a stale revision, a replaced or deleted run, and another operator's run.
    return OperationsError(
        409,
        "REFERENCE_INDEX_CHANGED",
        "Your reverse-reference index changed since it was read. Check its status before continuing.",
    )


@dataclass(frozen=True)
class ObservedSource:
    source_id: str
    type_code: str
    state: SourceState
    created_ms: int
    modified_ms: int | None
    targets: tuple[str, ...]


@dataclass(frozen=True)
class BatchProgress:
    """What one explicit batch observed. The cursor moves only when the whole page was processed."""

    sources: list[ObservedSource] = field(default_factory=list)
    cursor: tuple[int, int] | None = None
    finished: bool = False
    tie_uncertain: bool = False
    blocked: BlockedReason | None = None


@dataclass(frozen=True)
class RunState:
    id: str
    revision: int
    status: str
    blocked_reason: str | None
    cursor_created_ms: int
    cursor_offset: int
    tie_uncertain: bool
    public: ReverseIndexRun


@dataclass(frozen=True)
class Candidate:
    source_id: str
    observed_at: datetime


def _state(row) -> RunState:
    return RunState(
        id=row.id,
        revision=row.revision,
        status=row.status,
        blocked_reason=row.blocked_reason,
        cursor_created_ms=row.cursor_created_ms,
        cursor_offset=row.cursor_offset,
        tie_uncertain=row.tie_uncertain,
        public=ReverseIndexRun(
            run_id=row.id,
            revision=row.revision,
            status=row.status,
            blocked_reason=row.blocked_reason,
            tie_uncertain=row.tie_uncertain,
            pages_completed=row.pages_completed,
            sources=ReverseSourceCounts(
                parsed=row.parsed_sources,
                limited=row.limited_sources,
                unsupported=row.unsupported_sources,
                unreadable=row.unreadable_sources,
            ),
            edges=row.edge_count,
            started_at=row.started_at,
            updated_at=row.updated_at,
            finished_at=row.finished_at,
        ),
    )


def _total(row) -> int:
    return sum(getattr(row, column) for column in STATE_COLUMNS.values())


class ReverseReferenceStore:
    def __init__(self, database: Database, clock: Clock, *, retention_days: int):
        self._database = database
        self._clock = clock
        self._retention = timedelta(days=retention_days)

    def owner(self, actor: Actor, confirm: Callable[[], None]) -> "ReverseIndexOwner":
        return ReverseIndexOwner(self, actor, confirm)

    async def prune(self, session: AsyncSession, _portal: str, now: datetime) -> None:
        """Expire indexes by their last write across Portals, matching the global capacity bound.

        The Portal argument is retained for the worker hook contract. Old configured Portals must
        not strand capacity forever. Without the gate row nothing is deleted, and the worker's
        shared retention unit continues. Status and lookup reads do not extend this retention.
        """
        if not await references_locked(session):
            return
        await session.execute(delete(runs).where(runs.c.updated_at < now - self._retention))

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[AsyncSession]:
        """One unit whose commit or rollback drains even if the caller is cancelled."""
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

    def now(self, after: datetime | None = None) -> datetime:
        now = self._clock.now()
        if after is not None and now < after:
            raise OperationsError(
                409,
                "REFERENCE_INDEX_CLOCK_CHANGED",
                "The Console clock moved backwards since the index was last saved; progress was not recorded.",
            )
        return now


async def references_locked(session: AsyncSession) -> bool:
    """Lock the migrated gate row; False when it is absent, so nothing may be written unserialized."""
    row = (
        await session.execute(
            select(admission_gates.c.name).where(admission_gates.c.name == REFERENCES_GATE).with_for_update()
        )
    ).first()
    return row is not None


async def lock_references(session: AsyncSession) -> None:
    if not await references_locked(session):
        raise OperationsError(
            503,
            "REFERENCE_INDEX_STORAGE",
            "Reverse-reference storage is not ready (its admission gate is missing); nothing was changed.",
        )


class ReverseIndexOwner:
    """The verified operator's own index; every statement is scoped to the exact Portal and actor key."""

    def __init__(self, store: ReverseReferenceStore, actor: Actor, confirm: Callable[[], None]):
        self._store = store
        self._actor = actor
        self._confirm = confirm

    def _owner(self):
        return and_(runs.c.portal == self._actor.portal, runs.c.actor_key == self._actor.key)

    async def _row(self, session: AsyncSession):
        return (await session.execute(select(runs).where(self._owner()))).first()

    async def _current(self, session: AsyncSession, run_id: str, revision: int):
        row = await self._row(session)
        if row is None or row.id != run_id or row.revision != revision:
            raise changed()
        return row

    async def status(self) -> RunState | None:
        async with self._store.transaction() as session:
            row = await self._row(session)
        self._confirm()
        return _state(row) if row is not None else None

    async def start(self) -> RunState:
        async with self._store.transaction() as session:
            await lock_references(session)
            self._confirm()
            if await self._row(session) is not None:
                raise OperationsError(
                    409,
                    "REFERENCE_INDEX_EXISTS",
                    "You already have a reverse-reference index. Continue it, or rebuild it explicitly.",
                )
            if (await session.execute(select(func.count()).select_from(runs))).scalar_one() >= MAX_INDEXES:
                raise OperationsError(
                    409,
                    "REFERENCE_INDEX_CAPACITY",
                    f"The Console already retains {MAX_INDEXES} private reverse-reference indexes. "
                    "Retention removes indexes that have not been updated; try again later or ask an operator to delete theirs.",
                )
            row = await self._insert(session)
            self._confirm()
        return _state(row)

    async def rebuild(self, run_id: str, revision: int) -> RunState:
        async with self._store.transaction() as session:
            await lock_references(session)
            self._confirm()
            await self._current(session, run_id, revision)
            # Replacing one's own index never changes the retained-index count.
            await session.execute(delete(runs).where(self._owner()))
            row = await self._insert(session)
            self._confirm()
        return _state(row)

    async def delete(self, run_id: str, revision: int) -> None:
        async with self._store.transaction() as session:
            await lock_references(session)
            self._confirm()
            await self._current(session, run_id, revision)
            await session.execute(delete(runs).where(self._owner()))
            self._confirm()

    async def admit(self, run_id: str, revision: int) -> RunState:
        """The current run a batch may continue; refused before any native request."""
        state = await self._read_current(run_id, revision)
        if state.status == "blocked":
            raise OperationsError(
                409,
                "REFERENCE_INDEX_BLOCKED",
                "This index cannot continue past its recorded limit. Rebuild or delete it explicitly.",
            )
        return state

    async def _read_current(self, run_id: str, revision: int) -> RunState:
        async with self._store.transaction() as session:
            row = await self._current(session, run_id, revision)
        self._confirm()
        return _state(row)

    async def stored(self, run_id: str, source_ids: list[str]) -> set[str]:
        if not source_ids:
            return set()
        async with self._store.transaction() as session:
            await self._row_for(session, run_id)
            rows = await session.execute(
                select(sources.c.source_id).where(
                    sources.c.run_id == run_id, sources.c.source_id.in_(source_ids)
                )
            )
            found = set(rows.scalars())
        self._confirm()
        return found

    async def _row_for(self, session: AsyncSession, run_id: str):
        row = await self._row(session)
        if row is None or row.id != run_id:
            raise changed()
        return row

    async def indexed_created(self, run_id: str, revision: int, source_id: str) -> int:
        """Read only an existing source's cursor provenance; no browser-supplied creation time."""
        async with self._store.transaction() as session:
            await self._current(session, run_id, revision)
            created = await session.scalar(
                select(sources.c.created_ms).where(
                    sources.c.run_id == run_id, sources.c.source_id == source_id
                )
            )
        self._confirm()
        if created is None:
            # A deterministic refusal before any Portal read or write; 409 marks it as known not-applied.
            raise OperationsError(
                409,
                "REFERENCE_SOURCE_NOT_INDEXED",
                "This item is not in your current index. Index its search page before refreshing it.",
            )
        return created

    async def replace_source(self, run_id: str, revision: int, source: ObservedSource) -> RunState:
        """Replace one fully parsed source atomically; incomplete reads never erase historical edges."""
        if (
            source.state != "parsed"
            or len(source.targets) > MAX_EDGES_PER_SOURCE
            or len(set(source.targets)) != len(source.targets)
        ):
            raise ValueError("Only a fully parsed source with distinct bounded targets may replace edges.")
        async with self._store.transaction() as session:
            await lock_references(session)
            self._confirm()
            row = await self._current(session, run_id, revision)
            if row.status == "blocked":
                raise changed()
            source_key = and_(sources.c.run_id == run_id, sources.c.source_id == source.source_id)
            old = (await session.execute(select(sources).where(source_key))).first()
            if old is None or old.created_ms != source.created_ms:
                raise changed()
            edge_key = and_(edges.c.run_id == run_id, edges.c.source_id == source.source_id)
            previous_edges = await session.scalar(select(func.count()).select_from(edges).where(edge_key))
            count = row.edge_count - previous_edges + len(source.targets)
            if count > MAX_EDGES:
                raise OperationsError(
                    409,
                    "REFERENCE_REFRESH_LIMIT",
                    "The refreshed references would exceed your index limit. Nothing was replaced.",
                )
            if count < 0 or getattr(row, STATE_COLUMNS[old.state]) < 1:
                raise OperationsError(503, "REFERENCE_INDEX_STORAGE", "Index counts could not be verified.")
            now = self._store.now(after=row.updated_at)
            self._confirm()
            await session.execute(delete(edges).where(edge_key))
            if source.targets:
                await session.execute(
                    insert(edges),
                    [
                        {"run_id": run_id, "source_id": source.source_id, "target_id": target}
                        for target in source.targets
                    ],
                )
            await session.execute(
                update(sources)
                .where(source_key)
                .values(
                    type_code=source.type_code,
                    state="parsed",
                    modified_ms=source.modified_ms,
                    observed_at=now,
                )
            )
            counts = {
                column: getattr(row, column) - int(old.state == state) + int(state == "parsed")
                for state, column in STATE_COLUMNS.items()
            }
            result = await session.execute(
                update(runs)
                .where(self._owner(), runs.c.id == run_id, runs.c.revision == revision)
                .values(revision=revision + 1, updated_at=now, edge_count=count, **counts)
            )
            if result.rowcount != 1:
                raise changed()
            saved = await self._row(session)
            self._confirm()
        return _state(saved)

    async def commit(
        self, run_id: str, revision: int, progress: BatchProgress
    ) -> tuple[RunState, BatchOutcome]:
        for source in progress.sources:
            if len(source.targets) > MAX_EDGES_PER_SOURCE or len(set(source.targets)) != len(source.targets):
                raise ValueError("Observed sources must carry distinct, bounded targets.")
        async with self._store.transaction() as session:
            await lock_references(session)
            self._confirm()
            row = await self._current(session, run_id, revision)
            if row.status == "blocked":
                raise changed()
            now = self._store.now(after=row.updated_at)
            present = (
                set(
                    (
                        await session.execute(
                            select(sources.c.source_id).where(
                                sources.c.run_id == run_id,
                                sources.c.source_id.in_([source.source_id for source in progress.sources]),
                            )
                        )
                    ).scalars()
                )
                if progress.sources
                else set()
            )
            new = [source for source in progress.sources if source.source_id not in present]
            new_edges = sum(len(source.targets) for source in new)
            blocked = progress.blocked
            if blocked is None and _total(row) + len(new) > MAX_SOURCES:
                blocked = "source_cap"
            elif blocked is None and row.edge_count + new_edges > MAX_EDGES:
                blocked = "edge_cap"
            values: dict = {"revision": row.revision + 1, "updated_at": now}
            if blocked is not None:
                # Nothing from this batch is stored: a source is never kept with dropped targets.
                values.update(status="blocked", blocked_reason=blocked, finished_at=None)
                outcome: BatchOutcome = "blocked"
            else:
                if new:
                    await session.execute(
                        insert(sources),
                        [
                            {
                                "run_id": run_id,
                                "source_id": source.source_id,
                                "type_code": source.type_code,
                                "state": source.state,
                                "created_ms": source.created_ms,
                                "modified_ms": source.modified_ms,
                                "observed_at": now,
                            }
                            for source in new
                        ],
                    )
                    pairs = [
                        {"run_id": run_id, "source_id": source.source_id, "target_id": target}
                        for source in new
                        for target in source.targets
                    ]
                    if pairs:
                        await session.execute(insert(edges), pairs)
                for state, column in STATE_COLUMNS.items():
                    values[column] = getattr(row, column) + sum(source.state == state for source in new)
                values["edge_count"] = row.edge_count + new_edges
                values["tie_uncertain"] = row.tie_uncertain or progress.tie_uncertain
                if progress.cursor is not None:
                    values.update(
                        cursor_created_ms=progress.cursor[0],
                        cursor_offset=progress.cursor[1],
                        pages_completed=row.pages_completed + 1,
                    )
                if progress.cursor is not None and progress.finished:
                    values.update(status="walk_finished", finished_at=now)
                    outcome = "finished"
                else:
                    values.update(status="walking", finished_at=None)
                    outcome = "advanced" if progress.cursor is not None else "page_partial"
            result = await session.execute(
                update(runs)
                .where(self._owner(), runs.c.id == run_id, runs.c.revision == revision)
                .values(**values)
            )
            if result.rowcount != 1:
                raise changed()
            saved = await self._row(session)
            self._confirm()
        return _state(saved), outcome

    async def source_page(
        self, run_id: str, revision: int, start: int
    ) -> tuple[RunState, list[Candidate], bool]:
        """One stable page of this operator's saved source catalog; no index write or target URL."""
        async with self._store.transaction() as session:
            self._confirm()
            row = await self._current(session, run_id, revision)
            found = (
                await session.execute(
                    select(sources.c.source_id, sources.c.observed_at)
                    .where(sources.c.run_id == row.id)
                    .order_by(sources.c.source_id)
                    .offset(start)
                    .limit(LOOKUP_PAGE + 1)
                )
            ).all()
        self._confirm()
        return (
            _state(row),
            [Candidate(source_id, observed_at) for source_id, observed_at in found[:LOOKUP_PAGE]],
            len(found) > LOOKUP_PAGE,
        )

    async def verify_run(self, run_id: str, revision: int) -> None:
        """Withhold a completed observation if its saved source selection is no longer current."""
        await self._read_current(run_id, revision)

    async def candidates(self, target_id: str, start: int) -> tuple[RunState | None, list[Candidate], bool]:
        """Historical sources whose configuration referenced the target, in a stable ID order."""
        async with self._store.transaction() as session:
            row = await self._row(session)
            if row is None:
                found = []
            else:
                found = (
                    await session.execute(
                        select(edges.c.source_id, sources.c.observed_at)
                        .join(
                            sources,
                            and_(
                                sources.c.run_id == edges.c.run_id, sources.c.source_id == edges.c.source_id
                            ),
                        )
                        .where(
                            edges.c.run_id == row.id,
                            edges.c.target_id == target_id,
                            edges.c.source_id != target_id,
                        )
                        .order_by(edges.c.source_id)
                        .offset(start)
                        .limit(LOOKUP_PAGE + 1)
                    )
                ).all()
        self._confirm()
        if row is None:
            return None, [], False
        return (
            _state(row),
            [Candidate(source_id, observed_at) for source_id, observed_at in found[:LOOKUP_PAGE]],
            len(found) > LOOKUP_PAGE,
        )

    async def _insert(self, session: AsyncSession):
        now = self._store.now()
        await session.execute(
            insert(runs).values(
                id=new_id(),
                portal=self._actor.portal,
                actor_key=self._actor.key,
                actor=self._actor.username,
                revision=0,
                status="walking",
                blocked_reason=None,
                cursor_created_ms=0,
                cursor_offset=0,
                tie_uncertain=False,
                pages_completed=0,
                parsed_sources=0,
                limited_sources=0,
                unsupported_sources=0,
                unreadable_sources=0,
                edge_count=0,
                started_at=now,
                updated_at=now,
                finished_at=None,
            )
        )
        return await self._row(session)
