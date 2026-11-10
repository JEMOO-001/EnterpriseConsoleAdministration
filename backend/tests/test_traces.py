"""Operation traces through the real application: signed-in reads record durable, ordered steps
of their actual Portal requests; history is private to the exact verified identity."""

import asyncio
import sqlite3
from types import SimpleNamespace

import httpx
import pytest

from app.operations.catalog import ErrorClass
from app.operations.records import Actor
from app.operations.runtime import operations_runtime
from app.operations.traces import RequestRecorder, TraceService
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import TEXT_LENGTH
from tests.conftest import sqlite_url
from tests.operations_support import (
    COOKIE,
    ITEM,
    MAP,
    PASSWORD,
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    ok,
    persisted_text,
    route_outbound,
    settings,
    sign_in,
    sign_out,
    table,
)

ITEM_PATH = f"sharing/rest/content/items/{MAP}"


@pytest.mark.parametrize("body", [None, [], "private-response-sentinel", 17])
def test_malformed_item_response_records_a_failed_exchange(portal, body):
    portal.overrides[ITEM_PATH] = lambda request: ok(body)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(f"/api/content/{MAP}")
            detail = await client.get(f"/api/traces/{response.headers['x-console-trace-id']}")
            return response, detail.json()

    response, detail = asyncio.run(run())
    assert response.status_code == 502
    assert detail["trace"]["status"] == "failed"
    [step] = detail["steps"]
    assert (step["status"], step["http_status"], step["error_class"]) == ("failed", 200, "INVALID_RESPONSE")
    assert "private-response-sentinel" not in str(detail) + response.text


@pytest.fixture
def portal(monkeypatch) -> FakePortal:
    fake = FakePortal()
    route_outbound(monkeypatch, fake)
    return fake


def step_facts(steps: list[dict]) -> list[tuple]:
    return [
        (
            step["number"],
            step["name"],
            step["status"],
            step["method"],
            step["endpoint"],
            step["target"],
            step["http_status"],
            step["arcgis_code"],
            step["error_class"],
            step["retries"],
        )
        for step in steps
    ]


