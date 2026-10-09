"""The synthetic UI fixture obtains retained native spans from its owned HTTPS peer."""

import asyncio
import ssl
from datetime import UTC, datetime
from urllib.parse import urlsplit

import httpx
import pytest

from app.auth.browser import BrowserBoundary
from app.performance.network_phases import NetworkPhaseCode
from tests import ui_fixture
from tests.fixture_performance_probes import (
    PERFORMANCE_FIXTURE_LABEL,
    PRIVATE_BODY,
    FixturePerformanceProbes,
    trusted_probe_context,
)
from tests.operations_support import browser, mutation, persisted_text, table

PREFIXES = (
    "connection.connect_tcp",
    "connection.start_tls",
    "http11.send_request_headers",
    "http11.send_request_body",
    "http11.receive_response_headers",
    "http11.receive_response_body",
    "http11.response_closed",
)


async def sign_in(client: httpx.AsyncClient, username: str) -> None:
    csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
    response = await client.post(
        "/api/auth/login",
        json={"username": username, "password": "fixture-password"},
        headers=mutation(csrf, ui_fixture.ORIGIN),
    )
    assert response.status_code == 200


def assert_native_result(body: dict, prefixes: tuple[str, ...], before: datetime, after: datetime) -> None:
    assert before <= datetime.fromisoformat(body["checked_at"]) <= after
    assert body["duration_ms"].isdecimal()
    network = body["network_phases"]
    assert network["native_event_names"] == [
        f"{prefix}.{state}" for prefix in prefixes for state in ("started", "complete")
    ]
    assert len(network["phases"]) == len(prefixes)
    for phase in network["phases"]:
        assert phase["status"] == "complete" and phase["duration_ms"].isdecimal()
        assert (
            before
            <= datetime.fromisoformat(phase["started_at"])
            <= datetime.fromisoformat(phase["finished_at"])
            <= after
        )


def test_fixture_probes_use_real_verified_tls_reuse_and_exact_private_retained_results(
    isolated_operation_storage,
):
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as anonymous:
            peer = app.state.performance_probe_fixture
            for kind in ("portal-information", "portal-search"):
                assert (await anonymous.get(f"/api/performance/probes/{kind}")).status_code == 403
            assert peer.connections == 0 and peer.requests == ()
            await sign_in(owner, "fixture-owner")
            before = datetime.now(UTC)
            information = await owner.get(
                "/api/performance/probes/portal-information",
                params={"url": "https://foreign.invalid/", "q": "not-the-fixed-query", "num": "99"},
            )
            middle = datetime.now(UTC)
            search = await owner.get("/api/performance/probes/portal-search")
            after = datetime.now(UTC)
            assert information.status_code == search.status_code == 200
            first, second = information.json(), search.json()
            for body in (first, second):
                assert (body["status"], body["http_status"], body["arcgis_code"], body["error_class"]) == (
                    "completed",
                    200,
                    None,
                    None,
                )
            assert_native_result(first, PREFIXES, before, middle)
            assert first["network_phases"]["status"] == "complete"
            assert first["network_phases"]["issues"] == []
            assert_native_result(second, PREFIXES[2:], middle, after)
            assert second["network_phases"]["status"] == "partial"
            assert second["network_phases"]["unobserved_phase_codes"] == [
                NetworkPhaseCode.CONNECT,
                NetworkPhaseCode.TLS,
            ]
            assert second["network_phases"]["issues"] == ["unobserved_phases"]
            assert peer.connections == 1 and len(peer.requests) == 2
            assert [(request.path, dict(request.query), request.actor) for request in peer.requests] == [
                ("/portal/sharing/rest", {"f": "json"}, "fixture-owner"),
                (
                    "/portal/sharing/rest/search",
                    {"f": "json", "q": "*", "num": "1", "start": "1"},
                    "fixture-owner",
                ),
            ]
            identifiers = []
            for response in (information, search):
                assert response.headers["cache-control"] == "no-store"
                trace_id = response.headers["x-console-trace-id"]
                identifiers.append(trace_id)
                retained = await owner.get(f"/api/performance/{trace_id}")
                assert retained.status_code == 200 and retained.json()["probe"] == response.json()
                detail = (await owner.get(f"/api/traces/{trace_id}")).json()
                assert detail["trace"]["actor"] == "fixture-owner"
                assert detail["trace"]["step_count"] == 1
                [step] = detail["steps"]
                assert (step["method"], step["http_status"], step["status"]) == ("GET", 200, "ok")
                for hidden in (PRIVATE_BODY, "synthetic-fixture-owner", "localhost", "foreign.invalid"):
                    assert hidden not in response.text + retained.text
            history = (await owner.get("/api/traces")).json()
            assert PERFORMANCE_FIXTURE_LABEL in history["scope"]
            content = (await owner.get("/api/content")).json()
            assert content["total"] == 8 and PERFORMANCE_FIXTURE_LABEL in content["scope"]
            assert len(peer.requests) == 2
        assert peer.closed and peer.active_handlers == 0
        # A fresh fixture lifespan/session reads exact evidence from the existing private store.
        async with app.router.lifespan_context(app), browser(app) as owner:
            reopened = app.state.performance_probe_fixture
            await sign_in(owner, "fixture-owner")
            for identifier, original in zip(identifiers, (first, second), strict=True):
                retained = await owner.get(f"/api/performance/{identifier}")
                assert retained.status_code == 200 and retained.json()["probe"] == original
            assert reopened.requests == () and reopened.connections == 0
        assert reopened.closed

    asyncio.run(run())
    persisted = persisted_text(isolated_operation_storage)
    assert PRIVATE_BODY not in persisted and "synthetic-fixture-owner" not in persisted


