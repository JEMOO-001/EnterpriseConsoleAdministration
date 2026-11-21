"""Credential-free service-address probe: verdicts, safety, and fixed reasons."""

import asyncio

import httpx
import pytest

from app.dependencies.probe_service import ServiceAddressProbe

SERVICE = "https://service.test/ArcGIS/rest/services/World/MapServer"
FILE = "https://cdn.test/styles/root.json"


async def public(_host: str) -> list[str] | None:
    return ["93.184.216.34"]


async def unresolvable(_host: str) -> list[str] | None:
    return None


def probe(http, resolver=public):
    return ServiceAddressProbe(http, resolver=resolver)


def run(coro):
    return asyncio.run(coro)


def test_service_url_with_valid_json_is_responding():
    def peer(request):
        assert str(request.url) == SERVICE + "?f=json"
        assert "authorization" not in {key.lower() for key in request.headers}
        assert "cookie" not in {key.lower() for key in request.headers}
        return httpx.Response(200, json={"currentVersion": 10.81})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE)

    result = run(inner())
    assert result.outcome == "responding"
    assert result.reason == "Service address answered when checked."
    assert result.http_status == 200


def test_plain_file_url_is_fetched_without_f_json():
    def peer(request):
        assert str(request.url) == FILE
        return httpx.Response(200, json={"version": 8})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(FILE)

    assert run(inner()).outcome == "responding"


def test_service_error_inside_json_is_blocked():
    def peer(request):
        return httpx.Response(200, json={"error": {"code": 400, "message": "private-native-message"}})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE)

    result = run(inner())
    assert result.outcome == "blocked"
    assert "private-native-message" not in result.reason


def test_server_error_is_blocked_with_a_reason():
    def peer(request):
        return httpx.Response(500, json={})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE)

    result = run(inner())
    assert result.outcome == "blocked"
    assert result.http_status == 500
    assert "server error" in result.reason


def test_not_found_is_blocked():
    def peer(request):
        return httpx.Response(404, json={})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE)

    assert run(inner()).outcome == "blocked"


def test_connect_timeout_is_not_checked_not_blocked():
    """A host the Console never reached is Not checked, not Blocked.

    A connect timeout means no HTTP response was ever received, so the
    Console cannot tell a down service from its own network being unable
    to get out. Painting that Blocked would mark a reachable public
    service red for a Console-side connectivity problem.
    """

    def peer(request):
        raise httpx.ConnectTimeout("slow", request=request)

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE)

    result = run(inner())
    assert result.outcome == "not_checked"
    assert "network or proxy" in result.reason
    assert "does not mean the service is down" in result.reason


def test_read_timeout_is_blocked():
    """A host that was contacted but did not answer in time is Blocked."""

    def peer(request):
        raise httpx.ReadTimeout("slow", request=request)

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE)

    result = run(inner())
    assert result.outcome == "blocked"
    assert "time limit" in result.reason


def test_connection_failure_is_not_checked():
    """A connection the Console could not open is Not checked, not Blocked."""

    def peer(request):
        raise httpx.ConnectError("down", request=request)

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE)

    result = run(inner())
    assert result.outcome == "not_checked"
    assert "network or proxy" in result.reason


def test_proxy_failure_is_not_checked():
    """A proxy failure is the Console's problem, not the service's."""

    def peer(request):
        raise httpx.ProxyError("proxy down", request=request)

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE)

    result = run(inner())
    assert result.outcome == "not_checked"


def test_unresolvable_host_is_not_checked():
    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200))) as http:
            return await probe(http, resolver=unresolvable).probe(SERVICE)

    result = run(inner())
    assert result.outcome == "not_checked"
    assert "could not be resolved" in result.reason


def test_private_literal_address_is_never_contacted():
    seen: list[str] = []

    def peer(request):
        seen.append(str(request.url))
        return httpx.Response(200, json={})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe("http://192.168.1.5/FeatureServer")

    result = run(inner())
    assert result.outcome == "not_checked"
    assert seen == []


def test_loopback_address_is_never_contacted():
    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200))) as http:
            return await probe(http).probe("http://127.0.0.1:6080/arcgis/rest/services/X/MapServer")

    assert run(inner()).outcome == "not_checked"


def test_non_http_scheme_is_not_checked():
    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200))) as http:
            return await probe(http).probe("ftp://service.test/x")

    assert run(inner()).outcome == "not_checked"


def test_redirect_to_a_public_host_is_followed_once():
    def peer(request):
        if "service.test" in str(request.url):
            return httpx.Response(302, headers={"location": "https://other.test/MapServer"})
        return httpx.Response(200, json={"currentVersion": 10.81})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe("https://service.test/MapServer")

    assert run(inner()).outcome == "responding"


def test_redirect_to_a_private_host_is_not_checked():
    def peer(request):
        return httpx.Response(302, headers={"location": "http://10.0.0.9/MapServer"})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe("https://service.test/MapServer")

    assert run(inner()).outcome == "not_checked"


def test_query_and_fragment_are_dropped_before_the_request():
    def peer(request):
        assert str(request.url) == SERVICE + "?f=json"
        return httpx.Response(200, json={"currentVersion": 10.81})

    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await probe(http).probe(SERVICE + "?token=secret#part")

    assert run(inner()).outcome == "responding"
