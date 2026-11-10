"""Fixed Sharing client/service and API metadata checks with synthetic HTTP only."""

import asyncio
import json

import httpx
import pytest

from app.core.config import Settings
from app.main import create_app
from tests.test_content import A, item, services

FIELDS = ("title", "tags", "summary", "description", "thumbnail", "credits", "terms")
PRIVATE = "private-content-value-not-for-browser"


@pytest.mark.parametrize(
    ("metadata", "expected"),
    [
        (
            {
                "tags": ["planning"],
                "snippet": PRIVATE,
                "description": f"<script>{PRIVATE}</script>",
                "thumbnail": f"https://uncontacted.test/{PRIVATE}.png",
                "accessInformation": PRIVATE,
                "licenseInfo": PRIVATE,
            },
            ["provided"] * 7,
        ),
        (
            {
                "title": "  ",
                "tags": [],
                "snippet": "",
                "description": None,
                "thumbnail": "\t",
                "accessInformation": " ",
                "licenseInfo": None,
            },
            ["missing"] * 7,
        ),
        ({}, ["provided", "provided", "unknown", "unknown", "unknown", "unknown", "unknown"]),
        (
            {
                "tags": ["valid", 7],
                "snippet": {"raw": PRIVATE},
                "description": [PRIVATE],
                "thumbnail": False,
                "accessInformation": 5,
                "licenseInfo": {"password": PRIVATE},
            },
            ["provided", "unknown", "unknown", "unknown", "unknown", "unknown", "unknown"],
        ),
        (
            {"tags": ["tag"] * 51},
            ["provided", "unknown", "unknown", "unknown", "unknown", "unknown", "unknown"],
        ),
        (
            {"tags": ["valid", " "]},
            ["provided", "unknown", "unknown", "unknown", "unknown", "unknown", "unknown"],
        ),
    ],
)
def test_presence_does_not_export_or_fetch_raw_metadata(metadata, expected):
    async def run():
        calls = []

        def peer(request):
            calls.append(request)
            assert request.method == "GET" and request.url.path == f"/portal/sharing/rest/content/items/{A}"
            return httpx.Response(
                200, json={**item(item_type="Feature Service"), **metadata, "password": PRIVATE}
            )

        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            detail = await services(http)[1].detail(A)
            assert [(c.field, c.state) for c in detail.metadata_checks] == list(
                zip(FIELDS, expected, strict=True)
            )
            assert PRIVATE not in detail.model_dump_json()
            assert len(calls) == 1 and detail.data_status == "not_applicable"

    asyncio.run(run())


def test_existing_no_store_get_returns_checks_without_changing_route_authority():
    async def run():
        app = create_app(Settings(_env_file=None))
        calls = []

        def peer(request):
            calls.append(request)
            return httpx.Response(200, json=item(item_type="Feature Service"))

        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(transport=httpx.MockTransport(peer)) as outbound,
        ):
            app.state.content_service = services(outbound)[1]
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
            ) as browser:
                result = await browser.get(f"/api/content/{A}")
                assert result.status_code == 200 and result.headers["cache-control"] == "no-store"
                assert len(result.json()["metadata_checks"]) == 7
                assert (await browser.post(f"/api/content/{A}")).status_code == 405
                assert (await browser.get("/api/content/invalid")).status_code == 422
                assert len(calls) == 1

    asyncio.run(run())


async def projected_native_metadata(metadata: dict):
    """Real HTTP decoding and response projection; only the fixed metadata exchange is synthetic."""
    app = create_app(Settings(_env_file=None))
    calls = []
    raw = json.dumps({**item(item_type="Feature Service"), **metadata}, ensure_ascii=True).encode("ascii")

    def peer(request):
        calls.append(request)
        return httpx.Response(200, content=raw, headers={"Content-Type": "application/json"})

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.MockTransport(peer)) as outbound,
    ):
        app.state.content_service = services(outbound)[1]
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1"
        ) as browser:
            response = await browser.get(f"/api/content/{A}")
    assert [(request.method, request.url.path) for request in calls] == [
        ("GET", f"/portal/sharing/rest/content/items/{A}")
    ]
    return response


@pytest.mark.parametrize("field", ["title", "type", "owner"])
def test_escaped_non_scalar_required_item_metadata_is_refused_safely(field):
    response = asyncio.run(projected_native_metadata({field: f"invalid-native-{chr(0xD800)}"}))
    assert (response.status_code, response.json()["code"]) == (502, "INVALID_RESPONSE")
    assert set(response.json()) == {"detail", "code"}
    assert "invalid-native-" not in response.text


def test_non_scalar_optional_item_metadata_stays_unknown_without_export_or_fetch():
    malformed = f"invalid-native-{chr(0xDC00)}"
    response = asyncio.run(
        projected_native_metadata(
            {
                "tags": ["valid", malformed],
                "url": f"https://uncontacted.test/{malformed}/FeatureServer",
                **dict.fromkeys(
                    ("snippet", "description", "thumbnail", "accessInformation", "licenseInfo"), malformed
                ),
            }
        )
    )
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["item"]["tags"] == ["valid"] and body["item"]["url"] is None
    assert body["references"] == []
    assert {check["field"]: check["state"] for check in body["metadata_checks"]} == {
        "title": "provided",
        **dict.fromkeys(FIELDS[1:], "unknown"),
    }
    assert "invalid-native-" not in response.text and "uncontacted.test" not in response.text


def test_valid_escaped_astral_item_text_keeps_its_exact_value_and_presence():
    title = "\U0001f310" * 1024
    metadata = {
        "title": title,
        "tags": ["\U0001f680"],
        **dict.fromkeys(
            ("snippet", "description", "thumbnail", "accessInformation", "licenseInfo"), "\U0001f310"
        ),
    }
    response = asyncio.run(projected_native_metadata(metadata))
    assert response.status_code == 200
    body = response.json()
    assert body["item"]["title"] == title and body["item"]["tags"] == ["\U0001f680"]
    assert [check["state"] for check in body["metadata_checks"]] == ["provided"] * 7
