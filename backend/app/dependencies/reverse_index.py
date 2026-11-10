"""One explicit, bounded batch of the operator's private item-ID reverse-reference index.

A batch reads at most one created-ascending Portal search page of configuration items and the
current metadata and configuration of each new candidate on it, through the operator's own live
session. Only item IDs, closed codes and Portal integers leave this module. The (created C,
same-millisecond offset O) cursor advances only when the whole page was processed; equal-time
ordering, index lag and visibility remain unknown coverage, never an exact missing count.
"""

import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime

from app.clients.sharing import SharingClient, SharingError
from app.content.extractor import CONFIG_TYPES, ITEM_ID
from app.content.service import ContentService, SourceConfiguration
from app.dependencies.reverse_models import MAX_EDGES_PER_SOURCE, PAGE_SIZE, ReverseBatchResult
from app.dependencies.reverse_store import BatchProgress, ObservedSource, ReverseIndexOwner

# Same inclusive creation-range bound as Content browsing.
CREATED_END = 4102444800000
# Portal search returns only the first 10,000 results of a query; no start may pass that window.
NATIVE_WINDOW = 10_000
TYPE_CODES = {
    "Web Map": "web_map",
    "Web Scene": "web_scene",
    "Web Mapping Application": "web_mapping_application",
    "Web Experience": "web_experience",
    "Dashboard": "dashboard",
    "StoryMap": "storymap",
}
if set(TYPE_CODES) != CONFIG_TYPES:
    raise RuntimeError("Reverse-reference type codes must cover exactly the configuration types.")
# Transient failures leave a candidate unread so the held page retries it on the next batch.
TRANSIENT = frozenset(("TIMEOUT", "CONNECTION"))


def invalid_page() -> SharingError:
    return SharingError(
        "INVALID_RESPONSE",
        "Portal returned a search page the index cannot verify; the index did not advance.",
    )


def candidate_query(created_from: int) -> str:
    """Fixed syntax: exact quoted configuration types and an inclusive created range."""
    types = " OR ".join(f'type:"{name}"' for name in sorted(TYPE_CODES))
    return f"({types}) AND created:[{created_from} TO {CREATED_END}]"


@dataclass(frozen=True)
class PageEntry:
    id: str
    item_type: str
    created_ms: int


def validate_page(body: object, created_from: int, start: int) -> tuple[list[PageEntry], bool]:
    """Strict private projection of one raw search page; any doubt refuses the page."""
    if not isinstance(body, dict):
        raise invalid_page()
    results, total, next_start = body.get("results"), body.get("total"), body.get("nextStart")
    if not isinstance(results, list) or len(results) > PAGE_SIZE:
        raise invalid_page()
    if type(total) is not int or total < 0 or type(next_start) is not int:
        raise invalid_page()
    if (next_start != -1 and next_start <= start) or (not results and next_start != -1):
        raise invalid_page()
    entries: list[PageEntry] = []
    seen: set[str] = set()
    previous = created_from
    for result in results:
        if not isinstance(result, dict):
            raise invalid_page()
        identifier, item_type, created = result.get("id"), result.get("type"), result.get("created")
        if not isinstance(identifier, str) or not ITEM_ID.fullmatch(identifier):
            raise invalid_page()
        if identifier.lower() in seen or not isinstance(item_type, str):
            raise invalid_page()
        if type(created) is not int or not previous <= created <= CREATED_END:
            raise invalid_page()
        seen.add(identifier.lower())
        entries.append(PageEntry(identifier.lower(), item_type, created))
        previous = created
    return entries, next_start == -1


def next_cursor(entries: list[PageEntry], created_from: int, offset: int) -> tuple[int, int]:
    if not entries:
        return created_from, offset
    last = entries[-1].created_ms
    same = sum(entry.created_ms == last for entry in entries)
    return last, (offset + same if last == created_from else same)


