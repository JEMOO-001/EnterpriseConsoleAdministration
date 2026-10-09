"""Opt-in Server/service preview uses owned TLS and real private ASGI composition."""

import asyncio
from datetime import UTC, datetime
from urllib.parse import urlencode, urlsplit

import pytest

from app.performance.network_phases import NetworkPhaseCode
from tests import ui_fixture
from tests.fixture_performance_probes import (
    PRIVATE_BODY,
    SERVER_CREDENTIAL_PREFIX,
    SERVER_INFO_PATH,
    SERVICE_LAYER_PATH,
    SERVICE_QUERY_PATH,
    FixturePerformanceProbes,
    trusted_probe_context,
)
from tests.fixture_service_probes import SERVICE_FIXTURE_LABEL, SERVICE_KEY, SOURCE_KEY
from tests.fixture_usage_comparison import (
    COMPARISON_REPORT_REF,
    COMPARISON_RESOURCE_REF,
    completed_hour_start,
)
from tests.inventory_fixture import SERVER
from tests.operations_support import browser, persisted_text, table
from tests.test_performance_ui_fixture import PREFIXES, assert_native_result, sign_in

SERVER_ENDPOINT = "/api/performance/probes/server-information"
SERVICE_ENDPOINT = "/api/performance/probes/service-empty-count"
CATALOG = "/api/performance/service-probes"


@pytest.fixture
def enabled(monkeypatch):
    monkeypatch.setenv("CONSOLE_FIXTURE_SERVICE_PROBES", "true")
    monkeypatch.setattr(FixturePerformanceProbes, "PROBE_SECONDS", 0.02)


def assert_private(payload: str) -> None:
    for hidden in (
        PRIVATE_BODY,
        "synthetic-fixture-owner",
        "synthetic-fixture-reader",
        f"{SERVER_CREDENTIAL_PREFIX}fixture-owner",
        f"{SERVER_CREDENTIAL_PREFIX}fixture-reader",
        "localhost",
        "/server/rest/services/Synthetic/EmptyCount",
        "fixture-password",
    ):
        assert hidden not in payload


def test_opt_in_catalog_and_safe_source_are_local_signed_in_selections_without_probe_contact(
    enabled, isolated_operation_storage
):
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as anonymous:
            peer, admission = app.state.performance_probe_fixture, app.state.service_probe_fixture
            assert (await anonymous.get(CATALOG)).status_code == 403
            assert (await anonymous.get(SERVER_ENDPOINT, params={"source": SOURCE_KEY})).status_code == 403
            assert (await anonymous.get(SERVICE_ENDPOINT, params={"probe": SERVICE_KEY})).status_code == 403
            await sign_in(owner, "fixture-owner")
            catalog = await owner.get(CATALOG)
            assert catalog.status_code == 200 and catalog.headers["cache-control"] == "no-store"
            assert catalog.json() == [
                {
                    "key": SERVICE_KEY,
                    "label": "Synthetic owned HTTPS empty-count layer",
                    "source_key": SOURCE_KEY,
                }
            ]
            sources = (await owner.get("/api/monitoring/sources")).json()
            [synthetic] = [source for source in sources if source["key"] == SOURCE_KEY]
            assert synthetic == {
                "key": SOURCE_KEY,
                "label": "Synthetic owned HTTPS probe Server",
                "kind": "server",
                "logs": False,
                "live_tail": False,
                "usage_reports": False,
                "trust": "registration_unverified",
            }
            assert any(source["key"] == SERVER["key"] for source in sources)
            assert any(source["key"] == "Portal" for source in sources)
            assert [target.key for target in app.state.connections._inventory_registry.servers] == [
                SERVER["key"]
            ]
            assert_private(catalog.text)
            assert peer.connections == 0 and peer.requests == () and admission.requests == ()
        assert peer.closed and peer.active_handlers == 0 and admission.closed

    asyncio.run(run())
    assert table(isolated_operation_storage, "SELECT count(*) FROM traces") == [(0,)]
    assert table(isolated_operation_storage, "SELECT count(*) FROM performance_probe_results") == [(0,)]


