import asyncio

import httpx
import pytest

from app.clients.sharing import SharingClient
from app.content.extractor import ReferenceExtractor
from app.content.service import ContentService
from app.core.config import Settings
from app.dependencies.service import DependencyService
from app.main import create_app

A, B, C = "a" * 32, "b" * 32, "c" * 32
PORTAL = "https://example.test/portal"


def item(item_id, sharing):
    return {
        "id": item_id,
        "title": f"Item {item_id[0]}",
        "type": "Web Map",
        "owner": "owner",
        "access": sharing,
    }


def service(http):
    return DependencyService(ContentService(SharingClient(http, PORTAL), ReferenceExtractor(PORTAL)))


@pytest.mark.parametrize(
    ("parent", "child", "state", "reason"),
    [
        ("public", "public", "compatible", "public_dependency"),
        ("org", "public", "compatible", "public_dependency"),
        ("private", "public", "compatible", "public_dependency"),
        ("shared", "public", "compatible", "public_dependency"),
        ("org", "org", "compatible", "organization_dependency"),
        ("public", "org", "review", "public_audience_gap"),
        ("public", "private", "review", "public_audience_gap"),
        ("public", "shared", "review", "public_audience_gap"),
        ("org", "private", "review", "organization_audience_gap"),
        ("org", "shared", "review", "organization_audience_gap"),
        ("shared", "shared", "unknown", "group_or_private_audience"),
        ("shared", "org", "unknown", "group_or_private_audience"),
        ("private", "private", "unknown", "group_or_private_audience"),
        ("private", "org", "unknown", "group_or_private_audience"),
        ("public", "unreported", "unknown", "metadata_unavailable"),
        ("unreported", "public", "unknown", "metadata_unavailable"),
    ],
)
def test_actual_item_reads_compare_broad_audiences_only(parent, child, state, reason):
    async def run():
        calls = []

        def peer(request):
            calls.append(request)
            assert request.method == "GET" and request.url.host == "example.test"
            path = request.url.path
            if path.endswith(f"/{A}/data"):
                return httpx.Response(200, json={"webmap": B})
            if path.endswith("/data"):
                return httpx.Response(200, json={})
            return httpx.Response(200, json=item(B, child) if path.endswith(B) else item(A, parent))

        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            report = await service(http).inspect(A)
        assert [row.model_dump() for row in report.sharing_checks] == [
            {"source": A, "target": B, "state": state, "reason": reason}
        ]
        assert len(calls) == 4  # Only existing item metadata/configuration reads.
        assert "sharing_blocks" not in report.model_dump_json()

    asyncio.run(run())


def test_api_preserves_duplicate_paths_cycles_unavailable_and_external_unknowns():
    async def run():
        calls = []

        def peer(request):
            calls.append(request)
            assert request.url.host == "example.test"
            path = request.url.path
            if path.endswith(f"/{A}/data"):
                return httpx.Response(200, json={"first": {"itemId": B}, "second": {"itemId": B}})
            if path.endswith(f"/{B}/data"):
                return httpx.Response(
                    200,
                    json={
                        "webmap": A,
                        "missing": {"itemId": C},
                        "layer": {"url": "https://external.test/FeatureServer?token=synthetic-secret"},
                    },
                )
            if path.endswith(C):
                return httpx.Response(200, json={"error": {"code": 403, "message": "private-detail"}})
            return httpx.Response(200, json=item(B, "org") if path.endswith(B) else item(A, "public"))

        app = create_app(Settings(_env_file=None))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http,
        ):
            app.state.dependency_service = service(http)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
            ) as browser:
                response = await browser.get(f"/api/dependencies/{A}")
                assert response.status_code == 200
                assert response.headers["cache-control"] == "no-store"
                body = response.json()
                assert len(body["edges"]) == 5 and len(body["sharing_checks"]) == 4
                checks = {(row["source"], row["target"]): row for row in body["sharing_checks"]}
                assert checks[A, B]["reason"] == "public_audience_gap"
                assert checks[B, A]["reason"] == "public_dependency"
                assert checks[B, C]["state"] == "unknown"
                external = next(key for key in checks if key[1].startswith("url:"))
                assert checks[external]["reason"] == "metadata_unavailable"
                assert len(calls) == 5
                assert "synthetic-secret" not in response.text and "private-detail" not in response.text
                assert (await browser.post(f"/api/dependencies/{A}")).status_code == 405
                assert (await browser.get("/api/dependencies/not-an-id")).status_code == 422
                assert len(calls) == 5

    asyncio.run(run())


@pytest.mark.parametrize("failure_at", ["root", "child"])
def test_unrelated_timeout_error_is_not_published_as_graph_budget_partial(failure_at):
    async def run():
        calls = []

        def peer(request):
            calls.append(request.url.path)
            path = request.url.path
            target = A if failure_at == "root" else B
            if path.endswith(f"/{target}"):
                raise TimeoutError("synthetic-raw-secret private-host.test unrelated failure")
            if path.endswith(f"/{A}/data"):
                return httpx.Response(200, json={"webmap": B})
            if path.endswith("/data"):
                return httpx.Response(200, json={})
            return httpx.Response(200, json=item(A, "public"))

        app = create_app(Settings(_env_file=None))
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http,
        ):
            app.state.dependency_service = service(http)
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, raise_app_exceptions=False),
                base_url="http://127.0.0.1",
            ) as client:
                response = await client.get(f"/api/dependencies/{A}")
                assert response.status_code == 500, response.text
                assert response.json() == {
                    "detail": "The Console could not complete this request. Try again or inspect the server logs.",
                    "code": "CONSOLE_INTERNAL",
                }
                for private in ("synthetic-raw-secret", "private-host.test", "time budget"):
                    assert private not in response.text
            assert len(calls) == (1 if failure_at == "root" else 3)

    asyncio.run(run())


def test_timeout_keeps_observed_pair_and_does_not_clear_unverified_link(monkeypatch):
    async def run():
        cancelled = asyncio.Event()

        async def peer(request):
            path = request.url.path
            if path.endswith(f"/{A}/data"):
                return httpx.Response(200, json={"layers": [{"itemId": B}, {"itemId": C}]})
            if path.endswith(C):
                try:
                    await asyncio.Event().wait()
                finally:
                    cancelled.set()
            return httpx.Response(
                200, json={} if path.endswith("/data") else item(B if path.endswith(B) else A, "public")
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            dependencies = service(http)
            monkeypatch.setattr(dependencies, "INSPECTION_SECONDS", 0.02)
            report = await dependencies.inspect(A)
        assert report.truncated and report.warnings and cancelled.is_set()
        checks = {row.target: row for row in report.sharing_checks}
        assert checks[B].state == "compatible"
        assert checks[C].state == "unknown"

    asyncio.run(run())
