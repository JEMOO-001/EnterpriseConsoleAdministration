"""Reverse-reference routes through the real application, SessionStore, traces and migrated SQLite.
Only outbound Portal HTTP is synthetic."""

import asyncio
import json
import re
import sqlite3
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.content.service import ContentService
from app.dependencies import reverse_index
from app.dependencies.reverse_index import ReverseIndexer
from app.dependencies.reverse_lookup import ReverseLookup
from app.dependencies.reverse_refresh import ReverseSourceRefresher
from app.operations.catalog import GUIDANCE, ErrorClass
from tests.operations_support import (
    FakePortal,
    browser,
    console,
    csrf,
    mutation,
    ok,
    persisted_text,
    post,
    route_outbound,
    sign_in,
    sign_out,
    table,
)

LAYER = "f" * 32
MAPS = [f"{index:032x}" for index in range(1, 5)]
SEARCH = "sharing/rest/search"


class IndexPortal(FakePortal):
    """Synthetic Portal search ordered by creation time, with per-item configuration."""

    def __init__(self):
        super().__init__()
        self.items = {
            LAYER: {
                "id": LAYER,
                "title": "Private layer",
                "type": "Feature Service",
                "owner": "o",
                "access": "org",
                "created": 5,
                "url": "https://example.test/server/rest/services/S/FeatureServer",
            },
        }
        self.configs: dict[str, object] = {}
        for index, identifier in enumerate(MAPS):
            self.add(
                identifier, 10 + index, {"operationalLayers": [{"itemId": LAYER, "title": "secret-path-key"}]}
            )

    def add(self, identifier, created, config, item_type="Web Map"):
        self.items[identifier] = {
            "id": identifier,
            "title": f"Map title {identifier[-1]}",
            "type": item_type,
            "owner": "o",
            "access": "org",
            "created": created,
            "modified": created,
        }
        self.configs[identifier] = config

    def default(self, request: httpx.Request) -> httpx.Response:
        path = self.path(request).removeprefix("sharing/rest/")
        if path == "search":
            return ok(self.page(request))
        if path.startswith("content/items/") and path.endswith("/data"):
            identifier = path.split("/")[2]
            if identifier in self.items and identifier in self.configs:
                return ok(self.configs[identifier])
        return super().default(request)

    def page(self, request: httpx.Request) -> dict:
        query = parse_qs(urlsplit(str(request.url)).query)
        assert query["sortField"] == ["created"] and query["sortOrder"] == ["asc"]
        lower = int(re.search(r"created:\[(\d+) TO", query["q"][0]).group(1))
        start, num = int(query["start"][0]), int(query["num"][0])
        matched = sorted(
            (item for item in self.items.values() if item["created"] >= lower),
            key=lambda item: (item["created"], item["id"]),
        )
        results = matched[start - 1 : start - 1 + num]
        more = start - 1 + num < len(matched)
        return {"results": results, "total": len(matched), "nextStart": start + num if more else -1}


@pytest.fixture
def portal(monkeypatch) -> IndexPortal:
    fake = IndexPortal()
    route_outbound(monkeypatch, fake)
    return fake


async def status(client) -> dict:
    response = await client.get("/api/references/index")
    assert response.status_code == 200, response.text
    return response.json()


async def start(client) -> dict:
    response = await post(client, "/api/references/index/start", {})
    assert response.status_code == 201, response.text
    return response.json()["run"]


def bound(run: dict) -> dict:
    return {"run_id": run["run_id"], "revision": run["revision"]}


async def batch(client, run: dict) -> httpx.Response:
    return await post(client, "/api/references/index/batch", bound(run))


async def lookup(client, item=LAYER, start=0) -> httpx.Response:
    return await client.get(f"/api/references/{item}?start={start}")