def test_owner_probes_have_real_final_native_facts_exact_payloads_and_private_reload_without_recontact(
    enabled, isolated_operation_storage
):
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            peer, admission = app.state.performance_probe_fixture, app.state.service_probe_fixture
            await sign_in(owner, "fixture-owner")
            before = datetime.now(UTC)
            information = await owner.get(SERVER_ENDPOINT, params={"source": SOURCE_KEY})
            middle = datetime.now(UTC)
            count = await owner.get(SERVICE_ENDPOINT, params={"probe": SERVICE_KEY})
            after = datetime.now(UTC)
            assert information.status_code == count.status_code == 200
            first, second = information.json(), count.json()
            assert first["kind"] == "server-information" and first["label"] == "Configured Server information"
            assert first["source_key"] == SOURCE_KEY and first["service_key"] is None
            assert (
                second["kind"] == "service-empty-count"
                and second["label"] == "Configured service empty-count query"
            )
            assert second["source_key"] == SOURCE_KEY and second["service_key"] == SERVICE_KEY
            assert second["returned_count"] == 0
            for body in (first, second):
                assert (body["status"], body["http_status"], body["error_class"]) == ("completed", 200, None)
                assert len(body["limitations"]) == 5
            assert_native_result(first, PREFIXES, before, middle)
            assert first["network_phases"]["status"] == "complete"
            assert_native_result(second, PREFIXES[2:], middle, after)
            assert second["network_phases"]["status"] == "partial"
            assert second["network_phases"]["unobserved_phase_codes"] == [
                NetworkPhaseCode.CONNECT,
                NetworkPhaseCode.TLS,
            ]
            assert peer.connections == 1
            assert [(request.path, request.actor, dict(request.query)) for request in peer.requests] == [
                (SERVER_INFO_PATH, "anonymous", {"f": "json"}),
                (SERVICE_LAYER_PATH, "fixture-owner", {"f": "json"}),
                (
                    SERVICE_QUERY_PATH,
                    "fixture-owner",
                    {
                        "f": "json",
                        "where": "1=0",
                        "returnCountOnly": "true",
                        "returnGeometry": "false",
                    },
                ),
            ]
            assert [request.method for request in admission.requests] == ["GET", "GET", "GET", "GET", "POST"]
            identifiers = []
            for response, step_count in ((information, 3), (count, 5)):
                identifier = response.headers["x-console-trace-id"]
                identifiers.append(identifier)
                retained = await owner.get(f"/api/performance/{identifier}")
                assert retained.status_code == 200 and retained.json()["probe"] == response.json()
                assert len(retained.json()["steps"]) == step_count
                assert retained.json()["baseline"]["sample_count"] == 0
                detail = (await owner.get(f"/api/traces/{identifier}")).json()
                assert detail["trace"]["actor"] == "fixture-owner"
                assert detail["trace"]["step_count"] == step_count
                assert_private(response.text + retained.text)
            history = (await owner.get("/api/traces")).json()
            assert SERVICE_FIXTURE_LABEL in history["scope"]
            assert len(peer.requests) == 3 and len(admission.requests) == 5
        assert peer.closed and peer.active_handlers == 0 and admission.closed
        async with app.router.lifespan_context(app), browser(app) as owner:
            reopened, reopened_admission = (
                app.state.performance_probe_fixture,
                app.state.service_probe_fixture,
            )
            await sign_in(owner, "fixture-owner")
            for identifier, original in zip(identifiers, (first, second), strict=True):
                retained = await owner.get(f"/api/performance/{identifier}")
                assert retained.status_code == 200 and retained.json()["probe"] == original
            assert reopened.connections == 0 and reopened.requests == () and reopened_admission.requests == ()
        assert reopened.closed and reopened_admission.closed

    asyncio.run(run())
    assert table(isolated_operation_storage, "SELECT count(*) FROM performance_probe_results") == [(2,)]
    assert_private(persisted_text(isolated_operation_storage))


def test_first_service_probe_observes_only_query_on_metadata_established_connection(enabled):
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner, "fixture-owner")
            before = datetime.now(UTC)
            response = await owner.get(SERVICE_ENDPOINT, params={"probe": SERVICE_KEY})
            after = datetime.now(UTC)
            assert response.status_code == 200 and response.json()["returned_count"] == 0
            assert_native_result(response.json(), PREFIXES[2:], before, after)
            network = response.json()["network_phases"]
            assert network["status"] == "partial" and network["issues"] == ["unobserved_phases"]
            peer = app.state.performance_probe_fixture
            assert peer.connections == 1 and [request.path for request in peer.requests] == [
                SERVICE_LAYER_PATH,
                SERVICE_QUERY_PATH,
            ]
            assert len(app.state.service_probe_fixture.requests) == 3
        assert peer.closed and peer.active_handlers == 0

    asyncio.run(run())