def test_signed_in_read_records_its_portal_requests_and_returns_the_trace_id(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(f"/api/content/{MAP}")
            trace_id = response.headers["x-console-trace-id"]
            listing = await client.get("/api/traces")
            detail = await client.get(f"/api/traces/{trace_id}")
            again = await client.get("/api/traces")
        return response, trace_id, listing, detail, again

    response, trace_id, listing, detail, again = asyncio.run(run())
    assert response.status_code == 200 and len(trace_id) == 32
    trace = detail.json()["trace"]
    assert (trace["operation"], trace["actor"], trace["status"], trace["step_count"], trace["job_id"]) == (
        "content.detail",
        "alice",
        "succeeded",
        2,
        None,
    )
    # Steps are tracked before their requests may be sent, so the count claims no dispatch.
    assert trace["summary"] == (
        "Console operation completed with 2 tracked request steps; "
        "step counts do not establish dispatch or completion."
    )
    assert trace["duration_ms"] >= 0
    assert step_facts(detail.json()["steps"]) == [
        (
            1,
            "Read item metadata",
            "ok",
            "GET",
            "sharing/rest/content/items/{itemId}",
            MAP,
            200,
            None,
            None,
            0,
        ),
        (
            2,
            "Read item configuration",
            "ok",
            "GET",
            "sharing/rest/content/items/{itemId}/data",
            MAP,
            200,
            None,
            None,
            0,
        ),
    ]
    page = listing.json()
    assert ([row["id"] for row in page["traces"]], page["total"], page["next_start"]) == ([trace_id], 1, -1)
    assert "alice" in page["scope"] and "SQLite" in page["scope"]
    # Reading history is not itself recorded.
    assert again.json()["total"] == 1 and "x-console-trace-id" not in listing.headers


@pytest.mark.parametrize(
    ("code", "status", "operation_class"),
    [(403, 404, "NOT_VISIBLE"), (500, 502, "PORTAL_API_ERROR")],
)
def test_http_200_arcgis_error_is_recorded_as_a_failed_step_with_its_code(
    portal, isolated_operation_storage, code, status, operation_class
):
    upstream = {"error": {"code": code, "message": "private-upstream-text", "details": ["secret-detail"]}}
    portal.overrides[ITEM_PATH] = lambda request: ok(upstream)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get(f"/api/content/{MAP}")
            detail = await client.get(f"/api/traces/{response.headers['x-console-trace-id']}")
        return response, detail.json()

    response, detail = asyncio.run(run())
    assert response.status_code == status
    assert detail["trace"]["status"] == "failed"
    assert detail["trace"]["summary"].startswith(f"Failed ({operation_class}).")
    [step] = detail["steps"]
    assert (step["status"], step["http_status"], step["arcgis_code"], step["error_class"]) == (
        "failed",
        200,
        code,
        "PORTAL_API_ERROR",
    )
    assert step["message"] == f"ArcGIS returned error {code} inside an HTTP 200 response."
    stored = persisted_text(isolated_operation_storage)
    for text in ("private-upstream-text", "secret-detail"):
        assert text not in stored and text not in response.text and text not in str(detail)


def test_records_keep_the_actor_but_never_credentials_subjects_or_search_text(
    portal, isolated_operation_storage
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            session = (await client.get("/api/auth/session")).json()
            cookie = client.cookies[COOKIE]
            await client.get("/api/users", params={"q": "search-sentinel-text"})
            detail = await client.get(
                "/api/users/detail", params={"username": "subject.sentinel@example.org"}
            )
            access = await client.get(f"/api/access/{ITEM}", params={"username": "investigated-sentinel"})
            traces = (await client.get("/api/traces")).json()["traces"]
            steps = [(await client.get(f"/api/traces/{row['id']}")).json()["steps"] for row in traces]
        return session, cookie, detail, access, steps

    session, cookie, detail, access, steps = asyncio.run(run())
    assert detail.status_code == access.status_code == 200
    stored = persisted_text(isolated_operation_storage)
    for secret in (
        PASSWORD,
        "synthetic-token",
        "Bearer",
        "search-sentinel-text",
        "subject.sentinel",
        "investigated-sentinel",
        cookie,
        session["csrf_token"],
        "f=json",
    ):
        assert secret not in stored, secret
    assert "alice" in stored
    user_steps = [step for group in steps for step in group if step["name"] == "Read user profile"]
    assert len(user_steps) == 2
    assert {(step["endpoint"], step["target"]) for step in user_steps} == {
        ("sharing/rest/community/users/{username}", None)
    }


def test_anonymous_reads_and_history_reads_record_nothing(portal, isolated_operation_storage):
    async def run():
        async with console() as app:
            async with browser(app) as anonymous:
                content = await anonymous.get(f"/api/content/{MAP}")
                assert "x-console-trace-id" not in content.headers
            async with browser(app) as client:
                await sign_in(client)
                for path in ("/api/traces", "/api/jobs", "/api/schedules", "/api/system/self-health"):
                    response = await client.get(path)
                    assert response.status_code == 200 and "x-console-trace-id" not in response.headers
                empty = (await client.get("/api/traces")).json()
        return content, empty

    content, empty = asyncio.run(run())
    assert content.status_code == 200
    # Empty history is an ordinary answer, distinct from unavailable storage.
    assert (empty["traces"], empty["total"], empty["next_start"]) == ([], 0, -1)
    assert table(isolated_operation_storage, "SELECT count(*) FROM traces") == [(0,)]


def test_history_is_private_to_the_exact_verified_identity(portal):
    async def run():
        async with console() as app, browser(app) as alice, browser(app) as capital, browser(app) as bob:
            await sign_in(alice, "alice")
            await sign_in(capital, "Alice")
            await sign_in(bob, "bob")
            trace_id = (await alice.get(f"/api/content/{MAP}")).headers["x-console-trace-id"]
            other_id = (await capital.get(f"/api/content/{ITEM}")).headers["x-console-trace-id"]
            unknown = await alice.get(f"/api/traces/{'f' * 32}")
            results = {
                "alice": (await alice.get("/api/traces")).json(),
                "Alice": (await capital.get("/api/traces")).json(),
                "bob": (await bob.get("/api/traces")).json(),
            }
            guessed = [await client.get(f"/api/traces/{trace_id}") for client in (capital, bob)]
            malformed = await alice.get("/api/traces/not-a-trace")
            own = await alice.get(f"/api/traces/{trace_id}")
        return trace_id, other_id, unknown, results, guessed, malformed, own

    trace_id, other_id, unknown, results, guessed, malformed, own = asyncio.run(run())
    assert [row["id"] for row in results["alice"]["traces"]] == [trace_id]
    # Portal identity stores can be case-sensitive: "Alice" is a different operator.
    assert [row["id"] for row in results["Alice"]["traces"]] == [other_id]
    assert results["Alice"]["traces"][0]["actor"] == "Alice"
    assert results["bob"]["total"] == 0
    assert own.status_code == 200
    for response in (*guessed, malformed):
        assert (response.status_code, response.json()) == (unknown.status_code, unknown.json())
    assert unknown.json() == {"detail": "The requested record was not found.", "code": "NOT_FOUND"}


def test_history_filters_and_pages_are_validated_without_echo(portal):
    portal.overrides["sharing/rest/content/items/" + "c" * 32] = lambda request: ok({"error": {"code": 400}})

    async def run():
        async with console() as app:
            async with browser(app) as anonymous, browser(app, cookie="forged-session") as forged:
                refused = [
                    await anonymous.get("/api/traces", params={"status": "bogus-sentinel"}),
                    await forged.get("/api/traces"),
                    await forged.get(f"/api/traces/{'a' * 32}"),
                ]
            async with browser(app) as client:
                await sign_in(client)
                for target in (ITEM, MAP, "c" * 32):
                    await client.get(f"/api/content/{target}")
                pages = [
                    (await client.get("/api/traces", params=params)).json()
                    for params in (
                        {"num": 2},
                        {"start": 3, "num": 2},
                        {"status": "failed"},
                        {"operation": "content.detail", "status": "succeeded"},
                        {"operation": "directory.users"},
                    )
                ]
                invalid = [
                    await client.get("/api/traces", params=params)
                    for params in (
                        {"status": "bogus-sentinel"},
                        {"operation": "bogus-sentinel"},
                        {"num": 51},
                        {"start": 0},
                        {"num": "many-sentinel"},
                    )
                ]
                cross_site = await client.get("/api/traces", headers={"Sec-Fetch-Site": "cross-site"})
        return refused, pages, invalid, cross_site

    refused, pages, invalid, cross_site = asyncio.run(run())
    assert [(response.status_code, response.json()["code"]) for response in refused] == [
        (403, "SIGN_IN_REQUIRED"),
        (401, "SESSION_EXPIRED"),
        (401, "SESSION_EXPIRED"),
    ]
    assert [(len(page["traces"]), page["total"], page["next_start"]) for page in pages] == [
        (2, 3, 3),
        (1, 3, -1),
        (1, 1, -1),
        (2, 2, -1),
        (0, 0, -1),
    ]
    for response in invalid:
        assert response.status_code == 422 and "sentinel" not in response.text
        assert response.json() == {
            "detail": "Check the status, operation, and page position filters and try again.",
            "code": "INVALID_INPUT",
        }
    assert (cross_site.status_code, cross_site.json()["code"]) == (403, "ORIGIN_REJECTED")


def test_history_read_answered_after_sign_out_is_withheld(portal, isolated_operation_storage):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            trace_id = (await client.get(f"/api/content/{MAP}")).headers["x-console-trace-id"]
            # Another connection holds the database's write lock, so storage answers late.
            blocker = sqlite3.connect(isolated_operation_storage, timeout=5, isolation_level=None)
            blocker.execute("BEGIN IMMEDIATE")
            try:
                pending = [
                    asyncio.create_task(client.get(f"/api/traces/{trace_id}")),
                    asyncio.create_task(client.get("/api/traces")),
                ]
                await asyncio.sleep(0.3)
                await sign_out(client)
            finally:
                blocker.execute("ROLLBACK")
                blocker.close()
            return await asyncio.gather(*pending)

    for late in asyncio.run(run()):
        assert (late.status_code, late.json()["code"]) == (401, "SESSION_EXPIRED")
        assert "content.detail" not in late.text and "alice" not in late.text


def test_unavailable_storage_refuses_recorded_work_but_public_health_stays_observable(
    portal, tmp_path, monkeypatch
):
    broken = tmp_path / "newer-console.sqlite3"

    async def prepare():
        store = Database(DatabaseLocation.sqlite_file(broken))
        assert await store.open()
        async with store._engine.begin() as connection:
            await connection.exec_driver_sql("UPDATE alembic_version SET version_num = '9999_newer'")
        await store.close()

    asyncio.run(prepare())
    monkeypatch.setenv("CONSOLE_DATABASE_URL", sqlite_url(broken))

    async def run():
        async with console() as app:
            async with browser(app) as anonymous:
                health = await anonymous.get("/api/health/overview")
                public = await anonymous.get(f"/api/content/{MAP}")
            async with browser(app) as client:
                await sign_in(client)
                reads_before = len(portal.reads())
                read = await client.get(f"/api/content/{MAP}")
                reads_after = len(portal.reads())
                history = await client.get("/api/traces")
                self_health = (await client.get("/api/system/self-health")).json()
        return health, public, read, reads_before, reads_after, history, self_health

    health, public, read, reads_before, reads_after, history, self_health = asyncio.run(run())
    assert health.status_code == 200 and health.json()["status"] == "healthy"
    assert public.status_code == 200
    # A signed-in read needs its trace; it is refused before contacting Portal.
    assert (read.status_code, read.json()["code"]) == (503, "STORAGE_UNAVAILABLE")
    assert reads_after == reads_before
    assert (history.status_code, history.json()["code"]) == (503, "STORAGE_UNAVAILABLE")
    assert (
        self_health["storage"]["status"] == "unavailable" and self_health["worker"]["status"] == "unavailable"
    )
    assert "not recognized" in self_health["storage"]["message"]
    assert self_health["worker"]["pending"] is None
    assert self_health["worker"]["running"] is None


def test_steps_are_durable_while_running_and_recovery_closes_open_ones(portal):
    """A second runtime on the same storage sees finished and running steps before the request
    ends; after the request's lease passes, recovery closes it without discarding evidence."""
    entered, release = asyncio.Event(), asyncio.Event()

    async def held(request):
        entered.set()
        await release.wait()
        return ok({})

    portal.overrides[f"{ITEM_PATH}/data"] = held

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            pending = asyncio.create_task(client.get(f"/api/content/{MAP}"))
            await entered.wait()
            clock = ManualClock()  # Ten minutes ahead: past the five-minute request lease.
            actor = Actor.of(PORTAL, "alice")
            async with (
                httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http,
                operations_runtime(settings(), http, asyncio.Semaphore(4), clock=clock) as other,
            ):
                [summary] = (await other.traces.page(actor, None, None, 1, 20)).traces
                live = await other.traces.detail(actor, summary.id)
                await other.worker.pump()
                recovered = await other.traces.detail(actor, summary.id)
            release.set()
            response = await pending
            final = (await client.get(f"/api/traces/{summary.id}")).json()
        return live, recovered, response, final

    live, recovered, response, final = asyncio.run(run())
    assert (live.trace.status, live.trace.step_count) == ("running", 2)
    assert [(step.number, step.status, step.http_status) for step in live.steps] == [
        (1, "ok", 200),
        (2, "running", None),
    ]
    assert recovered.trace.status == "interrupted" and recovered.trace.step_count == 2
    assert [(step.status, step.error_class) for step in recovered.steps] == [
        ("ok", None),
        ("interrupted", "INTERRUPTED"),
    ]
    # The late request finishes, but cannot overwrite the recovered record.
    assert response.status_code == 200
    assert final["trace"]["status"] == "interrupted"
    assert [step["status"] for step in final["steps"]] == ["ok", "interrupted"]


def test_cancelled_request_closes_its_running_step(portal, isolated_operation_storage):
    entered = asyncio.Event()

    async def never(request):
        entered.set()
        await asyncio.Event().wait()

    portal.overrides[f"{ITEM_PATH}/data"] = never

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            pending = asyncio.create_task(client.get(f"/api/content/{MAP}"))
            await entered.wait()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending

    asyncio.run(run())
    assert table(isolated_operation_storage, "SELECT status, error_class, step_count FROM traces") == [
        ("interrupted", "INTERRUPTED", 2)
    ]
    assert table(
        isolated_operation_storage, "SELECT number, status, error_class FROM trace_steps ORDER BY number"
    ) == [
        (1, "ok", None),
        (2, "cancelled", "CANCELLED"),
    ]


def test_success_summary_tracks_steps_without_claiming_dispatch_and_stays_bounded():
    clock = ManualClock()
    # A zero-step limit itemizes nothing, so no storage is touched; the steps are tracked only.
    recorder = RequestRecorder(None, None, "t" * 32, clock, limit=0)

    async def run(steps: int):
        for _ in range(steps):
            async with recorder.request("GET", "sharing/rest/search"):
                pass

    asyncio.run(run(2))
    service = TraceService(None, None, clock, None)
    assert service._succeeded(recorder, clock.monotonic()).summary == (
        "Console operation completed with 2 tracked request steps; step counts do not establish "
        "dispatch or completion. 2 further tracked request steps were not itemized."
    )
    # Upper-bound composition, not a reachable trace: four-digit tracked and unitemized counts
    # with an observed failure of every class still fit the stored summary length.
    asyncio.run(run(9_998))
    recorder.failures = [SimpleNamespace(error_class=value.value) for value in ErrorClass]
    summary = service._succeeded(recorder, clock.monotonic()).summary
    assert summary.startswith("Console operation completed with 10000 tracked request steps;")
    assert f" Observed: {len(ErrorClass)} failed (" in summary and ", and others);" in summary
    assert "partial or unknown." in summary and "10000 further tracked request steps" in summary
    assert len(summary) <= TEXT_LENGTH
