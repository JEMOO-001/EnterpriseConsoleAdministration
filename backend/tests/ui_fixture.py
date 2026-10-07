"""Isolated, explicitly labeled synthetic backend for local browser verification."""

import time
from contextlib import asynccontextmanager
from urllib.parse import parse_qs

import httpx

from app.auth.connections import ConnectionFactory
from app.auth.limiter import LoginRateLimiter
from app.auth.service import AuthService
from app.auth.store import SessionStore
from app.clients.portal import PortalClient
from app.clients.portal_auth import PortalAuthClient
from app.clients.sharing import SharingClient
from app.content.extractor import ReferenceExtractor
from app.core.config import Settings
from app.health.service import HealthService
from app.main import create_app
from tests.directory_fixture import GROUPS, PLANNING, PRIVATE, PUBLIC, directory_response, member_type

A, B, C, D, E, F = (value * 32 for value in "abcdef")
# Membership-aware investigation path: group-shared, org-shared, and restricted-group items.
REVIEW, OPERATIONS, RESTRICTED_REVIEW = (value * 32 for value in "456")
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
    F: {"title": "Fixture review application", "type": "Web Experience", "access": "public"},
    REVIEW: {"title": "Fixture planning review map", "type": "Web Map", "access": "shared"},
    OPERATIONS: {"title": "Fixture organization operations map", "type": "Web Map", "access": "org"},
    RESTRICTED_REVIEW: {"title": "Fixture restricted review map", "type": "Web Map", "access": "shared"},
}
DATA = {
    A: {"dataSources": {"map": {"itemId": B}, "restricted": {"itemId": D}}},
    B: {"operationalLayers": [{"itemId": E}, {"itemId": C}], "webmap": A},
    D: {},
    F: {
        "dataSources": {
            "review": {"itemId": REVIEW},
            "operations": {"itemId": OPERATIONS},
            "restricted": {"itemId": RESTRICTED_REVIEW},
            "archive": {"itemId": D},
        }
    },
}
SHARED_WITH = {REVIEW: [PLANNING, PUBLIC], RESTRICTED_REVIEW: [PRIVATE]}


def visible(item_id: str, caller: str) -> bool:
    access = ITEMS[item_id]["access"]
    if access == "public" or caller == "fixture-owner":
        return True
    if access == "org":
        return caller != "anonymous"
    return access == "shared" and any(member_type(caller, group) for group in SHARED_WITH.get(item_id, []))


def item_groups(item_id: str, caller: str) -> dict:
    """Groups visible to the caller, bucketed by the caller's own membership as Portal documents."""
    buckets = {"admin": [], "member": [], "other": []}
    for group_id in SHARED_WITH.get(item_id, []):
        if group_id == PRIVATE and caller != "fixture-owner":
            continue
        kind = member_type(caller, group_id)
        bucket = "admin" if kind in ("owner", "admin") else "member" if kind == "member" else "other"
        buckets[bucket].append(
            {**GROUPS[group_id], "userMembership": {"username": caller, "memberType": kind or "none"}}
        )
    return buckets


def handler(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    if path.endswith("/generateToken"):
        form = parse_qs(request.content.decode())
        username = form.get("username", [""])[0]
        if username not in ("fixture-owner", "fixture-reader") or form.get("password") != [
            "fixture-password"
        ]:
            return httpx.Response(200, json={"error": {"code": 400}})
        return httpx.Response(
            200, json={"token": f"synthetic-{username}", "expires": (time.time() + 3600) * 1000, "ssl": True}
        )
    bearer = request.headers.get("X-Esri-Authorization", "")
    username = bearer.removeprefix("Bearer synthetic-") if bearer else "anonymous"
    if path.endswith("/community/self"):
        return httpx.Response(
            200,
            json={
                "username": username,
                "fullName": "Synthetic fixture account",
                "role": "org_admin" if username == "fixture-owner" else "org_user",
                "orgId": "fixture-org",
                "disabled": False,
            },
        )
    directory = directory_response(request, username)
    if directory is not None:
        return directory
    if path.endswith("healthCheck"):
        return httpx.Response(200, json={"status": "success"})
    if path.endswith("/info"):
        return httpx.Response(200, json={"authInfo": {"isTokenBasedSecurity": True}})
    if path.endswith("/search"):
        query = request.url.params.get("q", "*")
        rows = [
            {"id": key, "owner": "fixture-owner", "modified": 1791380000000, "tags": ["synthetic"], **value}
            for key, value in ITEMS.items()
            if visible(key, username)
            and (query == "*" or value["title"].lower().find(query.strip("()").lower()) >= 0)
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
    nested = path.endswith(("/data", "/groups"))
    item_id = path.rsplit("/", 2)[-2] if nested else path.rsplit("/", 1)[-1]
    if item_id not in ITEMS:
        return httpx.Response(200, json={"error": {"code": 400}})
    if not visible(item_id, username):
        return httpx.Response(200, json={"error": {"code": 403}})
    if path.endswith("/data"):
        return httpx.Response(200, json=DATA.get(item_id, {}))
    if path.endswith("/groups"):
        return httpx.Response(200, json=item_groups(item_id, username))
    return httpx.Response(
        200, json={"id": item_id, "owner": "fixture-owner", "tags": ["synthetic"], **ITEMS[item_id]}
    )


class FixtureSharingClient(SharingClient):
    @property
    def scope(self) -> str:
        return f"Local synthetic fixture — no live Portal data · {super().scope}"


class FixtureConnections(ConnectionFactory):
    def anonymous(self):
        return self._build(FixtureSharingClient(self._http, self._portal_url, gate=self._request_gate))

    def for_session(self, lease):
        return self._build(
            FixtureSharingClient(
                self._http,
                self._portal_url,
                session=lease,
                referer=self._referer,
                scope_name=f"Signed-in Portal user {lease.username}",
                gate=self._request_gate,
            ),
            signed_in=True,
        )


settings = Settings(_env_file=None, portal_url=PORTAL, console_origin="http://127.0.0.1:5174")
app = create_app(settings)


@asynccontextmanager
async def fixture_lifespan(application):
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        application.state.health_service = HealthService(PortalClient(http, PORTAL, 2000), settings)
        connections = FixtureConnections(http, PORTAL, settings.console_origin, ReferenceExtractor(PORTAL))
        anonymous = connections.anonymous()
        application.state.connections = connections
        application.state.content_service = anonymous.content
        application.state.dependency_service = anonymous.dependencies
        application.state.access_service = anonymous.access
        application.state.auth_service = AuthService(
            PortalAuthClient(http, PORTAL, settings.console_origin),
            SessionStore(),
            LoginRateLimiter(),
            PORTAL,
        )
        yield


app.router.lifespan_context = fixture_lifespan