def test_reader_fixture_arcgis_400_keeps_native_transport_and_private_account_boundary():
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as reader:
            await sign_in(owner, "fixture-owner")
            await sign_in(reader, "fixture-reader")
            owned = await owner.get("/api/performance/probes/portal-search")
            identifier = owned.headers["x-console-trace-id"]
            assert (await reader.get(f"/api/performance/{identifier}")).status_code == 404
            before = datetime.now(UTC)
            response = await reader.get("/api/performance/probes/portal-search")
            after = datetime.now(UTC)
            assert response.status_code == 200
            result = response.json()
            assert (
                result["status"],
                result["http_status"],
                result["arcgis_code"],
                result["error_class"],
            ) == ("failed", 200, 400, "PORTAL_API_ERROR")
            assert_native_result(result, PREFIXES[2:], before, after)
            retained = await reader.get(f"/api/performance/{response.headers['x-console-trace-id']}")
            assert retained.status_code == 200 and retained.json()["probe"] == result
            detail = (await reader.get(f"/api/traces/{response.headers['x-console-trace-id']}")).json()
            [step] = detail["steps"]
            assert (step["status"], step["arcgis_code"], step["error_class"]) == (
                "failed",
                400,
                "PORTAL_API_ERROR",
            )
            assert (await reader.get("/api/auth/session")).json()["state"] == "authenticated"
            assert PRIVATE_BODY not in response.text + retained.text
            peer = app.state.performance_probe_fixture
            assert peer.connections == 1 and [request.actor for request in peer.requests] == [
                "fixture-owner",
                "fixture-reader",
            ]
        assert peer.closed

    asyncio.run(run())


def test_session_expiring_during_owned_https_answer_withholds_result_and_probe_storage(
    monkeypatch,
    isolated_operation_storage,
):
    monkeypatch.setattr(FixturePerformanceProbes, "PROBE_SECONDS", 0.3)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner, "fixture-owner")
            pending = asyncio.create_task(owner.get("/api/performance/probes/portal-information"))
            peer = app.state.performance_probe_fixture
            async with asyncio.timeout(2):
                while not peer.requests:
                    await asyncio.sleep(0.001)
            cookie = BrowserBoundary(ui_fixture.ORIGIN).cookie_name
            store = app.state.auth_service._store
            record = store.find(owner.cookies[cookie])
            store.expire(record.key)
            response = await asyncio.wait_for(pending, timeout=3)
            assert response.status_code == 401 and response.json()["code"] == "SESSION_EXPIRED"
            assert PRIVATE_BODY not in response.text
            count = len(peer.requests)
            assert (await owner.get("/api/performance/probes/portal-search")).status_code == 401
            assert len(peer.requests) == count
        assert peer.closed

    asyncio.run(run())
    assert table(isolated_operation_storage, "SELECT count(*) FROM performance_probe_results") == [(0,)]


