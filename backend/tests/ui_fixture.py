"""Isolated, explicitly labeled synthetic backend for local browser verification."""

from contextlib import asynccontextmanager

import httpx
from pydantic import SecretStr

from app.access.service import AccessService
from app.clients.portal import PortalClient
from app.clients.sharing import SharingClient
from app.content.extractor import ReferenceExtractor
from app.content.service import ContentService
from app.core.config import Settings
from app.dependencies.service import DependencyService
from app.health.service import HealthService
from app.main import create_app

A, B, C, D, E = (value * 32 for value in "abcde")
PORTAL = "https://fixture.test/portal"
ITEMS = {
    A: {"title": "Fixture application", "type": "Web Experience", "access": "public"},
    B: {"title": "Fixture planning map", "type": "Web Map", "access": "public"},
    D: {"title": "Fixture restricted map", "type": "Web Map", "access": "private"},
    E: {
        "title": "Fixture parcels service",
        "type": "Feature Service",
        "access": "public",
        "url": "https://services.fixture.test/arcgis/rest/services/Parcels/FeatureServer",
    },
}
DATA = {
    A: {"dataSources": {"map": {"itemId": B}, "restricted": {"itemId": D}}},
    B: {"operationalLayers": [{"itemId": E}, {"itemId": C}], "webmap": A},
    D: {},
}


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("healthCheck"):
        return httpx.Response(200, json={"status": "success"})
    if path.endswith("/info"):
        return httpx.Response(200, json={"authInfo": {"isTokenBasedSecurity": True}})
    if path.endswith("/search"):
        query = request.url.params.get("q", "*")
        rows = [
            {"id": key, "owner": "fixture-owner", "modified": 1791380000000, "tags": ["synthetic"], **value}
            for key, value in ITEMS.items()
            if query == "*" or value["title"].lower().find(query.strip("()").lower()) >= 0
        ]
        start, num = int(request.url.params.get("start", 1)), int(request.url.params.get("num", 20))
        selected = rows[start - 1 : start - 1 + num]
        return httpx.Response(
            200,
            json={
                "results": selected,
                "total": len(rows),
                "nextStart": start + num if start - 1 + num < len(rows) else -1,
            },
        )
    item_id = path.rsplit("/", 2)[-2] if path.endswith("/data") else path.rsplit("/", 1)[-1]
    if item_id not in ITEMS:
        return httpx.Response(200, json={"error": {"code": 400}})
    if path.endswith("/data"):
        return httpx.Response(200, json=DATA.get(item_id, {}))
    return httpx.Response(
        200, json={"id": item_id, "owner": "fixture-owner", "tags": ["synthetic"], **ITEMS[item_id]}
    )


class FixtureSharingClient(SharingClient):
    @property
    def scope(self) -> str:
        return "Local synthetic fixture — no live Portal data"


settings = Settings(_env_file=None, portal_url=PORTAL)
app = create_app(settings)


@asynccontextmanager
async def fixture_lifespan(application):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        application.state.health_service = HealthService(PortalClient(http, PORTAL, 2000), settings)
        content = ContentService(
            FixtureSharingClient(http, PORTAL, SecretStr("fixture-only")), ReferenceExtractor(PORTAL)
        )
        dependencies = DependencyService(content)
        application.state.content_service = content
        application.state.dependency_service = dependencies
        application.state.access_service = AccessService(dependencies)
        yield


app.router.lifespan_context = fixture_lifespan
