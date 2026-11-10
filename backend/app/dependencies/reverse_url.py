"""Explicit bounded URL checks over saved source IDs; the selected URL is never fetched."""

import asyncio
from datetime import UTC, datetime

from app.clients.sharing import SharingError
from app.content.service import ContentService, SourceConfiguration
from app.dependencies.reverse_lookup import read_sources
from app.dependencies.reverse_models import LOOKUP_PAGE, ReverseMatch
from app.dependencies.reverse_store import Candidate, ReverseIndexOwner
from app.dependencies.reverse_url_models import UrlLookupRequest, UrlReferenceReport, url_reference_key


def matching_paths(source: SourceConfiguration, target: tuple[str, str, int, str]) -> tuple[list[str], bool]:
    """Positive current metadata/configuration facts, with separate incompleteness evidence."""
    limited = (
        source.metadata_url_limited
        or source.url_comparison_limited
        or source.limited
        or source.data_status != "parsed"
    )
    addresses = []
    if source.item.url is not None:
        addresses.append(("item.url", source.item.url))
    if source.data_status == "parsed":
        addresses.extend(
            (reference.path, reference.target) for reference in source.references if reference.kind == "url"
        )
    paths = []
    for path, address in addresses:
        key = url_reference_key(address)
        if key is None:
            limited = True
        elif key == target:
            paths.append(path)
    return list(dict.fromkeys(paths)), limited


class ReverseUrlLookup:
    LOOKUP_SECONDS = 20

    def __init__(self, content: ContentService, owner: ReverseIndexOwner, gate: asyncio.Semaphore):
        self._content, self._owner, self._gate = content, owner, gate

    async def lookup(self, request: UrlLookupRequest) -> UrlReferenceReport:
        target = url_reference_key(request.url)
        if target is None:
            raise ValueError("A validated service/layer address is required.")
        current: dict[str, SourceConfiguration | None] = {}
        candidates: list[Candidate] = []
        state = None
        more = partial = False
        deadline = asyncio.timeout(self.LOOKUP_SECONDS)
        try:
            async with deadline, self._gate:
                state, candidates, more = await self._owner.source_page(
                    request.run_id, request.revision, request.start
                )
                await read_sources(self._content, candidates, current)
        except TimeoutError:
            if not deadline.expired():
                raise
            if state is None:
                raise SharingError(
                    "REFERENCE_OBSERVATION_TIMEOUT",
                    "The URL check time budget ended before your source page was read.",
                    504,
                ) from None
            partial = True
        # Storage confirmation is separate from the cooperative observation budget. A changed,
        # deleted or expired catalog cannot publish a response from its earlier source selection.
        await self._owner.verify_run(request.run_id, request.revision)
        matches = []
        withheld = False
        for candidate in candidates:
            source = current.get(candidate.source_id)
            if source is None:
                withheld = True
                continue
            paths, limited = matching_paths(source, target)
            withheld = withheld or limited
            if paths:
                # Only bounded display facts leave this URL check, never full tags or native URLs.
                item = source.item
                if len(item.title) > 1024 or len(item.owner) > 256:
                    withheld = True
                    continue
                matches.append(
                    ReverseMatch(
                        source=item.model_copy(update={"tags": [], "url": None}),
                        state="confirmed_now",
                        paths=paths[:3],
                        paths_truncated=len(paths) > 3,
                        observed_at=candidate.observed_at,
                    )
                )
        return UrlReferenceReport(
            target_url=request.url,
            index=state.public,
            matches=matches,
            start=request.start,
            next_start=request.start + LOOKUP_PAGE if more else None,
            withheld=withheld,
            partial=partial,
            scope=self._content.scope,
            checked_at=datetime.now(UTC),
        )