def test_reader_arcgis_query_failure_preserves_native_transport_and_session_with_owner_404(
    enabled, isolated_operation_storage
):
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner, browser(app) as reader:
            await sign_in(owner, "fixture-owner")
            await sign_in(reader, "fixture-reader")
            owned = await owner.get(SERVICE_ENDPOINT, params={"probe": SERVICE_KEY})
            identifier = owned.headers["x-console-trace-id"]
            assert (await reader.get(f"/api/performance/{identifier}")).status_code == 404
            before = datetime.now(UTC)
            response = await reader.get(SERVICE_ENDPOINT, params={"probe": SERVICE_KEY})
            after = datetime.now(UTC)
            assert response.status_code == 200
            result = response.json()
            assert (
                result["status"],
                result["http_status"],
                result["arcgis_code"],
                result["error_class"],
                result["returned_count"],
            ) == (
                "failed",
                200,
                400,
                "PORTAL_API_ERROR",
                None,
            )
            assert_native_result(result, PREFIXES[2:], before, after)
            retained = await reader.get(f"/api/performance/{response.headers['x-console-trace-id']}")
            assert retained.status_code == 200 and retained.json()["probe"] == result
            assert retained.json()["status"] == "succeeded"
            assert retained.json()["steps"][-1]["error_class"] == "PORTAL_API_ERROR"
            assert (await reader.get("/api/auth/session")).json()["state"] == "authenticated"
            assert_private(response.text + retained.text)
            peer = app.state.performance_probe_fixture
            assert [request.actor for request in peer.requests] == [
                "fixture-owner",
                "fixture-owner",
                "fixture-reader",
                "fixture-reader",
            ]
            assert peer.connections == 1
        assert peer.closed and peer.active_handlers == 0

    asyncio.run(run())
    assert_private(persisted_text(isolated_operation_storage))


@pytest.mark.parametrize("flag", [None, "false", "TRUE"])
def test_default_off_and_nonexact_flags_leave_old_portal_peer_and_catalog_behavior_unchanged(
    monkeypatch, flag
):
    if flag is None:
        monkeypatch.delenv("CONSOLE_FIXTURE_SERVICE_PROBES", raising=False)
    else:
        monkeypatch.setenv("CONSOLE_FIXTURE_SERVICE_PROBES", flag)
    monkeypatch.setattr(FixturePerformanceProbes, "PROBE_SECONDS", 0.01)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            assert app.state.service_probe_fixture is None
            await sign_in(owner, "fixture-owner")
            assert (await owner.get(CATALOG)).json() == []
            sources = (await owner.get("/api/monitoring/sources")).json()
            assert SOURCE_KEY not in {source["key"] for source in sources}
            assert (await owner.get(SERVICE_ENDPOINT, params={"probe": SERVICE_KEY})).status_code == 422
            assert (await owner.get(SERVER_ENDPOINT, params={"source": SOURCE_KEY})).status_code == 422
            peer = app.state.performance_probe_fixture
            assert peer.requests == () and peer.connections == 0
            information = await owner.get("/api/performance/probes/portal-information")
            search = await owner.get("/api/performance/probes/portal-search")
            assert information.status_code == search.status_code == 200
            assert information.json()["status"] == search.json()["status"] == "completed"
            assert [request.path for request in peer.requests] == [
                "/portal/sharing/rest",
                "/portal/sharing/rest/search",
            ]
            assert peer.connections == 1
        assert peer.closed and peer.active_handlers == 0

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["server", "query"])
def test_actual_asgi_cancellation_during_owned_tls_answer_withholds_payload_and_cleans_handlers(
    enabled, monkeypatch, isolated_operation_storage, stage
):
    monkeypatch.setattr(FixturePerformanceProbes, "PROBE_SECONDS", 0.3)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner, "fixture-owner")
            path = SERVER_ENDPOINT if stage == "server" else SERVICE_ENDPOINT
            params = {"source": SOURCE_KEY} if stage == "server" else {"probe": SERVICE_KEY}
            expected = SERVER_INFO_PATH if stage == "server" else SERVICE_QUERY_PATH
            peer, admission = app.state.performance_probe_fixture, app.state.service_probe_fixture
            task = asyncio.create_task(owner.get(path, params=params))
            try:
                async with asyncio.timeout(3):
                    while not any(request.path == expected for request in peer.requests):
                        await asyncio.sleep(0.001)
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                assert app.state.operations.database._engine.pool.checkedout() == 0
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        assert peer.closed and peer.active_handlers == 0 and admission.closed

    asyncio.run(run())
    assert table(isolated_operation_storage, "SELECT count(*) FROM performance_probe_results") == [(0,)]
    assert table(isolated_operation_storage, "SELECT status FROM traces") == [("interrupted",)]
    assert_private(persisted_text(isolated_operation_storage))


