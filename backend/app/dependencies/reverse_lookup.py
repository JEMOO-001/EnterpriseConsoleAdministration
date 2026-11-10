"""Reverse lookup: historical index candidates re-read now through the operator's live session.

The target is read first; a target that is not visible now is refused before any index read, so
no count is disclosed. Each candidate's current metadata and configuration are then re-read and
re-extracted. Only a current recognized item-ID reference is `confirmed_now`; sources whose
metadata is not visible now, or was not read within the budget, are withheld entirely.
"""

import asyncio
from datetime import UTC, datetime

from app.clients.sharing import SharingError
from app.content.service import ContentService, SourceConfiguration
from app.dependencies.reverse_models import (
    LOOKUP_PAGE,
    MatchState,
    ReverseMatch,
    ReverseReferenceReport,
)
from app.dependencies.reverse_store import Candidate, ReverseIndexOwner

WITHHELD = None


def classify(source: SourceConfiguration, target_id: str) -> tuple[MatchState, list[str]]:
    paths = list(
        dict.fromkeys(
            reference.path
            for reference in source.references
            if reference.kind == "item" and reference.target == target_id
        )
    )
    if source.data_status == "parsed" and paths:
        return "confirmed_now", paths
    if source.data_status == "parsed" and not source.limited:
        return "not_observed_now", []
    return "unknown_now", []


async def read_sources(
    content: ContentService,
    candidates: list[Candidate],
    current: dict[str, SourceConfiguration | None],
) -> None:
    """Re-read a bounded saved page; session rejection cancels sibling source reads."""

    async def read(candidate: Candidate) -> None:
        try:
            source = await content.source(candidate.source_id)
        except SharingError:
            current[candidate.source_id] = WITHHELD
            return
        current[candidate.source_id] = source

    try:
        async with asyncio.TaskGroup() as group:
            for candidate in candidates:
                group.create_task(read(candidate))
    except BaseExceptionGroup as failure:
        raise failure.exceptions[0] from None


class ReverseLookup:
    LOOKUP_SECONDS = 20

    def __init__(self, content: ContentService, owner: ReverseIndexOwner, gate: asyncio.Semaphore):
        self._content = content
        self._owner = owner
        # Process-wide traversal gate shared with dependency inspection and index batches.
        self._gate = gate

    async def lookup(self, target_id: str, start: int) -> ReverseReferenceReport:
        current: dict[str, SourceConfiguration | None] = {}
        listed = partial = False
        target = state = None
        candidates: list[Candidate] = []
        more = False
        deadline = asyncio.timeout(self.LOOKUP_SECONDS)
        try:
            # One budget covers waiting for the shared traversal slot, the target read, the private
            # candidate read and every source re-read. No request starts while admission waits.
            async with deadline, self._gate:
                target = await self._content.item(target_id)
                state, candidates, more = await self._owner.candidates(target_id, start)
                listed = True
                await read_sources(self._content, candidates, current)
        except TimeoutError:
            if not deadline.expired():
                raise
            if not listed:
                raise SharingError(
                    "REFERENCE_OBSERVATION_TIMEOUT",
                    "The lookup time budget ended before the selected item and its candidates were read.",
                    504,
                ) from None
            partial = True
        matches = []
        for candidate in candidates:
            source = current.get(candidate.source_id, WITHHELD)
            if source is WITHHELD:
                continue
            match_state, paths = classify(source, target_id)
            matches.append(
                ReverseMatch(
                    source=source.item,
                    state=match_state,
                    paths=paths[:3],
                    paths_truncated=len(paths) > 3,
                    observed_at=candidate.observed_at,
                )
            )
        return ReverseReferenceReport(
            target=target,
            run_id=state.id if state else None,
            index=state.public if state else None,
            matches=matches,
            start=start,
            next_start=start + LOOKUP_PAGE if more else None,
            withheld=len(matches) != len(candidates),
            partial=partial,
            scope=self._content.scope,
            checked_at=datetime.now(UTC),
        )
