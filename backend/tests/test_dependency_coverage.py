"""Reference coverage on dependency reports: inspected vs unavailable vs unverified."""

import asyncio

import httpx

from app.clients.sharing import SharingClient
from app.content.extractor import ReferenceExtractor
from app.content.service import ContentService
from app.dependencies.service import DependencyService
from tests.test_content import A

B, C = "b" * 32, "c" * 32
PORTAL = "https://example.test/portal"


def item(item_id, sharing="public"):
    return {
        "id": item_id,
        "title": f"Item {item_id[0]}",
        "type": "Web Map",
        "owner": "owner",
        "access": sharing,
    }


def service(http):
    return DependencyService(ContentService(SharingClient(http, PORTAL), ReferenceExtractor(PORTAL)))


def run(peer):
    async def inner():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await service(http).inspect(A)

    return asyncio.run(inner())


def test_coverage_counts_observed_unavailable_and_unverified_references():
    def peer(request):
        path = request.url.path
        if path.endswith(f"/{A}/data"):
            return httpx.Response(
                200,
                json={
                    "operationalLayers": [
                        {"itemId": B},
                        {"url": "https://service.test/S/FeatureServer/0"},
                    ]
                },
            )
        if path.endswith(B):
            return httpx.Response(200, json={"error": {"code": 400, "message": "private-native-message"}})
        if path.endswith("/data"):
            return httpx.Response(200, json={})
        return httpx.Response(200, json=item(A))

    report = run(peer)
    assert report.coverage.model_dump() == {
        "references": 2,
        "inspected": 0,
        "unavailable": 1,
        "unverified": 1,
        "complete": False,
    }
    assert "private-native-message" not in report.model_dump_json()


def test_coverage_is_complete_when_every_reference_was_inspected():
    def peer(request):
        path = request.url.path
        if path.endswith(f"/{A}/data"):
            return httpx.Response(200, json={"webmap": B})
        if path.endswith("/data"):
            return httpx.Response(200, json={})
        return httpx.Response(200, json=item(B) if path.endswith(B) else item(A))

    report = run(peer)
    assert report.coverage.model_dump() == {
        "references": 1,
        "inspected": 1,
        "unavailable": 0,
        "unverified": 0,
        "complete": True,
    }


def test_coverage_is_empty_and_complete_for_an_item_without_references():
    def peer(request):
        return httpx.Response(200, json=item(A, "private") if not request.url.path.endswith("/data") else {})

    report = run(peer)
    assert report.coverage.model_dump() == {
        "references": 0,
        "inspected": 0,
        "unavailable": 0,
        "unverified": 0,
        "complete": True,
    }


def test_coverage_is_incomplete_when_inspection_was_bounded():
    async def inner():
        def peer(request):
            path = request.url.path
            if path.endswith(f"/{A}/data"):
                return httpx.Response(200, json={"webmap": B})
            if path.endswith(f"/{B}/data"):
                return httpx.Response(200, json={"webmap": C})
            if path.endswith("/data"):
                return httpx.Response(200, json={})
            return httpx.Response(
                200, json=item(C) if path.endswith(C) else item(B) if path.endswith(B) else item(A)
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            return await service(http).inspect(A, max_depth=1)

    report = asyncio.run(inner())
    assert report.truncated is True
    # B was inspected; C was never reached within the depth bound, so it is not counted at all.
    assert report.coverage.model_dump() == {
        "references": 1,
        "inspected": 1,
        "unavailable": 0,
        "unverified": 0,
        "complete": False,
    }
