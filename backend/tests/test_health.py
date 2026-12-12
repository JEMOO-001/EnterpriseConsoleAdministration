import asyncio

import httpx
import pytest
from pydantic import ValidationError

from app.clients.portal import PORTAL_PROBES, PortalClient
from app.core.config import Settings
from app.health.models import HealthStatus
from app.health.service import HealthService
from app.main import create_app


def run_probe(handler, probe_index=0):
    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            portal = PortalClient(http, "https://example.test/portal", 30000)
            return await portal.probe(PORTAL_PROBES[probe_index])

    return asyncio.run(run())


def test_successful_portal_probe():
    result = run_probe(lambda request: httpx.Response(200, json={"status": "success"}))
    assert result.status == HealthStatus.HEALTHY
    assert result.http_status == 200
    assert result.duration_ms >= 0


@pytest.mark.parametrize("code", [401, 403, 498, 499])
def test_http_200_arcgis_auth_error_is_not_healthy(code):
    result = run_probe(
        lambda request: httpx.Response(200, json={"error": {"code": code, "message": "sensitive-detail"}})
    )
    assert result.status == HealthStatus.UNKNOWN
    assert result.error_class == "AUTH_REQUIRED"
    assert "sensitive-detail" not in result.model_dump_json()


@pytest.mark.parametrize("status", [401, 403, 404, 302])
def test_permission_missing_route_and_redirect_are_unknown(status):
    result = run_probe(lambda request: httpx.Response(status))
    assert result.status == HealthStatus.UNKNOWN


def test_http_server_failure_is_endpoint_down():
    result = run_probe(lambda request: httpx.Response(503, text="<html>Unavailable</html>"))
    assert result.status == HealthStatus.DOWN
    assert result.error_class == "HTTP_SERVER"


@pytest.mark.parametrize("body", ["<html>Sign in</html>", "[]", "{}"])
def test_unexpected_response_is_not_healthy(body):
    result = run_probe(lambda request: httpx.Response(200, text=body))
    assert result.status == HealthStatus.UNKNOWN


def test_connection_failure_is_unknown():
    def handler(request):
        raise httpx.ConnectError("TLS detail must not reach the browser", request=request)

    result = run_probe(handler)
    assert result.status == HealthStatus.UNKNOWN
    assert result.error_class == "CONNECTION"
    assert "TLS detail" not in result.model_dump_json()


def test_timeout_is_unknown():
    def handler(request):
        raise httpx.ReadTimeout("Timed out", request=request)

    assert run_probe(handler).error_class == "TIMEOUT"


@pytest.mark.parametrize(
    "body",
    [{"authInfo": {"isTokenBasedSecurity": True}}, {"currentVersion": 11.4}, {"currentVersion": "11.4"}],
)
def test_sharing_info_shape_is_recognized(body):
    result = run_probe(lambda request: httpx.Response(200, json=body), 1)
    assert result.status == HealthStatus.HEALTHY


@pytest.mark.parametrize(
    "body",
    [
        {"currentVersion": None},
        {"currentVersion": True},
        {"currentVersion": "Sign in"},
        {"authInfo": "Sign in"},
        {"authInfo": {}},
        {"authInfo": {"isTokenBasedSecurity": "true"}},
        {"currentVersion": 11.4, "authInfo": None},
    ],
)
def test_malformed_sharing_info_is_unknown(body):
    result = run_probe(lambda request: httpx.Response(200, json=body), 1)
    assert result.status == HealthStatus.UNKNOWN
    assert result.error_class == "INVALID_RESPONSE"


def test_concurrent_overviews_share_a_single_probe_cycle():
    async def run():
        calls = []

        async def handler(request):
            calls.append(request.url.path)
            await asyncio.sleep(0)
            body = (
                {"status": "success"}
                if request.url.path.endswith("healthCheck")
                else {"currentVersion": 11.4}
            )
            return httpx.Response(200, json=body)

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            settings = Settings(_env_file=None, portal_url="https://example.test/portal")
            service = HealthService(PortalClient(http, settings.portal_url, 30000), settings)
            first, second = await asyncio.gather(service.overview(), service.overview())
            assert first.trace_id == second.trace_id
            assert first.status == HealthStatus.HEALTHY
            assert len(calls) == 2

    asyncio.run(run())


