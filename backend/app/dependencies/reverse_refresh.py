"""Explicitly refresh one already-indexed configuration; never scan or fetch extracted URLs."""

import asyncio
from datetime import UTC, datetime

from app.clients.sharing import SharingError
from app.content.service import ContentService
from app.dependencies.reverse_index import PageEntry, project
from app.dependencies.reverse_models import ReverseRefreshResult
from app.dependencies.reverse_store import ReverseIndexOwner
from app.operations.policy import OperationsError


class ReverseSourceRefresher:
    OBSERVE_SECONDS = 20

    def __init__(self, content: ContentService, owner: ReverseIndexOwner, gate: asyncio.Semaphore):
        self._content, self._owner, self._gate = content, owner, gate

    async def refresh(self, run_id: str, revision: int, source_id: str) -> ReverseRefreshResult:
        await self._owner.admit(run_id, revision)
        deadline = asyncio.timeout(self.OBSERVE_SECONDS)
        try:
            async with deadline, self._gate:
                created = await self._owner.indexed_created(run_id, revision, source_id)
                try:
                    current = await self._content.source(source_id)
                except SharingError as error:
                    if error.code != "NOT_VISIBLE":
                        raise
                    # Observation precedes replace_source, so a hidden source is a known non-write.
                    raise OperationsError(
                        409,
                        "REFERENCE_SOURCE_NOT_VISIBLE",
                        "This item is not visible to you now. Your saved references were not replaced.",
                    ) from None
                observed = project(PageEntry(source_id, current.item.item_type, created), current)
                if observed.state != "parsed":
                    raise OperationsError(
                        409,
                        "REFERENCE_SOURCE_INCOMPLETE",
                        "The current configuration could not be fully checked. Your saved references were not replaced.",
                    )
        except TimeoutError:
            # Only this refresh's own expired budget is a 504; an unrelated TimeoutError propagates.
            if not deadline.expired():
                raise
            raise SharingError(
                "REFERENCE_OBSERVATION_TIMEOUT",
                "The refresh time budget ended; your saved references were not replaced.",
                504,
            ) from None
        # Storage commit drains separately, just like an index batch. A lost response needs status,
        # never an automatic repeat. Run/revision is checked again inside the atomic write.
        saved = await self._owner.replace_source(run_id, revision, observed)
        return ReverseRefreshResult(source_id=source_id, run=saved.public, checked_at=datetime.now(UTC))