@pytest.mark.parametrize("refusal", ["untrusted-ca", "wrong-hostname"])
def test_fixture_tls_trust_is_local_and_refusal_precedes_synthetic_credential_receipt(refusal):
    async def run():
        async with FixturePerformanceProbes() as fixture:
            context = ssl.create_default_context() if refusal == "untrusted-ca" else trusted_probe_context()
            assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
            url = fixture.portal_url
            if refusal == "wrong-hostname":
                url = url.replace("localhost", "127.0.0.1")
            async with httpx.AsyncClient(verify=context, trust_env=False, timeout=2) as http:
                with pytest.raises(httpx.ConnectError):
                    await http.get(
                        f"{url}/sharing/rest",
                        params={"f": "json"},
                        headers={"X-Esri-Authorization": "Bearer synthetic-fixture-owner"},
                    )
            assert fixture.connections == 0 and fixture.requests == ()
        assert fixture.closed

    asyncio.run(run())


@pytest.mark.parametrize("invalid", ["target", "query", "credential", "body", "headers"])
def test_owned_peer_refuses_unfixed_inputs_without_body_reads_or_unbounded_retention(invalid):
    async def run():
        async with FixturePerformanceProbes() as fixture:
            port = urlsplit(fixture.portal_url).port
            reader, writer = await asyncio.open_connection(
                "127.0.0.1", port, ssl=trusted_probe_context(), server_hostname="localhost"
            )
            target = "/portal/sharing/rest?f=json"
            if invalid == "target":
                target = "https://foreign.invalid/portal/sharing/rest?f=json"
            if invalid == "query":
                target += "&q=unfixed"
            bearer = "nonsynthetic" if invalid == "credential" else "synthetic-fixture-owner"
            extra = "Content-Length: 99999999\r\n" if invalid == "body" else ""
            if invalid == "headers":
                extra = f"X-Large: {'x' * fixture.MAX_HEADER_BYTES}\r\n"
            writer.write(
                (
                    f"GET {target} HTTP/1.1\r\nHost: localhost:{port}\r\n"
                    f"X-Esri-Authorization: Bearer {bearer}\r\n{extra}\r\n"
                ).encode("ascii")
            )
            await asyncio.wait_for(writer.drain(), timeout=2)
            # Even the declared large body is rejected before receiving any body bytes.
            assert await asyncio.wait_for(reader.read(), timeout=2) == b""
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), timeout=2)
            assert fixture.refusals == 1 and fixture.requests == ()
        assert fixture.closed and fixture.active_handlers == 0

    asyncio.run(run())


def test_owned_peer_cleanup_cancels_an_inflight_handler_and_closes_its_tls_stream():
    async def run():
        async with FixturePerformanceProbes() as fixture:
            port = urlsplit(fixture.portal_url).port
            reader, writer = await asyncio.open_connection(
                "127.0.0.1", port, ssl=trusted_probe_context(), server_hostname="localhost"
            )
            writer.write(
                (
                    f"GET /portal/sharing/rest?f=json HTTP/1.1\r\nHost: localhost:{port}\r\n"
                    "X-Esri-Authorization: Bearer synthetic-fixture-owner\r\n\r\n"
                ).encode("ascii")
            )
            await asyncio.wait_for(writer.drain(), timeout=2)
            async with asyncio.timeout(2):
                while not fixture.requests:
                    await asyncio.sleep(0.001)
            assert fixture.active_handlers == 1
        assert fixture.closed and fixture.active_handlers == 0
        assert await asyncio.wait_for(reader.read(), timeout=2) == b""
        writer.close()
        await asyncio.wait_for(writer.wait_closed(), timeout=2)

    asyncio.run(run())


def test_owned_peer_caps_idle_connections_and_cleans_up_every_accepted_tls_stream():
    async def run():
        streams = []
        async with FixturePerformanceProbes() as fixture:
            port = urlsplit(fixture.portal_url).port
            for _ in range(fixture.MAX_HANDLERS + 1):
                streams.append(
                    await asyncio.open_connection(
                        "127.0.0.1", port, ssl=trusted_probe_context(), server_hostname="localhost"
                    )
                )
            assert await asyncio.wait_for(streams[-1][0].read(), timeout=2) == b""
            streams[-1][1].close()
            await asyncio.wait_for(streams[-1][1].wait_closed(), timeout=2)
            async with asyncio.timeout(2):
                while fixture.active_handlers > fixture.MAX_HANDLERS:
                    await asyncio.sleep(0.001)
            assert fixture.refusals == 1 and fixture.active_handlers == fixture.MAX_HANDLERS
            assert fixture.requests == ()
        assert fixture.closed and fixture.active_handlers == 0
        for reader, writer in streams:
            assert await asyncio.wait_for(reader.read(), timeout=2) == b""
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), timeout=2)

    asyncio.run(run())
