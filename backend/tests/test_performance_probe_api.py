"""Fixed probe admission, private records and safe results through real application wiring."""

import asyncio

import httpx
import pytest

from app.operations.catalog import Operation
from app.operations.trace_store import TraceRepository
from app.performance.network_phases import NetworkPhaseCode
from app.performance.probes import PerformanceProbeService
from tests.operations_support import (
    COOKIE,
    MAP,
    ORIGIN,
    PORTAL,
    FakePortal,
    browser,
    console,
    ok,
    persisted_text,
    route_outbound,
    sign_in,
    sign_out,
    table,
)

PRIVATE = "private-probe-response-sentinel"
KINDS = (
    ("portal-information", "sharing/rest", Operation.PERFORMANCE_INFORMATION, {"f": "json"}),
    (
        "portal-search",
        "sharing/rest/search",
        Operation.PERFORMANCE_SEARCH,
        {"f": "json", "q": "*", "num": "1", "start": "1"},
    ),
)


@pytest.fixture
def portal(monkeypatch):
    peer = FakePortal()
    peer.overrides["sharing/rest"] = lambda request: ok({"currentVersion": "11.4", "extra": PRIVATE})
    peer.overrides["sharing/rest/search"] = lambda request: ok(
        {"total": 0, "start": 1, "num": 0, "nextStart": -1, "results": [], "extra": PRIVATE}
    )
    route_outbound(monkeypatch, peer)
    return peer


@pytest.mark.parametrize(("kind", "path", "operation", "params"), KINDS)
def test_fixed_read_ignores_destination_token_and_query_overrides_and_records_actual_exchange(
    portal, isolated_operation_storage, kind, path, operation, params
):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            response = await client.get(
                f"/api/performance/probes/{kind}",
                params={"url": "https://foreign.invalid/", "token": PRIVATE, "q": PRIVATE, "num": 100},
            )
            assert len(portal.calls) == before + 1
            assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
            result = response.json()
            assert result["kind"] == kind and result["status"] == "completed"
            assert result["http_status"] == 200 and result["arcgis_code"] is None
            assert result["error_class"] is None and result["duration_ms"].isdigit()
            assert result["network_phases"]["status"] == "partial"
            assert result["network_phases"]["phases"] == []
            trace_id = response.headers["x-console-trace-id"]
            detail = (await client.get(f"/api/traces/{trace_id}")).json()
            diagnosis = await client.get(f"/api/performance/{trace_id}")
            assert diagnosis.status_code == 200 and diagnosis.json()["operation"] == operation
            assert detail["trace"]["operation"] == operation
            assert detail["trace"]["status"] == "succeeded" and detail["trace"]["step_count"] == 1
            [step] = detail["steps"]
            assert (step["endpoint"], step["method"], step["target"], step["http_status"]) == (
                path,
                "GET",
                None,
                200,
            )
            assert step["status"] == "ok" and step["error_class"] is None
            for hidden in (PRIVATE, PORTAL, "alice", "synthetic-token", "foreign.invalid"):
                assert hidden not in response.text and hidden not in diagnosis.text

    asyncio.run(run())
    [sent] = portal.sent(path)
    assert str(sent.url).startswith(f"{PORTAL}/{path}")
    assert dict(sent.url.params) == params
    assert sent.headers["referer"] == ORIGIN
    assert sent.headers["x-esri-authorization"].startswith("Bearer ")
    assert PRIVATE not in str(sent.url) + str(sent.headers)
    assert callable(sent.extensions["trace"])
    stored = persisted_text(isolated_operation_storage)
    assert PRIVATE not in stored and "synthetic-token" not in stored


@pytest.mark.parametrize("state", ["anonymous", "preauth", "forged", "signed-out", "expired"])
def test_missing_or_ended_identity_refuses_probe_before_outbound_contact(portal, monkeypatch, state):
    async def run():
        async with console() as app, browser(app, "forged-session" if state == "forged" else None) as client:
            if state == "preauth":
                await client.get("/api/auth/session")
            elif state in ("signed-out", "expired"):
                await sign_in(client)
                if state == "signed-out":
                    # Keep the ended cookie to distinguish revocation from anonymous admission.
                    cookie = client.cookies[COOKIE]
                    await sign_out(client)
                    client.cookies.set(COOKIE, cookie, path="/api")
                else:
                    store = app.state.auth_service._store
                    record = store.find(client.cookies[COOKIE])
                    monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS)
            before = len(portal.calls)
            for kind, *_ in KINDS:
                response = await client.get(f"/api/performance/probes/{kind}")
                expected = (
                    (403, "SIGN_IN_REQUIRED")
                    if state in ("anonymous", "preauth")
                    else (401, "SESSION_EXPIRED")
                )
                assert (response.status_code, response.json()["code"]) == expected
                assert response.headers["cache-control"] == "no-store"
            assert len(portal.calls) == before

    asyncio.run(run())