def project(entry: PageEntry, source: SourceConfiguration) -> ObservedSource:
    item = source.item
    type_code = TYPE_CODES.get(item.item_type, "other")
    targets: tuple[str, ...] = ()
    if type_code == "other" or source.data_status in ("unsupported", "not_applicable"):
        state = "unsupported"
    elif source.data_status == "unavailable":
        state = "unreadable"
    else:
        found = tuple(
            dict.fromkeys(
                reference.target
                for reference in source.references
                if reference.kind == "item" and reference.target != entry.id
            )
        )
        limited = source.limited or len(found) > MAX_EDGES_PER_SOURCE
        targets = found[:MAX_EDGES_PER_SOURCE]
        state = "limited" if limited else "parsed"
    return ObservedSource(entry.id, type_code, state, entry.created_ms, item.modified_ms, targets)


class ReverseIndexer:
    BATCH_SECONDS = 20

    def __init__(
        self,
        client: SharingClient,
        content: ContentService,
        owner: ReverseIndexOwner,
        gate: asyncio.Semaphore,
    ):
        self._client = client
        self._content = content
        self._owner = owner
        # Process-wide traversal gate shared with dependency inspection and reverse lookup.
        self._gate = gate

    async def advance(self, run_id: str, revision: int) -> ReverseBatchResult:
        state = await self._owner.admit(run_id, revision)
        created_from, offset = state.cursor_created_ms, state.cursor_offset
        if offset + PAGE_SIZE > NATIVE_WINDOW:
            # Paging cannot pass this many equal-time results; skipping them would hide coverage.
            progress = BatchProgress(blocked="tie_limit")
        else:
            progress = await self._observe(run_id, created_from, offset)
        saved, outcome = await self._owner.commit(run_id, revision, progress)
        return ReverseBatchResult(outcome=outcome, run=saved.public, checked_at=datetime.now(UTC))

    async def _observe(self, run_id: str, created_from: int, offset: int) -> BatchProgress:
        observed: dict[str, ObservedSource] = {}
        entries: list[PageEntry] | None = None
        pending: list[PageEntry] = []
        finished = False
        complete = False
        deadline = asyncio.timeout(self.BATCH_SECONDS)
        try:
            # One budget covers waiting for the shared traversal slot and every native read; no
            # request starts while admission is still waiting. The later commit has its own drain.
            async with deadline, self._gate:
                body = await self._client.search(
                    candidate_query(created_from),
                    offset + 1,
                    PAGE_SIZE,
                    sort_field="created",
                    sort_order="asc",
                )
                entries, finished = validate_page(body, created_from, offset + 1)
                eligible = [entry for entry in entries if entry.item_type in TYPE_CODES]
                stored = await self._owner.stored(run_id, [entry.id for entry in eligible])
                pending = [entry for entry in eligible if entry.id not in stored]
                await self._read_all(pending, observed)
                complete = len(observed) == len(pending)
        except TimeoutError:
            # Only this batch's own expired budget may hold the page; an unrelated TimeoutError
            # propagates through the safe unexpected-failure boundary and nothing is committed.
            if not deadline.expired():
                raise
            if entries is None:
                raise SharingError(
                    "REFERENCE_OBSERVATION_TIMEOUT",
                    "The batch time budget ended before a verified search page was read; the index did not change.",
                    504,
                ) from None
        return BatchProgress(
            sources=[observed[entry.id] for entry in pending if entry.id in observed],
            cursor=next_cursor(entries, created_from, offset) if complete else None,
            finished=finished and complete,
            tie_uncertain=offset > 0,
        )

    async def _read_all(self, pending: list[PageEntry], observed: dict[str, ObservedSource]) -> None:
        """Read candidates concurrently under the shared request gate; an ended session aborts all."""

        async def read(entry: PageEntry) -> None:
            try:
                source = await self._content.source(entry.id)
            except SharingError as error:
                if error.code not in TRANSIENT:
                    observed[entry.id] = ObservedSource(
                        entry.id, TYPE_CODES[entry.item_type], "unreadable", entry.created_ms, None, ()
                    )
                return
            if source.data_status == "unavailable" and source.data_failure in TRANSIENT:
                # A transient configuration-read failure is retried with the held page, like metadata.
                return
            observed[entry.id] = project(entry, source)

        try:
            async with asyncio.TaskGroup() as group:
                for entry in pending:
                    group.create_task(read(entry))
        except BaseExceptionGroup as failure:
            raise failure.exceptions[0] from None