@pytest.mark.parametrize(
    "invalid", ["path", "query", "layer", "portal-credential", "information-credential", "cookie"]
)
def test_opt_in_owned_peer_refuses_unfixed_query_paths_and_credentials_without_retaining_headers(invalid):
    async def run():
        async with FixturePerformanceProbes(service_probes=True) as peer:
            port = urlsplit(peer.server_url).port
            reader, writer = await asyncio.open_connection(
                "127.0.0.1", port, ssl=trusted_probe_context(), server_hostname="localhost"
            )
            path = SERVICE_QUERY_PATH
            query = {"f": "json", "where": "1=0", "returnCountOnly": "true", "returnGeometry": "false"}
            credential = f"{SERVER_CREDENTIAL_PREFIX}fixture-owner"
            extra = ""
            if invalid == "path":
                path = "/server/rest/services/Synthetic/Unfixed/FeatureServer/0/query"
            elif invalid == "query":
                query["where"] = "1=1"
            elif invalid == "layer":
                path = SERVICE_LAYER_PATH.removesuffix("0") + "1"
                query = {"f": "json"}
            elif invalid == "portal-credential":
                credential = "synthetic-fixture-owner"
            else:
                path, query = SERVER_INFO_PATH, {"f": "json"}
                if invalid == "cookie":
                    credential = None
                    extra = "Cookie: synthetic-private-cookie\r\n"
            authorization = f"X-Esri-Authorization: Bearer {credential}\r\n" if credential is not None else ""
            writer.write(
                (
                    f"GET {path}?{urlencode(query)} HTTP/1.1\r\nHost: localhost:{port}\r\n{authorization}{extra}\r\n"
                ).encode("ascii")
            )
            await asyncio.wait_for(writer.drain(), timeout=2)
            assert await asyncio.wait_for(reader.read(), timeout=2) == b""
            writer.close()
            await asyncio.wait_for(writer.wait_closed(), timeout=2)
            assert peer.refusals == 1 and peer.requests == ()
        assert peer.closed and peer.active_handlers == 0

    asyncio.run(run())


def test_service_preview_preserves_original_usage_comparison_namespace_and_collectors(enabled, monkeypatch):
    monkeypatch.setenv("CONSOLE_FIXTURE_USAGE_COMPARISON", "true")
    start = completed_hour_start()
    monkeypatch.setattr("tests.fixture_usage_comparison.completed_hour_start", lambda now=None: start)
    app = ui_fixture.app

    async def run():
        async with app.router.lifespan_context(app), browser(app) as owner:
            await sign_in(owner, "fixture-owner")
            reports = await owner.get("/api/monitoring/reports", params={"source": SERVER["key"]})
            assert reports.status_code == 200 and len(reports.json()["reports"]) == 2
            comparison = await owner.get(
                "/api/monitoring/history/comparison",
                params={
                    "source": SERVER["key"],
                    "report_ref": COMPARISON_REPORT_REF,
                    "resource_ref": COMPARISON_RESOURCE_REF,
                    "hour_start": start.isoformat(),
                },
            )
            assert (
                comparison.status_code == 200 and comparison.json()["comparison_availability"] == "available"
            )
            assert comparison.json()["baseline"]["sample_count"] == 10
            assert comparison.json()["selected"]["value_seconds"] == pytest.approx(2.1)
            assert app.state.performance_probe_fixture.requests == ()
            assert app.state.service_probe_fixture.requests == ()
            assert [target.key for target in app.state.connections._inventory_registry.servers] == [
                SERVER["key"]
            ]
            assert (await owner.get("/api/monitoring/collector-status")).json()["available"] is True
            assert (await owner.get("/api/content")).json()["total"] == 8

    asyncio.run(run())