def test_http_200_token_rejection_ends_session_and_preserves_actual_failed_exchange(
    portal, isolated_operation_storage
):
    portal.overrides["sharing/rest"] = lambda request: ok(
        {"error": {"code": 498, "message": PRIVATE, "details": [PRIVATE]}}
    )

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/performance/probes/portal-information")
            assert (response.status_code, response.json()["code"]) == (401, "SESSION_EXPIRED")
            before = len(portal.calls)
            rejected = await client.get("/api/performance/probes/portal-search")
            assert rejected.status_code == 401 and len(portal.calls) == before
            assert PRIVATE not in response.text + rejected.text

    asyncio.run(run())
    assert table(
        isolated_operation_storage, "SELECT status, http_status, arcgis_code, error_class FROM trace_steps"
    ) == [("failed", 200, 498, "AUTH_TOKEN")]
    assert PRIVATE not in persisted_text(isolated_operation_storage)


@pytest.mark.parametrize("failure", ["arcgis-body", "redirect", "oversized", "invalid-shape"])
def test_failed_probe_dto_and_durable_step_agree_without_upstream_text(
    portal, isolated_operation_storage, failure
):
    replies = {
        "arcgis-body": ok({"error": {"code": 400, "message": PRIVATE, "details": [PRIVATE]}}),
        "redirect": httpx.Response(302, headers={"Location": "https://foreign.invalid/"}, text=PRIVATE),
        "oversized": httpx.Response(200, content=b"x" * (2 * 1024 * 1024 + 1)),
        "invalid-shape": ok({"currentVersion": PRIVATE}),
    }
    expected = {
        "arcgis-body": (200, 400, "PORTAL_API_ERROR"),
        "redirect": (302, None, "HTTP_RESPONSE"),
        "oversized": (200, None, "RESPONSE_LIMIT"),
        "invalid-shape": (200, None, "INVALID_RESPONSE"),
    }[failure]
    portal.overrides["sharing/rest"] = lambda request: replies[failure]

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            before = len(portal.calls)
            response = await client.get("/api/performance/probes/portal-information")
            assert response.status_code == 200 and response.json()["status"] == "failed"
            result = response.json()
            assert (result["http_status"], result["arcgis_code"], result["error_class"]) == expected
            assert len(portal.calls) == before + 1
            trace_id = response.headers["x-console-trace-id"]
            detail = (await client.get(f"/api/traces/{trace_id}")).json()
            assert detail["trace"]["status"] == "succeeded"
            assert f"1 failed ({expected[2]})" in detail["trace"]["summary"]
            [step] = detail["steps"]
            assert (step["http_status"], step["arcgis_code"], step["error_class"]) == expected
            assert step["status"] == "failed"
            assert PRIVATE not in response.text + str(detail)

    asyncio.run(run())
    assert PRIVATE not in persisted_text(isolated_operation_storage)


def test_probe_history_is_private_and_baseline_never_mixes_the_two_fixed_operations(portal):
    async def run():
        async with console() as app, browser(app) as alice, browser(app) as capital:
            await sign_in(alice)
            await sign_in(capital, "Alice")
            earlier = []
            for _ in range(5):
                result = await alice.get("/api/performance/probes/portal-information")
                earlier.append(result.headers["x-console-trace-id"])
            search = await alice.get("/api/performance/probes/portal-search")
            selected = await alice.get("/api/performance/probes/portal-information")
            trace_id = selected.headers["x-console-trace-id"]
            before = len(portal.calls)
            diagnosis = (await alice.get(f"/api/performance/{trace_id}")).json()
            baseline = diagnosis["baseline"]
            assert baseline["sample_count"] == 5 and set(baseline["sample_ids"]) == set(earlier)
            assert search.headers["x-console-trace-id"] not in baseline["sample_ids"]
            for path in (f"/api/traces/{trace_id}", f"/api/performance/{trace_id}"):
                refused = await capital.get(path)
                assert refused.status_code == 404 and refused.json()["code"] == "NOT_FOUND"
            assert len(portal.calls) == before

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["sign-out", "idle-expiry"])
def test_late_portal_answer_after_session_ends_is_withheld(portal, monkeypatch, ending):
    async def run():
        reached, release = asyncio.Event(), asyncio.Event()

        async def held(request):
            reached.set()
            await release.wait()
            return ok({"currentVersion": "11.4", "private": PRIVATE})

        portal.overrides["sharing/rest"] = held
        async with console() as app, browser(app) as client:
            await sign_in(client)
            pending = asyncio.create_task(client.get("/api/performance/probes/portal-information"))
            async with asyncio.timeout(5):
                await reached.wait()
            if ending == "sign-out":
                await sign_out(client)
            else:
                store = app.state.auth_service._store
                record = store.find(client.cookies[COOKIE])
                monkeypatch.setattr(store, "_clock", lambda: record.last_seen + store.IDLE_SECONDS)
            release.set()
            response = await pending
            assert (response.status_code, response.json()["code"]) == (401, "SESSION_EXPIRED")
            assert "network_phases" not in response.text and PRIVATE not in response.text

    asyncio.run(run())


