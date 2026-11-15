"""Content validation: metadata, configuration, and reference resolution, synthetic HTTP only."""

import asyncio

import httpx

from app.content.validation import ContentValidationService
from tests.test_content import A, item, services

B, C = "b" * 32, "c" * 32
FULL_METADATA = {
    "snippet": "A short summary.",
    "description": "A longer description.",
    "thumbnail": "thumbnail.png",
    "accessInformation": "Credits.",
    "licenseInfo": "Terms.",
}
PRIVATE = "private-content-value-not-for-browser"


def peer_for(*, config, items=None, missing_tags=False):
    """Fake Portal: item A with full metadata and `config`, plus the given extra items."""
    bodies = {A: {**item(), **FULL_METADATA, "password": PRIVATE}}
    if missing_tags:
        bodies[A]["tags"] = []
    bodies.update(items or {})

    def peer(request):
        path = request.url.path
        if path.endswith(f"/{A}/data"):
            return httpx.Response(200, json=config)
        item_id = path.rsplit("/", 1)[-1]
        if item_id in bodies:
            return httpx.Response(200, json=bodies[item_id])
        return httpx.Response(200, json={"error": {"code": 400, "message": "private-native-message"}})

    return peer


async def validate(config, **kwargs):
    async with httpx.AsyncClient(transport=httpx.MockTransport(peer_for(config=config, **kwargs))) as http:
        _, content, *_ = services(http)
        return await ContentValidationService(content).validate(A)


def test_full_web_map_with_resolved_reference_is_ok():
    report = asyncio.run(validate({"operationalLayers": [{"itemId": B}]}, items={B: item(B)}))
    assert report.verdict == "ok"
    assert report.references_total == 1
    assert (report.references_resolved, report.references_broken, report.references_unverified) == (1, 0, 0)
    assert all(check.state == "ok" for check in report.checks)
    assert PRIVATE not in report.model_dump_json()


def test_broken_reference_needs_attention():
    report = asyncio.run(validate({"operationalLayers": [{"itemId": C}]}))
    assert report.verdict == "needs_attention"
    assert (report.references_resolved, report.references_broken, report.references_unverified) == (0, 1, 0)
    broken = [check for check in report.checks if check.state == "broken"]
    assert len(broken) == 1 and "could not be read" in broken[0].detail
    assert "private-native-message" not in report.model_dump_json()


def test_missing_tags_needs_attention_but_unknown_metadata_is_only_incomplete():
    missing = asyncio.run(
        validate({"operationalLayers": [{"itemId": B}]}, items={B: item(B)}, missing_tags=True)
    )
    assert missing.verdict == "needs_attention"
    assert [c for c in missing.checks if c.subject == "metadata:tags"][0].state == "attention"

    async def run_unknown():
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(
                lambda request: httpx.Response(
                    200,
                    json=item(item_type="Feature Service") if not request.url.path.endswith("/data") else {},
                )
            )
        ) as http:
            _, content, *_ = services(http)
            return await ContentValidationService(content).validate(A)

    unknown = asyncio.run(run_unknown())
    assert unknown.verdict == "incomplete"
    assert unknown.references_total == 0
    assert [c.state for c in unknown.checks if c.subject.startswith("metadata:")] == [
        "ok",
        "ok",
        "unknown",
        "unknown",
        "unknown",
        "unknown",
        "unknown",
    ]


def test_external_url_reference_is_never_contacted_and_stays_unverified():
    calls = []

    def peer(request):
        calls.append(request)
        return peer_for(
            config={"operationalLayers": [{"url": "https://service.test/S/FeatureServer/0"}]},
        )(request)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            _, content, *_ = services(http)
            return await ContentValidationService(content).validate(A)

    report = asyncio.run(run())
    assert report.verdict == "incomplete"
    assert (report.references_resolved, report.references_broken, report.references_unverified) == (0, 0, 1)
    # Only the configured Portal host was ever contacted.
    assert all(request.url.host == "example.test" for request in calls)


def test_only_ten_item_references_are_resolved():
    ids = [f"{index:032x}" for index in range(11)]
    items = {item_id: item(item_id) for item_id in ids}
    calls = []

    def peer(request):
        calls.append(request)
        return peer_for(config={"layers": [{"itemId": item_id} for item_id in ids]}, items=items)(request)

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            _, content, *_ = services(http)
            return await ContentValidationService(content).validate(A)

    report = asyncio.run(run())
    assert report.references_total == 11
    assert (report.references_resolved, report.references_broken, report.references_unverified) == (
        10,
        0,
        1,
    )
    assert report.verdict == "incomplete"
    # Exactly ten of the eleven distinct references were resolved; the extractor walks the
    # configuration stack, so which one stays unresolved depends on walk order, not list order.
    read_ids = {request.url.path.rsplit("/", 1)[-1] for request in calls}
    assert len(read_ids & set(ids)) == 10


def test_api_returns_validation_without_changing_route_authority(monkeypatch, isolated_operation_storage):
    """Anonymous validation through the real app; the synthetic Portal returns no metadata extras."""
    from tests.operations_support import FakePortal, browser, console, route_outbound

    async def run():
        fake = FakePortal()
        route_outbound(monkeypatch, fake)
        async with console() as app, browser(app) as client:
            result = await client.get(f"/api/content/{A}/validation")
            post = await client.post(f"/api/content/{A}/validation")
            invalid = await client.get("/api/content/invalid/validation")
            return result, post, invalid

    result, post, invalid = asyncio.run(run())
    assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
    body = result.json()
    # The synthetic item has a title and an empty configuration only: metadata is otherwise
    # unknown, so the verdict is incomplete rather than ok.
    assert body["verdict"] == "incomplete" and len(body["checks"]) == 8
    assert post.status_code == 405
    assert invalid.status_code == 422