def test_manual_refresh_bypasses_cache_with_a_minimum_interval(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("app.health.service.monotonic", lambda: clock[0])

    async def run():
        calls = []

        async def handler(request):
            calls.append(request.url.path)
            await asyncio.sleep(0)
            return httpx.Response(200, json={"status": "success", "currentVersion": 11.4})

        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
            settings = Settings(_env_file=None, portal_url="https://example.test/portal")
            service = HealthService(PortalClient(http, settings.portal_url, 30000), settings)
            first = await service.overview()
            clock[0] += 4
            assert (await service.overview(refresh=True)).trace_id == first.trace_id
            clock[0] += 2
            assert (await service.overview()).trace_id == first.trace_id
            refreshed, coalesced = await asyncio.gather(
                service.overview(refresh=True), service.overview(refresh=True)
            )
            assert refreshed.trace_id != first.trace_id
            assert coalesced.trace_id == refreshed.trace_id
            assert len(calls) == 4
            assert (refreshed.refresh_available_at - refreshed.checked_at).total_seconds() == 5
            clock[0] += 31
            assert (await service.overview()).trace_id != refreshed.trace_id
            assert len(calls) == 6

    asyncio.run(run())


@pytest.mark.parametrize(
    "url",
    [
        "http://example.test/portal",
        "https://user:pass@example.test/portal",
        "https://example.test/portal?token=secret",
    ],
)
def test_portal_config_rejects_unsafe_base_urls(url):
    with pytest.raises(ValidationError):
        Settings(_env_file=None, portal_url=url)


def test_portal_token_format_is_validated_at_startup():
    # A malformed CLI token is rejected at startup, like the collector token,
    # instead of failing closed at first CLI use.
    with pytest.raises(ValidationError):
        Settings(_env_file=None, portal_token="has a space")
    # An empty value means unconfigured, not a malformed token.
    # A non-ASCII token is malformed too: Portal tokens are printable ASCII.
    with pytest.raises(ValidationError):
        Settings(_env_file=None, portal_token="caf\u00e9-token")
    assert Settings(_env_file=None, portal_token="").portal_token is None
    assert Settings(_env_file=None, portal_token="ok-token-123").portal_token is not None
    assert Settings(_env_file=None).portal_token is None


def test_api_uses_injected_service_and_security_headers(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr("app.health.service.monotonic", lambda: clock[0])

    async def run():
        app = create_app(Settings(_env_file=None))

        async def handler(request):
            return httpx.Response(200, json={"status": "success", "currentVersion": 11.4})

        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http,
        ):
            app.state.health_service = HealthService(
                PortalClient(http, "https://example.test/portal", 30000), Settings(_env_file=None)
            )
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
            ) as client:
                response = await client.get("/api/health/overview")
                assert response.status_code == 200
                # GZipMiddleware compresses API JSON over the 1000-byte minimum:
                # the client still parses the same JSON after decoding.
                compressed = await client.get("/api/health/overview", headers={"Accept-Encoding": "gzip"})
                assert compressed.status_code == 200
                assert compressed.headers["content-encoding"] == "gzip"
                assert compressed.json() == response.json()
                assert response.json()["read_only"] is True
                assert response.json()["status"] == "healthy"
                assert response.headers["cache-control"] == "no-store"
                assert response.headers["x-content-type-options"] == "nosniff"
                assert response.headers["content-security-policy"] == (
                    "default-src 'self'; script-src 'self'; style-src 'self'; "
                    "img-src 'self'; font-src 'self'; connect-src 'self'; "
                    "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
                )
                clock[0] += 6
                # A forced refresh is a signed-in action: the unauthenticated
                # caller gets 403, while the cached read above stays public.
                # Signed-in refresh still returns 200 (see test_operations_readiness).
                refreshed = await client.get("/api/health/overview?refresh=true")
                assert refreshed.status_code == 403
                assert refreshed.json()["code"] == "SIGN_IN_REQUIRED"
                assert (await client.post("/api/health/overview")).status_code == 405
                assert (await client.get("/api/system/self-health")).json()["status"] == "ok"
                assert (
                    await client.get("/api/system/self-health", headers={"host": "untrusted.example"})
                ).status_code == 400

    asyncio.run(run())