def test_explicit_batches_build_a_reusable_index_and_lookup_rereads_current_configuration(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            empty = await status(client)
            assert empty["run"] is None and len(portal.calls) == before  # Status makes no native request.
            run = await start(client)
            assert len(portal.calls) == before  # Start is storage-only.
            first = await batch(client, run)
            assert first.status_code == 200, first.text
            body = first.json()
            portal.configs[MAPS[1]] = {"operationalLayers": []}  # Edited after indexing.
            # Configuration unreadable now: ArcGIS reports an error inside an HTTP 200 body.
            portal.overrides[f"sharing/rest/content/items/{MAPS[2]}/data"] = lambda request: ok(
                {"error": {"code": 500}}
            )
            del portal.items[MAPS[3]]  # No longer visible.
            report = await lookup(client)
            assert report.status_code == 200, report.text
            again = await batch(client, body["run"])
            return body, report.json(), again.json()

    body, report, again = asyncio.run(run())
    assert body["outcome"] == "finished" and body["run"]["status"] == "walk_finished"
    assert body["run"]["sources"] == {"parsed": 4, "limited": 0, "unsupported": 0, "unreadable": 0}
    assert body["run"]["edges"] == 4 and body["run"]["revision"] == 1
    assert report["target"]["id"] == LAYER and report["run_id"] == body["run"]["run_id"]
    states = {match["source"]["id"]: (match["state"], match["paths"]) for match in report["matches"]}
    assert states == {
        MAPS[0]: ("confirmed_now", ["$.operationalLayers[0].itemId"]),
        MAPS[1]: ("not_observed_now", []),
        MAPS[2]: ("unknown_now", []),
    }
    assert report["withheld"] is True and report["partial"] is False and report["next_start"] is None
    assert MAPS[3] not in str(report)  # A hidden source is withheld entirely, even its ID.
    assert any("safe to delete" in note for note in report["limitations"])
    # Continue after a finished walk only looks for newly created items.
    assert again["outcome"] == "finished" and again["run"]["sources"]["parsed"] == 4
    stored = persisted_text(isolated_operation_storage)
    for private in (
        "Map title",
        "Private layer",
        "operationalLayers",
        "secret-path-key",
        "synthetic-token",
        "type:",
        "FeatureServer",
        "example.test/server",
    ):
        assert private not in stored, private
    operations = {row[0] for row in table(isolated_operation_storage, "SELECT operation FROM traces")}
    assert {"references.index_batch", "references.lookup"} <= operations


def test_target_not_visible_now_is_refused_without_index_counts(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            await batch(client, run)
            del portal.items[LAYER]
            return await lookup(client)

    response = asyncio.run(run())
    assert response.status_code == 404
    assert set(response.json()) == {"detail", "code"} and MAPS[0] not in response.text


def test_lookup_without_an_index_reports_no_candidates_and_validates_pages(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            report = await lookup(client)
            odd = await lookup(client, start=5)
            extra = await client.get(f"/api/references/{LAYER}?start=0&start=10")
            unknown = await client.get(f"/api/references/{LAYER}?cursor=1")
            return report.json(), odd.status_code, extra.status_code, unknown.status_code

    report, odd, extra, unknown = asyncio.run(run())
    assert (report["run_id"], report["index"], report["matches"], report["withheld"]) == (
        None,
        None,
        [],
        False,
    )
    assert (odd, extra, unknown) == (422, 422, 422)


def test_changes_need_csrf_origin_and_strict_bodies(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            token = await csrf(client)
            refusals = [
                (
                    await client.post("/api/references/index/start", json={}, headers=mutation(None))
                ).status_code,
                (
                    await client.post(
                        "/api/references/index/start", json={}, headers=mutation(token, "http://evil.test")
                    )
                ).status_code,
                (await post(client, "/api/references/index/start", {"actor": "bob"})).status_code,
            ]
            run = await start(client)
            invalid = [
                (await post(client, "/api/references/index/batch", {**bound(run), "cursor": 5})).status_code,
                (
                    await post(
                        client, "/api/references/index/batch", {"run_id": run["run_id"], "revision": "0"}
                    )
                ).status_code,
                (
                    await post(
                        client, "/api/references/index/rebuild", {"run_id": run["run_id"], "revision": 0}
                    )
                ).status_code,
                (
                    await post(
                        client,
                        "/api/references/index/delete",
                        {"run_id": run["run_id"], "revision": 0, "confirm": False},
                    )
                ).status_code,
            ]
            searches = len(portal.sent(SEARCH))
            return refusals, invalid, searches, await status(client)

    refusals, invalid, searches, current = asyncio.run(run())
    assert refusals[0] == 403 and refusals[1] == 403 and refusals[2] == 422
    assert invalid == [422, 422, 422, 422] and searches == 0
    assert current["run"]["revision"] == 0


def test_stale_revisions_are_never_replayed_and_destructive_actions_bind_the_current_run(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            first = (await batch(client, run)).json()["run"]
            calls = len(portal.calls)
            replay = await batch(client, run)  # A lost response must not be resent as a new batch.
            assert len(portal.calls) == calls
            stale_delete = await post(client, "/api/references/index/delete", {**bound(run), "confirm": True})
            rebuilt = await post(client, "/api/references/index/rebuild", {**bound(first), "confirm": True})
            fresh = rebuilt.json()["run"]
            deleted = await post(
                client,
                "/api/references/index/delete",
                {"run_id": fresh["run_id"], "revision": 0, "confirm": True},
            )
            return replay, stale_delete, fresh, first, deleted.json(), await status(client)

    replay, stale_delete, fresh, first, deleted, current = asyncio.run(run())
    assert replay.status_code == 409 and replay.json()["code"] == "REFERENCE_INDEX_CHANGED"
    assert stale_delete.status_code == 409
    assert fresh["run_id"] != first["run_id"] and fresh["revision"] == 0 and fresh["sources"]["parsed"] == 0
    assert deleted["run"] is None and current["run"] is None


def test_case_sensitive_operators_have_separate_indexes(portal):
    async def run():
        async with console() as app, browser(app) as lower, browser(app) as upper:
            await sign_in(lower, "alice")
            await sign_in(upper, "Alice")
            mine = await start(lower)
            foreign = await batch(upper, mine)
            theirs = await status(upper)
            their_lookup = (await lookup(upper)).json()
            return foreign, theirs, their_lookup

    foreign, theirs, their_lookup = asyncio.run(run())
    assert foreign.status_code == 409 and theirs["run"] is None and their_lookup["run_id"] is None


def test_sign_out_during_a_batch_saves_nothing_and_restart_needs_a_fresh_sign_in(portal):
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(request):
        entered.set()
        await release.wait()
        return portal.default(request)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            portal.overrides[f"sharing/rest/content/items/{MAPS[0]}/data"] = held
            pending = asyncio.create_task(batch(client, run))
            await entered.wait()
            await sign_out(client)
            release.set()
            ended = await pending
            portal.overrides.clear()
        async with console() as app, browser(app) as client:
            anonymous = await client.get("/api/references/index")
            await sign_in(client)
            resumed = await status(client)
            continued = await batch(client, resumed["run"])
        return run, ended, anonymous, resumed, continued.json()

    run, ended, anonymous, resumed, continued = asyncio.run(run())
    assert ended.status_code == 401
    assert anonymous.status_code in (401, 403)
    assert resumed["run"]["run_id"] == run["run_id"] and resumed["run"]["revision"] == 0
    assert continued["run"]["sources"]["parsed"] == 4


def test_status_reads_do_not_extend_session_activity(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            records = app.state.auth_service._store._records
            record = next(record for record in records.values() if record.state == "authenticated")
            seen = record.last_seen
            await asyncio.sleep(0.02)
            await status(client)
            return seen, record.last_seen

    seen, after = asyncio.run(run())
    assert seen == after


def test_equal_time_pages_hold_cursor_offsets_and_tie_limit_blocks(
    portal, monkeypatch, isolated_operation_storage
):
    monkeypatch.setattr(reverse_index, "PAGE_SIZE", 2)
    portal.items = (
        {LAYER: portal.items[LAYER]}
        | {identifier: portal.items[identifier] | {"created": 10} for identifier in MAPS[:3]}
        | {MAPS[3]: portal.items[MAPS[3]] | {"created": 20}}
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            outcomes = []
            for _ in range(4):
                body = (await batch(client, run)).json()
                outcomes.append(body["outcome"])
                run = body["run"]
            # A same-millisecond bucket beyond the native retrievable window cannot be paged past.
            connection = sqlite3.connect(isolated_operation_storage)
            connection.execute(
                "UPDATE reference_runs SET cursor_offset = 9999 WHERE id = ?", (run["run_id"],)
            )
            connection.commit()
            connection.close()
            searches = len(portal.sent(SEARCH))
            blocked = (await batch(client, run)).json()
            return outcomes, run, blocked, searches, len(portal.sent(SEARCH))

    outcomes, run, blocked, before, after = asyncio.run(run())
    # Feature Service at 5 is skipped by exact type; equal-time maps are each indexed once.
    assert outcomes == ["advanced", "advanced", "finished", "finished"]
    assert run["sources"]["parsed"] == 4 and run["tie_uncertain"] is True
    assert (
        blocked["outcome"] == "blocked"
        and blocked["run"]["blocked_reason"] == "tie_limit"
        and before == after
    )


def test_invalid_pages_refuse_without_advancing(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            portal.overrides[SEARCH] = lambda request: ok(
                {"results": [{"id": MAPS[0], "type": "Web Map"}], "total": 1, "nextStart": -1}
            )
            refused = await batch(client, run)
            return refused, await status(client)

    refused, current = asyncio.run(run())
    assert refused.status_code == 502 and "did not advance" in refused.json()["detail"]
    assert current["run"]["revision"] == 0 and current["run"]["pages_completed"] == 0


def test_partial_pages_commit_progress_with_the_cursor_held(portal, monkeypatch):
    monkeypatch.setattr(ReverseIndexer, "BATCH_SECONDS", 0.5)
    stalled = asyncio.Event()

    async def slow(request):
        await stalled.wait()
        return portal.default(request)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            portal.overrides[f"sharing/rest/content/items/{MAPS[3]}/data"] = slow
            partial = (await batch(client, run)).json()
            portal.overrides.clear()
            reads = len(portal.calls)
            finished = (await batch(client, partial["run"])).json()
            # The retried page skips sources already stored: one search, one item and one data read.
            return partial, finished, len(portal.calls) - reads

    partial, finished, reads = asyncio.run(run())
    assert partial["outcome"] == "page_partial" and partial["run"]["pages_completed"] == 0
    assert partial["run"]["sources"]["parsed"] == 3
    assert finished["outcome"] == "finished" and finished["run"]["sources"]["parsed"] == 4 and reads == 3


def test_transient_configuration_read_failures_hold_the_page_for_retry(portal):
    def timed_out(request):
        raise httpx.ReadTimeout("synthetic timeout", request=request)

    def rejected(request):
        return ok({"error": {"code": 500}})

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            portal.overrides[f"sharing/rest/content/items/{MAPS[0]}/data"] = timed_out
            portal.overrides[f"sharing/rest/content/items/{MAPS[1]}/data"] = rejected
            held = (await batch(client, run)).json()
            portal.overrides.clear()
            retried = (await batch(client, held["run"])).json()
            return held, retried

    held, retried = asyncio.run(run())
    # The timed-out configuration read is not stored; a non-transient ArcGIS error is unreadable.
    assert held["outcome"] == "page_partial" and held["run"]["pages_completed"] == 0
    assert held["run"]["sources"] == {"parsed": 2, "limited": 0, "unsupported": 0, "unreadable": 1}
    assert retried["outcome"] == "finished"
    assert retried["run"]["sources"] == {"parsed": 3, "limited": 0, "unsupported": 0, "unreadable": 1}


def test_lookup_timeout_withholds_unread_sources(portal, monkeypatch):
    monkeypatch.setattr(ReverseLookup, "LOOKUP_SECONDS", 0.5)
    stalled = asyncio.Event()

    async def slow(request):
        await stalled.wait()
        return portal.default(request)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            await batch(client, run)
            portal.overrides[f"sharing/rest/content/items/{MAPS[0]}"] = slow
            return (await lookup(client)).json()

    report = asyncio.run(run())
    assert report["partial"] is True and report["withheld"] is True
    assert MAPS[0] not in str(report["matches"]) and len(report["matches"]) == 3


def owned_failed_trace(path, operation: str, actor: str = "alice") -> tuple[str, list[tuple]]:
    """The one failed trace of an operation owned by the signed-in actor: its persisted class and
    its native steps (template, target, status, HTTP status and fixed class)."""
    connection = sqlite3.connect(path)
    try:
        rows = connection.execute(
            "SELECT id, error_class FROM traces WHERE operation = ? AND actor_key = ? AND status = 'failed'",
            (operation, actor),
        ).fetchall()
        assert len(rows) == 1, rows
        trace_id, error_class = rows[0]
        steps = connection.execute(
            "SELECT endpoint, target, status, http_status, error_class FROM trace_steps "
            "WHERE trace_id = ? ORDER BY number",
            (trace_id,),
        ).fetchall()
    finally:
        connection.close()
    return error_class, steps


# The operations' own observation budget refusal: a closed reason distinct from a native timeout.
OWN_BUDGET = "REFERENCE_OBSERVATION_TIMEOUT"


def test_real_lookup_deadline_before_selection_keeps_its_timeout_response(
    portal, monkeypatch, isolated_operation_storage
):
    monkeypatch.setattr(ReverseLookup, "LOOKUP_SECONDS", 0.05)
    stalled = asyncio.Event()

    async def slow(request):
        await stalled.wait()
        return portal.default(request)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = (await batch(client, await start(client))).json()["run"]
            portal.overrides[f"sharing/rest/content/items/{LAYER}"] = slow
            before = len(portal.calls)
            response = await lookup(client)
            calls = portal.calls[before:]
            return response, calls, saved, (await status(client))["run"]

    response, calls, saved, current = asyncio.run(run())
    assert response.status_code == 504
    # The persisted operation class names the lookup's own budget, not a network failure; the one
    # target read was started and then cancelled by that budget, with no HTTP status recorded.
    error_class, steps = owned_failed_trace(isolated_operation_storage, "references.lookup")
    assert error_class == "TIMEOUT"
    assert steps == [("sharing/rest/content/items/{itemId}", LAYER, "cancelled", None, "CANCELLED")]
    # Intentional wire change: the own-budget refusal now has its own closed reason code.
    assert response.json()["code"] == OWN_BUDGET
    assert len(calls) == 1 and portal.path(calls[0]) == f"sharing/rest/content/items/{LAYER}"
    assert saved == current


@pytest.mark.parametrize("phase", ["target", "source"])
def test_lookup_does_not_relabel_an_unrelated_timeout_as_its_observation_deadline(
    portal, isolated_operation_storage, phase
):
    async def unrelated(request):
        raise TimeoutError("synthetic unrelated lookup failure")

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = (await batch(client, await start(client))).json()["run"]
            path = f"sharing/rest/content/items/{LAYER if phase == 'target' else MAPS[0]}"
            if phase == "source":
                path += "/data"
            portal.overrides[path] = unrelated
            with pytest.raises(TimeoutError, match="synthetic unrelated lookup"):
                await lookup(client)
            assert (await status(client))["run"] == saved

    asyncio.run(run())
    assert "synthetic unrelated lookup failure" not in persisted_text(isolated_operation_storage)


UNRELATED = "synthetic unrelated reverse failure"


async def unrelated_timeout(request):
    # A bare TimeoutError that is not the operation's own observation deadline.
    raise TimeoutError(UNRELATED)


@pytest.mark.parametrize(
    ("operation", "path"),
    [
        pytest.param("batch", SEARCH, id="batch-search"),
        pytest.param("refresh", f"sharing/rest/content/items/{MAPS[0]}", id="refresh-metadata"),
        pytest.param("refresh", f"sharing/rest/content/items/{MAPS[0]}/data", id="refresh-data"),
    ],
)
def test_batch_and_refresh_do_not_relabel_an_unrelated_timeout_as_their_deadline(
    portal, isolated_operation_storage, operation, path
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = (await batch(client, await start(client))).json()["run"]
            portal.overrides[path] = unrelated_timeout
            # Not a 504 "time budget ended" answer: the unexpected failure propagates unchanged.
            with pytest.raises(TimeoutError, match=UNRELATED):
                await (batch(client, saved) if operation == "batch" else refresh(client, saved))
            portal.overrides.clear()
            assert (await status(client))["run"] == saved

    asyncio.run(run())
    assert UNRELATED not in persisted_text(isolated_operation_storage)


def test_batch_never_commits_observed_sources_after_an_unrelated_timeout(
    portal, monkeypatch, isolated_operation_storage
):
    original = ContentService.source
    observed = asyncio.Event()

    async def observing(self, item_id):
        # The real metadata and configuration reads; signal once one source is fully observed.
        result = await original(self, item_id)
        if item_id == MAPS[0]:
            observed.set()
        return result

    async def failing_after_observation(request):
        await observed.wait()
        raise TimeoutError(UNRELATED)

    monkeypatch.setattr(ContentService, "source", observing)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            started = await start(client)
            portal.overrides[f"sharing/rest/content/items/{MAPS[1]}/data"] = failing_after_observation
            # Not a committed page_partial: the batch's own deadline never fired.
            with pytest.raises(TimeoutError, match=UNRELATED):
                await batch(client, started)
            portal.overrides.clear()
            return observed.is_set(), started, (await status(client))["run"]

    was_observed, started, current = asyncio.run(run())
    assert was_observed  # At least one source was fully observed before the failure.
    # Run, cursor, revision, counts and retention timestamp are exactly the started run.
    assert current == started
    assert table(isolated_operation_storage, "SELECT COUNT(*) FROM reference_sources") == [(0,)]
    assert table(isolated_operation_storage, "SELECT COUNT(*) FROM reference_edges") == [(0,)]
    assert UNRELATED not in persisted_text(isolated_operation_storage)


@pytest.mark.parametrize(
    ("operation", "path"),
    [
        pytest.param("batch", SEARCH, id="batch-before-page-selection"),
        pytest.param("refresh", f"sharing/rest/content/items/{MAPS[0]}", id="refresh-metadata"),
    ],
)
def test_genuine_batch_and_refresh_deadlines_keep_their_timeout_response(
    portal, monkeypatch, isolated_operation_storage, operation, path
):
    stalled = asyncio.Event()

    async def slow(request):
        await stalled.wait()
        return portal.default(request)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            # Build the complete saved index under the ordinary budgets first.
            indexed = (await batch(client, await start(client))).json()
            saved = indexed["run"]
            assert indexed["outcome"] == "finished" and saved["status"] == "walk_finished"
            assert saved["sources"] == {"parsed": 4, "limited": 0, "unsupported": 0, "unreadable": 0}
            assert saved["edges"] == 4 and saved["revision"] == 1
            # Only now shorten the deadline of the operation under test and block its read.
            if operation == "batch":
                monkeypatch.setattr(ReverseIndexer, "BATCH_SECONDS", 0.05)
            else:
                monkeypatch.setattr(ReverseSourceRefresher, "OBSERVE_SECONDS", 0.05)
            portal.overrides[path] = slow
            before = len(portal.calls)
            response = await (batch(client, saved) if operation == "batch" else refresh(client, saved))
            calls = portal.calls[before:]
            portal.overrides.clear()
            return response, calls, saved, (await status(client))["run"]

    response, calls, saved, current = asyncio.run(run())
    assert response.status_code == 504
    # The persisted operation class names the operation's own budget, not a network failure; the
    # one blocked read was started and then cancelled by that budget, with no HTTP status.
    error_class, steps = owned_failed_trace(
        isolated_operation_storage,
        "references.index_batch" if operation == "batch" else "references.refresh",
    )
    assert error_class == "TIMEOUT"
    blocked = (
        ("sharing/rest/search", None)
        if operation == "batch"
        else (
            "sharing/rest/content/items/{itemId}",
            MAPS[0],
        )
    )
    assert steps == [(*blocked, "cancelled", None, "CANCELLED")]
    # Intentional wire change: the own-budget refusal now has its own closed reason code.
    assert response.json()["code"] == OWN_BUDGET
    # Exactly the one blocked native read; no follow-on read or replay.
    assert [portal.path(call) for call in calls] == [path]
    assert current == saved


def test_native_metadata_read_timeout_stays_a_network_failure(portal, isolated_operation_storage):
    def timed_out(request):
        raise httpx.ReadTimeout("synthetic native timeout", request=request)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            saved = (await batch(client, await start(client))).json()["run"]
            portal.overrides[f"sharing/rest/content/items/{MAPS[0]}"] = timed_out
            response = await refresh(client, saved)
            portal.overrides.clear()
            return response, saved, (await status(client))["run"]

    response, saved, current = asyncio.run(run())
    # A genuine native timeout keeps the native TIMEOUT reason and is classified as NETWORK.
    assert response.status_code == 504 and response.json()["code"] == "TIMEOUT"
    error_class, steps = owned_failed_trace(isolated_operation_storage, "references.refresh")
    assert error_class == "NETWORK"
    assert steps == [("sharing/rest/content/items/{itemId}", MAPS[0], "failed", None, "NETWORK")]
    assert current == saved
    assert "synthetic native timeout" not in persisted_text(isolated_operation_storage)


def test_unrelated_refresh_timeout_is_a_safe_internal_failure_in_its_trace(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app:
            # Return the application's own safe 500 instead of re-raising the server exception.
            transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
            async with httpx.AsyncClient(
                transport=transport, base_url="http://127.0.0.1", headers={"X-Console-Request": "1"}
            ) as client:
                await sign_in(client)
                saved = (await batch(client, await start(client))).json()["run"]
                portal.overrides[f"sharing/rest/content/items/{MAPS[0]}"] = unrelated_timeout
                response = await refresh(client, saved)
                portal.overrides.clear()
                return response, saved, (await status(client))["run"]

    response, saved, current = asyncio.run(run())
    assert response.status_code == 500 and UNRELATED not in response.text
    error_class, steps = owned_failed_trace(isolated_operation_storage, "references.refresh")
    assert error_class == "CONSOLE_INTERNAL"
    assert steps == [("sharing/rest/content/items/{itemId}", MAPS[0], "failed", None, "CONSOLE_INTERNAL")]
    assert current == saved
    assert UNRELATED not in persisted_text(isolated_operation_storage)


def test_lookup_pages_ten_sources_at_a_time(portal):
    for index in range(5, 13):
        portal.add(f"{index:032x}", 20 + index, {"layers": [{"itemId": LAYER}]})

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            run = await start(client)
            await batch(client, run)
            first = (await lookup(client)).json()
            second = (await lookup(client, start=10)).json()
            return first, second

    first, second = asyncio.run(run())
    assert len(first["matches"]) == 10 and first["next_start"] == 10
    assert len(second["matches"]) == 2 and second["next_start"] is None


async def refresh(client, run: dict, source_id=MAPS[0]) -> httpx.Response:
    return await post(client, "/api/references/index/refresh", {**bound(run), "source_id": source_id})


def test_refresh_finds_edited_references_even_without_a_modified_time_change(portal):
    target = "e" * 32
    portal.add(target, 6, {}, item_type="Feature Service")

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            first = (await batch(client, await start(client))).json()["run"]
            portal.configs[MAPS[0]] = {"layers": [{"itemId": target}]}
            before = len(portal.calls)
            response = await refresh(client, first)
            assert response.status_code == 200, response.text
            assert len(portal.calls) - before == 2  # One current metadata GET and one data GET.
            old = (await lookup(client)).json()
            new = (await lookup(client, item=target)).json()
            return first, response.json(), old, new

    first, updated, old, new = asyncio.run(run())
    assert updated["source_id"] == MAPS[0] and updated["run"]["revision"] == first["revision"] + 1
    assert updated["run"]["pages_completed"] == first["pages_completed"]
    assert updated["run"]["sources"] == first["sources"] and updated["run"]["edges"] == first["edges"]
    assert MAPS[0] not in {match["source"]["id"] for match in old["matches"]}
    assert [(match["source"]["id"], match["state"]) for match in new["matches"]] == [
        (MAPS[0], "confirmed_now")
    ]


def test_refresh_replaces_edges_when_a_map_carries_documented_picture_symbol_resources(portal):
    target = "e" * 32
    portal.add(target, 6, {}, item_type="Feature Service")
    # Documented relative image-resource names of picture marker/fill symbols are not references.
    marker = {"type": "esriPMS", "url": "471E7E31", "contentType": "image/png", "width": 15}
    fill = {"type": "esriPFS", "url": "866880A0", "contentType": "image/png"}

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            first = (await batch(client, await start(client))).json()["run"]
            portal.configs[MAPS[0]] = {
                "operationalLayers": [
                    {
                        "itemId": target,
                        "layerDefinition": {"drawingInfo": {"renderer": {"symbol": marker}}},
                    },
                    {"layerDefinition": {"drawingInfo": {"renderer": {"symbol": fill}}}},
                ]
            }
            before = len(portal.calls)
            response = await refresh(client, first)
            reads = len(portal.calls) - before
            old = (await lookup(client)).json()
            new = (await lookup(client, item=target)).json()
            return first, response, reads, old, new

    first, response, reads, old, new = asyncio.run(run())
    # Not a permanent REFERENCE_SOURCE_INCOMPLETE refusal: the picture resources are irrelevant.
    assert response.status_code == 200, response.text
    assert reads == 2  # One current metadata GET and one data GET.
    updated = response.json()
    assert updated["source_id"] == MAPS[0] and updated["run"]["revision"] == first["revision"] + 1
    assert updated["run"]["sources"] == first["sources"] and updated["run"]["edges"] == first["edges"]
    assert MAPS[0] not in {match["source"]["id"] for match in old["matches"]}
    assert [(match["source"]["id"], match["state"]) for match in new["matches"]] == [
        (MAPS[0], "confirmed_now")
    ]


def refresh_traces(path, error_class: str) -> list[tuple]:
    """Recorded refresh traces of one class: status, fixed summary and native step counts."""
    return table(
        path,
        "SELECT status, summary, step_count, failed_steps FROM traces "
        f"WHERE operation = 'references.refresh' AND error_class = '{error_class}'",
    )


def refresh_steps(path) -> list[tuple]:
    """Native step evidence of the recorded refresh trace: template, outcome and fixed class only."""
    return table(
        path,
        "SELECT s.number, s.endpoint, s.target, s.status, s.http_status, s.error_class "
        "FROM trace_steps s JOIN traces t ON t.id = s.trace_id "
        "WHERE t.operation = 'references.refresh' ORDER BY s.number",
    )


METADATA_STEP = (1, "sharing/rest/content/items/{itemId}", MAPS[0], "ok", 200, None)


@pytest.mark.parametrize(
    ("configuration", "data_step", "failed_steps"),
    [
        # ok(None) sends an HTTP 200 with an EMPTY body (not JSON null): the native JSON parse fails
        # inside the observed data step, which is recorded as INVALID_RESPONSE.
        pytest.param(
            None,
            (2, "sharing/rest/content/items/{itemId}/data", MAPS[0], "failed", 200, "INVALID_RESPONSE"),
            1,
            id="empty-configuration-body",
        ),
        # A valid body parses natively; only the extractor's reference bound makes it incomplete.
        pytest.param(
            {"layers": [{"itemId": f"{i:032x}"} for i in range(250)]},
            (2, "sharing/rest/content/items/{itemId}/data", MAPS[0], "ok", 200, None),
            0,
            id="truncated-references",
        ),
        *[
            pytest.param(
                configuration,
                (2, "sharing/rest/content/items/{itemId}/data", MAPS[0], "ok", 200, None),
                0,
                id=name,
            )
            for name, configuration in (
                ("malformed-reference-path", {f"invalid-{chr(0xD800)}": {"itemId": LAYER}}),
                ("malformed-item-id", {"itemId": f"invalid-{chr(0xDC00)}"}),
                ("malformed-reference-url", {"url": f"https://uncontacted.test/{chr(0xD800)}/FeatureServer"}),
                (
                    "malformed-portal-base",
                    {"portalUrl": f"https://uncontacted.test/{chr(0xDC00)}", "itemId": LAYER},
                ),
                (
                    "credential-portal-base",
                    {
                        "portalUrl": "https://synthetic-user:synthetic-secret@uncontacted.test/portal",
                        "itemId": LAYER,
                    },
                ),
                (
                    "overlong-portal-base",
                    {"portalUrl": "https://uncontacted.test/" + "p" * 4096, "itemId": LAYER},
                ),
                (
                    "credential-reference-url",
                    {"url": "https://synthetic-user:synthetic-secret@uncontacted.test/S/FeatureServer"},
                ),
                (
                    "overlong-reference-url",
                    {"url": "https://uncontacted.test/" + "p" * 4096 + "/FeatureServer"},
                ),
                ("numeric-reference-url", {"url": 0}),
                ("structured-reference-url", {"url": []}),
            )
        ],
    ],
)
def test_incomplete_refresh_leaves_the_historical_index_unchanged(
    portal, configuration, data_step, failed_steps, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            first = (await batch(client, await start(client))).json()["run"]
            portal.configs[MAPS[0]] = configuration
            if configuration is not None:
                # Escaped native JSON must reach the client, including malformed scalar text.
                raw = json.dumps(configuration, ensure_ascii=True).encode("ascii")
                portal.overrides[f"sharing/rest/content/items/{MAPS[0]}/data"] = lambda request: (
                    httpx.Response(200, content=raw, headers={"Content-Type": "application/json"})
                )
            refused = await refresh(client, first)
            return first, refused, (await status(client))["run"]

    first, refused, saved = asyncio.run(run())
    # Incomplete address evidence cannot replace old edges or advance revision/retention.
    assert saved == first
    # A deterministic refusal before any write is 409, so the browser shows a known refusal.
    assert refused.status_code == 409 and refused.json()["code"] == "REFERENCE_SOURCE_INCOMPLETE"
    assert "synthetic-secret" not in persisted_text(isolated_operation_storage)
    assert "uncontacted.test" not in persisted_text(isolated_operation_storage)
    # The trace names an unverified source, not a Console fault; both Portal reads were made.
    assert refresh_traces(isolated_operation_storage, "SOURCE_UNVERIFIED") == [
        (
            "failed",
            f"Failed (SOURCE_UNVERIFIED). {GUIDANCE[ErrorClass.SOURCE_UNVERIFIED][0]}",
            2,
            failed_steps,
        )
    ]
    assert refresh_steps(isolated_operation_storage) == [METADATA_STEP, data_step]
    assert refresh_traces(isolated_operation_storage, "CONSOLE_INTERNAL") == []


def test_refresh_of_a_source_hidden_now_is_a_known_refusal_without_changes(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            first = (await batch(client, await start(client))).json()["run"]
            del portal.items[MAPS[0]]
            before = len(portal.calls)
            refused = await refresh(client, first)
            return first, refused, len(portal.calls) - before, (await status(client))["run"]

    first, refused, reads, saved = asyncio.run(run())
    assert refused.status_code == 409 and refused.json()["code"] == "REFERENCE_SOURCE_NOT_VISIBLE"
    assert MAPS[0] not in refused.text and reads == 1  # Only the metadata GET; no configuration read.
    assert saved == first
    [(state, summary, steps, failed)] = refresh_traces(isolated_operation_storage, "NOT_VISIBLE")
    # Fixed text only: the hidden source's ID never enters the trace summary.
    assert (state, steps, failed) == ("failed", 1, 1) and summary.startswith("Failed (NOT_VISIBLE). ")
    assert MAPS[0] not in summary
    assert refresh_traces(isolated_operation_storage, "CONSOLE_INTERNAL") == []


def test_refresh_rejects_stale_unknown_foreign_or_unconfirmed_requests_before_portal_reads(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client, browser(app) as other:
            await sign_in(client)
            await sign_in(other, "bob")
            first = await start(client)
            indexed = (await batch(client, first)).json()["run"]
            before = len(portal.calls)
            answers = [
                await refresh(client, first),
                await refresh(client, indexed, LAYER),
                await refresh(other, indexed),
                await client.post(
                    "/api/references/index/refresh",
                    json={**bound(indexed), "source_id": MAPS[0]},
                    headers=mutation(None),
                ),
                await post(client, "/api/references/index/refresh", {**bound(indexed), "source_id": "../x"}),
            ]
            return (
                [answer.status_code for answer in answers],
                answers[1].json()["code"],
                len(portal.calls) - before,
            )

    codes, not_indexed, reads = asyncio.run(run())
    # An unindexed source is a deterministic 409 refusal (previously 404), still before any read.
    assert codes == [409, 409, 409, 403, 422] and reads == 0
    assert not_indexed == "REFERENCE_SOURCE_NOT_INDEXED"
    # Stale, unindexed and foreign saved state are known refusals, each before a native read.
    assert (
        refresh_traces(isolated_operation_storage, "SOURCE_UNVERIFIED")
        == [("failed", f"Failed (SOURCE_UNVERIFIED). {GUIDANCE[ErrorClass.SOURCE_UNVERIFIED][0]}", 0, 0)] * 3
    )
    assert refresh_traces(isolated_operation_storage, "CONSOLE_INTERNAL") == []
