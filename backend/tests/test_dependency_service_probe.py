"""Dependency inspection probes service addresses with no matching Portal item."""

import asyncio
from collections.abc import Callable

import httpx

from app.clients.sharing import SharingClient
from app.content.extractor import ReferenceExtractor
from app.content.models import DependencyNode, DependencyReport
from app.content.service import ContentService
from app.dependencies.probe_service import ServiceAddressProbe
from app.dependencies.service import DependencyService
from tests.test_content import A, item

B = "b" * 32
PORTAL = "https://example.test/portal"
EXTERNAL = "https://services.test/World_Imagery/MapServer"


async def _public(_host: str) -> list[str] | None:
    return ["93.184.216.34"]


def service(http: httpx.AsyncClient, probe: bool = True) -> DependencyService:
    return DependencyService(
        ContentService(SharingClient(http, PORTAL), ReferenceExtractor(PORTAL)),
        probe=ServiceAddressProbe(http, resolver=_public) if probe else None,
    )


def run(peer: Callable[[httpx.Request], httpx.Response], probe: bool = True) -> DependencyReport:
    async def inner() -> DependencyReport:
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await service(http, probe).inspect(A)

    return asyncio.run(inner())


def url_node(report: DependencyReport) -> DependencyNode:
    return next(node for node in report.nodes if node.kind == "url")


def test_probed_external_address_is_observed_and_counted_as_inspected() -> None:
    def peer(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith(f"/{A}/data"):
            return httpx.Response(
                200,
                json={
                    "operationalLayers": [
                        {"itemId": B},
                        {"url": EXTERNAL},
                    ]
                },
            )
        if path.endswith("/data"):
            return httpx.Response(200, json={})
        if "services.test" in str(request.url):
            return httpx.Response(200, json={"currentVersion": 10.81})
        return httpx.Response(200, json=item(B) if path.endswith(B) else item(A))

    report = run(peer)
    node = url_node(report)
    assert node.state == "observed"
    assert node.message == "Service address answered when checked."
    assert report.coverage.model_dump() == {
        "references": 2,
        "inspected": 2,
        "unavailable": 0,
        "unverified": 0,
        "complete": True,
    }


def test_probed_external_address_that_does_not_answer_is_unavailable() -> None:
    def peer(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith(f"/{A}/data"):
            return httpx.Response(200, json={"operationalLayers": [{"url": EXTERNAL}]})
        if path.endswith("/data"):
            return httpx.Response(200, json={})
        if "services.test" in str(request.url):
            return httpx.Response(500, json={})
        return httpx.Response(200, json=item(A))

    report = run(peer)
    node = url_node(report)
    assert node.state == "unavailable"
    assert "server error" in node.message
    assert report.coverage.unverified == 0
    assert report.coverage.unavailable == 1


def test_without_a_probe_url_nodes_stay_unverified() -> None:
    def peer(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith(f"/{A}/data"):
            return httpx.Response(200, json={"operationalLayers": [{"url": EXTERNAL}]})
        if path.endswith("/data"):
            return httpx.Response(200, json={})
        return httpx.Response(200, json=item(A))

    report = run(peer, probe=False)
    node = url_node(report)
    assert node.state == "unverified"
    assert report.coverage.unverified == 1