def test_signout_while_final_durable_trace_write_waits_withholds_completed_result(portal, monkeypatch):
    async def run():
        reached, release = asyncio.Event(), asyncio.Event()
        original = TraceRepository.finish

        async def held(repository, *args, **kwargs):
            reached.set()
            await release.wait()
            return await original(repository, *args, **kwargs)

        async with console() as app, browser(app) as client:
            await sign_in(client)
            monkeypatch.setattr(TraceRepository, "finish", held)
            pending = asyncio.create_task(client.get("/api/performance/probes/portal-information"))
            async with asyncio.timeout(5):
                await reached.wait()
            await sign_out(client)
            release.set()
            response = await pending
            assert (response.status_code, response.json()["code"]) == (401, "SESSION_EXPIRED")
            assert "network_phases" not in response.text

    asyncio.run(run())


def test_shared_request_admission_timeout_has_no_outbound_attempt_or_native_failure(portal, monkeypatch):
    monkeypatch.setattr(PerformanceProbeService, "PROBE_TIMEOUT_SECONDS", 0.15)

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            gate = app.state.connections._request_gate
            # Shared request gate: 8 slots (main.py, #13). Acquiring all
            # of them is what forces the next probe to queue.
            for _ in range(8):
                await gate.acquire()
            before = len(portal.calls)
            try:
                async with asyncio.timeout(5):
                    response = await client.get("/api/performance/probes/portal-information")
            finally:
                for _ in range(8):
                    gate.release()
            assert response.status_code == 200 and len(portal.calls) == before
            result = response.json()
            assert (
                result["status"],
                result["error_class"],
                result["http_status"],
                result["arcgis_code"],
            ) == ("failed", "TIMEOUT", None, None)
            network = result["network_phases"]
            assert network["status"] == "partial" and network["phases"] == []
            assert network["native_event_names"] == [] and network["error_class"] is None
            assert set(network["unobserved_phase_codes"]) == set(NetworkPhaseCode)
            assert "transport_failed" not in network["issues"]
            detail = (await client.get(f"/api/traces/{response.headers['x-console-trace-id']}")).json()
            [step] = detail["steps"]
            assert (step["status"], step["error_class"], step["http_status"], step["arcgis_code"]) == (
                "failed",
                "TIMEOUT",
                None,
                None,
            )
            assert "1 failed (TIMEOUT)" in detail["trace"]["summary"]
            assert len(portal.calls) == before

    asyncio.run(run())


def test_transport_callback_info_is_never_projected_or_persisted_and_default_reads_are_preserved(
    portal, isolated_operation_storage
):
    async def timed(request):
        callback = request.extensions["trace"]
        for name in (
            "connection.connect_tcp.started",
            "connection.connect_tcp.complete",
            "http11.receive_response_headers.started",
            "http11.receive_response_headers.complete",
        ):
            await callback(name, {"host": PRIVATE, "request": request, "return_value": PRIVATE})
        return ok({"currentVersion": "11.4"})

    portal.overrides["sharing/rest"] = timed

    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/performance/probes/portal-information")
            assert response.status_code == 200
            phases = response.json()["network_phases"]["phases"]
            assert [phase["code"] for phase in phases] == [
                "connection_name_lookup_tcp",
                "http11_response_headers",
            ]
            assert all(phase["duration_ms"].isdigit() for phase in phases)
            assert PRIVATE not in response.text
            content = await client.get(f"/api/content/{MAP}")
            assert content.status_code == 200
            detail = (await client.get(f"/api/traces/{content.headers['x-console-trace-id']}")).json()
            assert detail["trace"]["operation"] == "content.detail" and detail["trace"]["step_count"] == 2
            assert all(
                "trace" not in request.extensions
                for request in portal.calls
                if "content/items/" in str(request.url)
            )

    asyncio.run(run())
    assert PRIVATE not in persisted_text(isolated_operation_storage)
