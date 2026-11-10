"""Reverse-reference index domain and storage on real migrated SQLite; only Portal HTTP is synthetic."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from sqlalchemy import delete, func, select

from app.clients.sharing import PortalAuthenticationError, SharingClient, SharingError
from app.content.extractor import ITEM_KEYS, ReferenceExtractor
from app.content.models import PortalItem, Reference
from app.content.service import ContentService, SourceConfiguration
from app.dependencies import reverse_store
from app.dependencies.reverse_index import ReverseIndexer, candidate_query, next_cursor, validate_page
from app.dependencies.reverse_lookup import ReverseLookup, classify
from app.dependencies.reverse_models import ReverseIndexRun, ReverseSourceCounts
from app.dependencies.reverse_refresh import ReverseSourceRefresher
from app.dependencies.reverse_store import BatchProgress, Candidate, ObservedSource, ReverseReferenceStore
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import admission_gates, reference_edges, reference_sources
from tests.operations_support import PORTAL, ManualClock

A, B, C, T = "a" * 32, "b" * 32, "c" * 32, "f" * 32
ALICE = Actor.of(PORTAL, "alice")


def entry(identifier: str, created: int, item_type: str = "Web Map") -> dict:
    return {"id": identifier, "type": item_type, "created": created}


def page(results: list, next_start: int = -1, total: int | None = None) -> dict:
    return {"results": results, "total": len(results) if total is None else total, "nextStart": next_start}


def source(identifier: str, *targets: str, state: str = "parsed") -> ObservedSource:
    return ObservedSource(identifier, "web_map", state, 100, 200, tuple(targets))


@pytest.mark.parametrize(
    "body",
    [
        page([{"id": A, "type": "Web Map"}]),  # created missing
        page([entry(A, 5)]),  # before the cursor
        page([entry(A, 20), entry(B, 15)]),  # decreasing
        page([entry(A, 20), entry(A.upper(), 20)]),  # duplicate ID
        page([entry(A, 20.0)]),  # not an integer
        page([entry(A, True)]),
        page([entry(A, 4102444800001)]),  # out of range
        page([entry("z" * 32, 20)]),
        page([entry(A, 20)], next_start=1),  # non-forward nextStart
        page([], next_start=51),  # empty page that claims more
        page([entry(A, 20)] * 51),
        {"results": [], "total": "1", "nextStart": -1},
        {"results": {}, "total": 0, "nextStart": -1},
        [],
    ],
)
def test_unverifiable_search_pages_are_refused_without_a_cursor(body):
    with pytest.raises(SharingError) as error:
        validate_page(body, 10, 1)
    assert error.value.code == "INVALID_RESPONSE" and "did not advance" in error.value.message


def test_pages_keep_order_and_the_cursor_tracks_equal_time_offsets():
    entries, finished = validate_page(page([entry(A.upper(), 10), entry(B, 10)], next_start=3), 10, 1)
    assert [item.id for item in entries] == [A, B] and not finished
    assert next_cursor(entries, 10, 4) == (10, 6)  # Still inside the same millisecond.
    entries, finished = validate_page(page([entry(A, 10), entry(B, 30), entry(C, 30)]), 10, 1)
    assert finished and next_cursor(entries, 10, 4) == (30, 2)
    assert next_cursor([], 30, 2) == (30, 2)
    # The total is never interpreted; a saturated native total is accepted but ignored.
    assert validate_page(page([], total=10_000), 0, 1) == ([], True)


def test_query_uses_fixed_exact_quoted_types_and_an_inclusive_created_range():
    query = candidate_query(1700000000000)
    assert query == (
        '(type:"Dashboard" OR type:"StoryMap" OR type:"Web Experience" OR type:"Web Map" OR '
        'type:"Web Mapping Application" OR type:"Web Scene") AND created:[1700000000000 TO 4102444800000]'
    )


def configuration(data, item_type="Web Map"):
    async def run():
        def handler(request):
            if request.url.path.endswith("/data"):
                return httpx.Response(200, json=data)
            return httpx.Response(
                200, json={"id": A, "title": "Private title", "type": item_type, "owner": "o", "modified": 7}
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            content = ContentService(SharingClient(http, PORTAL), ReferenceExtractor(PORTAL))
            return await content.detail(A), await content.source(A)

    return asyncio.run(run())


def test_detail_projection_is_unchanged_and_source_evidence_types_extractor_limits():
    data = {"operationalLayers": [{"itemId": T}, {"itemId": B}], "baseMap": {"itemId": T}}
    detail, current = configuration(data)
    assert [(reference.target, reference.path) for reference in detail.references] == [
        (T, "$.baseMap.itemId"),
        (B, "$.operationalLayers[1].itemId"),
        (T, "$.operationalLayers[0].itemId"),
    ]
    assert detail.data_status == "parsed" and detail.item.title == "Private title"
    assert (current.references, current.data_status, current.notes) == (
        detail.references,
        detail.data_status,
        detail.notes,
    )
    assert not current.limited and detail.metadata_checks is not None
    assert classify(current, T) == ("confirmed_now", ["$.baseMap.itemId", "$.operationalLayers[0].itemId"])
    assert classify(current, C) == ("not_observed_now", [])
    # Truncation is typed walker evidence; the human note is unchanged for item details.
    limited_detail, limited = configuration({"layers": [{"itemId": f"{index:032x}"} for index in range(250)]})
    assert limited.limited and "Configuration extraction reached its size limit." in limited_detail.notes
    assert classify(limited, T) == ("unknown_now", [])
    _, unreadable = configuration(None)
    assert unreadable.data_status == "unavailable" and classify(unreadable, T) == ("unknown_now", [])


def test_existing_extract_contract_is_preserved():
    extractor = ReferenceExtractor(PORTAL)
    references, notes = extractor.extract({"map": {"itemId": T}})
    inspected = extractor.inspect({"map": {"itemId": T}})
    assert (references, notes) == (inspected.references, inspected.notes) and not inspected.limited


def database(path) -> Database:
    return Database(DatabaseLocation.sqlite_file(path))


def store_run(path, coroutine_factory, clock=None):
    async def run():
        db = database(path)
        assert await db.open()
        try:
            store = ReverseReferenceStore(db, clock or ManualClock(), retention_days=30)
            return await coroutine_factory(db, store)
        finally:
            await db.close()

    return asyncio.run(run())


def test_commit_is_compare_and_swap_and_never_replays(isolated_operation_storage):
    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        progress = BatchProgress([source(A, T), source(B, T, C)], cursor=(100, 2))
        first, second = await asyncio.gather(
            owner.commit(run.id, 0, progress), owner.commit(run.id, 0, progress), return_exceptions=True
        )
        outcomes = sorted([type(first).__name__, type(second).__name__])
        saved = await owner.status()
        with pytest.raises(OperationsError) as replay:
            await owner.commit(run.id, 0, progress)
        return outcomes, saved, replay.value.code

    outcomes, saved, replay = store_run(isolated_operation_storage, scenario)
    assert outcomes == ["OperationsError", "tuple"]
    assert (saved.revision, saved.public.sources.parsed, saved.public.edges) == (1, 2, 3)
    assert replay == "REFERENCE_INDEX_CHANGED"


@pytest.mark.parametrize("ends_at", [1, 2])
def test_lease_is_checked_inside_the_transaction_and_failure_rolls_back(isolated_operation_storage, ends_at):
    calls = []

    def session_ends():
        # Check 1 follows the gate lock before any write; check 2 is the last statement before commit.
        calls.append(1)
        if len(calls) == ends_at:
            raise PortalAuthenticationError()

    async def scenario(db, store):
        run = await store.owner(ALICE, lambda: None).start()
        with pytest.raises(PortalAuthenticationError):
            await store.owner(ALICE, session_ends).commit(run.id, 0, BatchProgress([source(A, T)], (1, 1)))
        return await store.owner(ALICE, lambda: None).status()

    saved = store_run(isolated_operation_storage, scenario)
    assert len(calls) == ends_at
    assert (saved.revision, saved.public.sources.parsed, saved.public.edges) == (0, 0, 0)


def test_cancellation_at_commit_keeps_progress_and_leaves_outcome_to_a_status_read(
    isolated_operation_storage,
):
    async def scenario(db, store):
        run = await store.owner(ALICE, lambda: None).start()
        calls = []

        def cancel_at_last_check():
            calls.append(1)
            if len(calls) == 2:
                asyncio.current_task().cancel()

        task = asyncio.create_task(
            store.owner(ALICE, cancel_at_last_check).commit(run.id, 0, BatchProgress([source(A, T)], (1, 1)))
        )
        with pytest.raises(asyncio.CancelledError):
            await task
        return await store.owner(ALICE, lambda: None).status()

    saved = store_run(isolated_operation_storage, scenario)
    # The shielded commit completed; only a fresh status read can tell the caller.
    assert (saved.revision, saved.public.sources.parsed) == (1, 1)


def test_caps_block_without_keeping_a_partial_batch(isolated_operation_storage, monkeypatch):
    monkeypatch.setattr(reverse_store, "MAX_SOURCES", 2)

    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        state, outcome = await owner.commit(
            run.id, 0, BatchProgress([source(A), source(B), source(C)], (1, 3))
        )
        with pytest.raises(OperationsError) as admit:
            await owner.admit(run.id, state.revision)
        return state, outcome, admit.value.code

    state, outcome, refused = store_run(isolated_operation_storage, scenario)
    assert outcome == "blocked" and state.public.blocked_reason == "source_cap"
    assert state.public.sources.parsed == 0 and state.cursor_created_ms == 0
    assert refused == "REFERENCE_INDEX_BLOCKED"


def test_edge_cap_blocks(isolated_operation_storage, monkeypatch):
    monkeypatch.setattr(reverse_store, "MAX_EDGES", 2)

    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        return await owner.commit(run.id, 0, BatchProgress([source(A, T, B, C)], (1, 1)))

    state, outcome = store_run(isolated_operation_storage, scenario)
    assert outcome == "blocked" and state.public.blocked_reason == "edge_cap" and state.public.edges == 0


def test_capacity_holds_under_concurrent_starts_from_separate_engines(isolated_operation_storage):
    async def run():
        engines = [database(isolated_operation_storage) for _ in range(2)]
        for engine in engines:
            assert await engine.open()
        try:
            stores = [ReverseReferenceStore(engine, ManualClock(), retention_days=30) for engine in engines]
            results = await asyncio.gather(
                *(
                    stores[index % 2].owner(Actor.of(PORTAL, f"user{index}"), lambda: None).start()
                    for index in range(20)
                ),
                return_exceptions=True,
            )
        finally:
            for engine in engines:
                await engine.close()
        return results

    results = asyncio.run(run())
    refused = [result for result in results if isinstance(result, OperationsError)]
    assert len(results) - len(refused) == 16
    assert {error.code for error in refused} == {"REFERENCE_INDEX_CAPACITY"}


def test_owner_keys_are_exact_and_case_sensitive(isolated_operation_storage):
    async def scenario(db, store):
        upper = await store.owner(Actor.of(PORTAL, "Alice"), lambda: None).start()
        lower = store.owner(ALICE, lambda: None)
        assert await lower.status() is None
        with pytest.raises(OperationsError) as foreign:
            await lower.commit(upper.id, 0, BatchProgress([source(A, T)], (1, 1)))
        mine = await lower.start()
        return upper, mine, foreign.value.code

    upper, mine, code = store_run(isolated_operation_storage, scenario)
    assert upper.id != mine.id and code == "REFERENCE_INDEX_CHANGED"


def test_rebuild_delete_and_prune_fence_stale_batches(isolated_operation_storage):
    clock = ManualClock()

    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        rebuilt = await owner.rebuild(run.id, 0)
        stale = []
        for attempt in (
            owner.commit(run.id, 0, BatchProgress([source(A, T)], (1, 1))),
            owner.rebuild(run.id, 0),
            owner.delete(rebuilt.id, 5),
        ):
            with pytest.raises(OperationsError) as error:
                await attempt
            stale.append(error.value.code)
        clock.advance(timedelta(days=31).total_seconds())
        async with db.transaction() as session:
            await store.prune(session, ALICE.portal, clock.now())
        with pytest.raises(OperationsError) as pruned:
            await owner.commit(rebuilt.id, 0, BatchProgress([source(A, T)], (1, 1)))
        return stale, pruned.value.code, await owner.status()

    stale, pruned, status = store_run(isolated_operation_storage, scenario, clock)
    assert stale == ["REFERENCE_INDEX_CHANGED"] * 3
    assert pruned == "REFERENCE_INDEX_CHANGED" and status is None


def test_clock_rewind_refuses_progress(isolated_operation_storage):
    clock = ManualClock()

    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        clock.advance(-60)
        with pytest.raises(OperationsError) as error:
            await owner.commit(run.id, 0, BatchProgress([source(A, T)], (1, 1)))
        return error.value.code, await owner.status()

    code, status = store_run(isolated_operation_storage, scenario, clock)
    assert code == "REFERENCE_INDEX_CLOCK_CHANGED" and status.revision == 0


def test_retention_reclaims_old_portal_capacity_and_preserves_fresh_indexes(
    isolated_operation_storage, monkeypatch
):
    monkeypatch.setattr(reverse_store, "MAX_INDEXES", 3)
    clock = ManualClock()
    current_portal = "https://new-portal.test/portal"

    async def scenario(db, store):
        old = store.owner(ALICE, lambda: None)
        run = await old.start()
        await old.commit(run.id, 0, BatchProgress([source(A, T)], (1, 1)))
        await store.owner(Actor.of(PORTAL, "bob"), lambda: None).start()
        clock.advance(timedelta(days=31).total_seconds())
        current = store.owner(Actor.of(current_portal, "carol"), lambda: None)
        fresh = await current.start()
        newcomer = store.owner(Actor.of(current_portal, "dave"), lambda: None)
        with pytest.raises(OperationsError) as full:
            await newcomer.start()
        async with db.transaction() as session:
            await store.prune(session, current_portal, clock.now())
            rows = [
                await session.scalar(select(func.count()).select_from(table))
                for table in (reference_sources, reference_edges)
            ]
        remaining = await current.status()
        admitted = await newcomer.start()
        return full.value.code, await old.status(), fresh, remaining, admitted, rows

    refused, expired, fresh, remaining, admitted, rows = store_run(
        isolated_operation_storage, scenario, clock
    )
    assert refused == "REFERENCE_INDEX_CAPACITY" and expired is None
    assert remaining.id == fresh.id and remaining.revision == 0
    assert admitted.id != fresh.id and rows == [0, 0]


def test_candidates_are_historical_ordered_and_bounded(isolated_operation_storage):
    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        sources = [source(f"{index:032x}", T) for index in range(1, 12)] + [source(T, T)]
        await owner.commit(run.id, 0, BatchProgress(sources, (1, 12)))
        return await owner.candidates(T, 0), await owner.candidates(T, 10)

    (state, first, more), (_, second, more_after) = store_run(isolated_operation_storage, scenario)
    assert state is not None and more and not more_after
    assert [candidate.source_id for candidate in first] == [f"{index:032x}" for index in range(1, 11)]
    assert [candidate.source_id for candidate in second] == [f"{11:032x}"]


def test_refresh_replaces_edges_and_counts_without_advancing_the_walk(isolated_operation_storage):
    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        original, _ = await owner.commit(
            run.id, 0, BatchProgress([source(A, T, state="limited"), source(B, T, C)], (100, 2), True)
        )
        assert await owner.indexed_created(run.id, 1, A) == 100
        refreshed = await owner.replace_source(run.id, 1, source(A, C))
        old = (await owner.candidates(T, 0))[1]
        new = (await owner.candidates(C, 0))[1]
        with pytest.raises(OperationsError) as replay:
            await owner.replace_source(run.id, 1, source(A, T))
        return original, refreshed, old, new, replay.value.code

    original, refreshed, old, new, replay = store_run(isolated_operation_storage, scenario)
    assert (refreshed.revision, refreshed.public.edges) == (2, 3)
    assert (refreshed.public.sources.parsed, refreshed.public.sources.limited) == (2, 0)
    assert (refreshed.cursor_created_ms, refreshed.cursor_offset, refreshed.public.pages_completed) == (
        original.cursor_created_ms,
        original.cursor_offset,
        original.public.pages_completed,
    )
    assert refreshed.public.finished_at == original.public.finished_at
    assert [candidate.source_id for candidate in old] == [B]
    assert [candidate.source_id for candidate in new] == [A, B]
    assert replay == "REFERENCE_INDEX_CHANGED"


def test_refresh_limit_and_revoked_commit_preserve_saved_references(isolated_operation_storage, monkeypatch):
    monkeypatch.setattr(reverse_store, "MAX_EDGES", 2)

    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        await owner.commit(run.id, 0, BatchProgress([source(A, T)], (100, 1)))
        with pytest.raises(OperationsError) as capped:
            await owner.replace_source(run.id, 1, source(A, T, B, C))
        calls = []

        def revoked():
            calls.append(1)
            if len(calls) == 3:
                # Last check after the replacement SQL, immediately before commit.
                raise PortalAuthenticationError()

        with pytest.raises(PortalAuthenticationError):
            await store.owner(ALICE, revoked).replace_source(run.id, 1, source(A, C))
        return capped.value.code, await owner.status(), (await owner.candidates(T, 0))[1], calls

    capped, state, candidates, calls = store_run(isolated_operation_storage, scenario)
    assert capped == "REFERENCE_REFRESH_LIMIT" and len(calls) == 3
    assert state.revision == 1 and state.public.edges == 1
    assert [candidate.source_id for candidate in candidates] == [A]


def test_reference_bound_holds_inside_one_wide_object_with_typed_evidence():
    extractor = ReferenceExtractor(PORTAL)
    wide = {key: f"{index + 1:032x}" for index, key in enumerate(sorted(ITEM_KEYS))}
    wide |= {
        variant: f"https://example.test/server/rest/services/S{index}/FeatureServer"
        for index, variant in enumerate(("url", "URL", "Url", "uRL"))
    }
    wide["token"] = T  # A sensitive key is never read as a reference, even below the bound.
    narrow = [{"itemId": f"{1000 + index:032x}"} for index in range(195)]
    # The wide object is popped last, when 195 references already exist; it alone holds 13.
    extraction = extractor.inspect([wide, *narrow])
    assert len(extraction.references) == 200 and extraction.limited
    assert "Configuration extraction reached its size limit." in extraction.notes
    assert all(reference.target != T for reference in extraction.references)
    assert extractor.extract([wide, *narrow]) == (extraction.references, extraction.notes)
    # Below the bound the same wide object is read completely, with its paths.
    small = extractor.inspect(wide)
    assert len(small.references) == 13 and not small.limited
    assert {reference.path for reference in small.references} >= {"$.itemId", "$.URL"}


def test_reference_bound_boundary_is_exact():
    extractor = ReferenceExtractor(PORTAL)
    exact = extractor.inspect([{"itemId": f"{index + 1:032x}"} for index in range(200)])
    over = extractor.inspect([{"itemId": f"{index + 1:032x}"} for index in range(201)])
    assert (len(exact.references), exact.limited, exact.notes) == (200, False, [])
    assert (len(over.references), over.limited) == (200, True)
    with_metadata = extractor.inspect(
        [{"itemId": f"{index + 1:032x}"} for index in range(200)],
        "https://example.test/server/rest/services/S/FeatureServer",
    )
    assert len(with_metadata.references) == 200 and with_metadata.limited


def portal_item(identifier: str) -> PortalItem:
    return PortalItem(
        id=identifier,
        title="Synthetic",
        item_type="Web Map",
        owner="o",
        sharing="org",
        portal_item_url=f"{PORTAL}/home/item.html?id={identifier}",
    )


class FakeContent:
    scope = "Synthetic scope"

    def __init__(self, hold: tuple[str, ...] = ()):
        self.calls: list[str] = []
        self._hold = hold

    async def item(self, item_id: str) -> PortalItem:
        self.calls.append(f"item:{item_id}")
        return portal_item(item_id)

    async def source(self, item_id: str) -> SourceConfiguration:
        self.calls.append(f"source:{item_id}")
        if item_id in self._hold:
            await asyncio.Event().wait()
        reference = Reference(kind="item", target=T, path="$.layers[0].itemId")
        return SourceConfiguration(portal_item(item_id), [reference], "parsed", [], False)


class FakeOwner:
    def __init__(self, candidates: tuple[str, ...] = ()):
        self.calls: list[str] = []
        now = datetime(2026, 10, 22, tzinfo=UTC)
        self._candidates = [Candidate(identifier, now) for identifier in candidates]
        self._state = SimpleNamespace(
            id="1" * 32,
            public=ReverseIndexRun(
                run_id="1" * 32,
                revision=1,
                status="walking",
                blocked_reason=None,
                tie_uncertain=False,
                pages_completed=1,
                sources=ReverseSourceCounts(parsed=2, limited=0, unsupported=0, unreadable=0),
                edges=2,
                started_at=now,
                updated_at=now,
                finished_at=None,
            ),
        )

    async def admit(self, run_id, revision):
        self.calls.append("admit")
        return SimpleNamespace(cursor_created_ms=0, cursor_offset=0)

    async def stored(self, run_id, source_ids):
        self.calls.append("stored")
        return set()

    async def commit(self, run_id, revision, progress):
        self.calls.append("commit")
        raise AssertionError("No progress may be committed after a refused admission.")

    async def candidates(self, target_id, start):
        self.calls.append("candidates")
        return self._state, list(self._candidates), False


class FakeSearch:
    def __init__(self):
        self.calls = 0

    async def search(self, *arguments, **options):
        self.calls += 1
        return {"results": [], "total": 0, "nextStart": -1}


def test_waiting_for_the_shared_traversal_slot_counts_against_each_deadline():
    async def run():
        gate = asyncio.Semaphore(1)
        await gate.acquire()  # Another inspection holds the only slot.
        owner, search, content = FakeOwner((A,)), FakeSearch(), FakeContent()
        indexer = ReverseIndexer(search, content, owner, gate)
        indexer.BATCH_SECONDS = 0.05
        with pytest.raises(SharingError) as batch:
            await indexer.advance("1" * 32, 1)
        lookup = ReverseLookup(content, owner, gate)
        lookup.LOOKUP_SECONDS = 0.05
        with pytest.raises(SharingError) as looked:
            await lookup.lookup(T, 0)
        refresh = ReverseSourceRefresher(content, owner, gate)
        refresh.OBSERVE_SECONDS = 0.05
        with pytest.raises(SharingError) as refreshed:
            await refresh.refresh("1" * 32, 1, A)
        return batch.value, looked.value, refreshed.value, owner.calls, search.calls, content.calls

    batch, looked, refreshed, owner_calls, searches, content_calls = asyncio.run(run())
    # Intentional own-budget wire reason change; statuses and no-read/no-commit facts stay exact.
    assert (batch.code, batch.status, looked.code, looked.status) == (
        "REFERENCE_OBSERVATION_TIMEOUT",
        504,
        "REFERENCE_OBSERVATION_TIMEOUT",
        504,
    )
    assert (refreshed.code, refreshed.status) == ("REFERENCE_OBSERVATION_TIMEOUT", 504)
    # Nothing native or private was read while admission waited, and nothing was committed.
    assert owner_calls == ["admit", "admit"] and searches == 0 and content_calls == []


def test_lookup_deadline_withholds_unfinished_sources_after_listing():
    async def run():
        owner, content = FakeOwner((A, B)), FakeContent(hold=(B,))
        lookup = ReverseLookup(content, owner, asyncio.Semaphore(2))
        lookup.LOOKUP_SECONDS = 0.2
        return await lookup.lookup(T, 0), owner.calls

    report, calls = asyncio.run(run())
    assert calls == ["candidates"] and report.partial and report.withheld
    assert [(match.source.id, match.state) for match in report.matches] == [(A, "confirmed_now")]


def test_missing_admission_gate_refuses_writes_and_retention_deletes_nothing(isolated_operation_storage):
    clock = ManualClock()

    async def scenario(db, store):
        owner = store.owner(ALICE, lambda: None)
        run = await owner.start()
        async with db.transaction() as session:
            await session.execute(delete(admission_gates).where(admission_gates.c.name == "references"))
        refusals = []
        for attempt in (
            owner.commit(run.id, 0, BatchProgress([source(A, T)], (1, 1))),
            owner.rebuild(run.id, 0),
            owner.delete(run.id, 0),
            owner.replace_source(run.id, 0, source(A, T)),  # A refresh write is gated the same way.
            store.owner(Actor.of(PORTAL, "bob"), lambda: None).start(),
        ):
            with pytest.raises(OperationsError) as error:
                await attempt
            refusals.append((error.value.status, error.value.code))
        clock.advance(timedelta(days=40).total_seconds())
        async with db.transaction() as session:
            await store.prune(session, ALICE.portal, clock.now())
        return refusals, await owner.status()

    refusals, status = store_run(isolated_operation_storage, scenario, clock)
    assert refusals == [(503, "REFERENCE_INDEX_STORAGE")] * 5
    assert status is not None and (status.revision, status.public.sources.parsed) == (0, 0)
