import asyncio
import json
import logging
import time
from collections.abc import Callable
from urllib.parse import parse_qs, quote

import httpx
import pytest

from app.auth.browser import BrowserBoundary
from app.clients.sharing import SharingClient
from app.core.config import Settings
from app.main import create_app

PORTAL = "https://example.test/portal"
REST = "/portal/sharing/rest/"
ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "synthetic-password-0123"
COOKIE = BrowserBoundary(ORIGIN).cookie_name
G1, G2, G3 = "1" * 32, "a" * 32, "b" * 32
ROUTES = {
    "/api/users": "community/users",
    "/api/users/detail?username=bob": "community/users/bob",
    "/api/groups": "community/groups",
    f"/api/groups/{G1}": f"community/groups/{G1}",
    f"/api/groups/{G1}/members": f"community/groups/{G1}/userList",
    "/api/roles": "portals/self/roles",
}


def ok(body) -> httpx.Response:
    return httpx.Response(200, json=body)


def user(username: str, **extra) -> dict:
    return {"username": username, "fullName": f"Synthetic {username}", "access": "org", **extra}


def group(group_id: str = G1, **extra) -> dict:
    return {"id": group_id, "title": f"Group {group_id[0]}", "owner": "owner1", "access": "org", **extra}


def member(username: str, kind: str = "member") -> dict:
    return {
        "username": username,
        "fullName": f"Synthetic {username}",
        "memberType": kind,
        "joined": 1_700_000,
    }


def role(role_id: str = "r1", **extra) -> dict:
    return {"id": role_id, "name": f"Role {role_id}", **extra}


def page(key: str, rows: list, total: int | None = None, next_start: int = -1, **extra) -> dict:
    return {key: rows, "total": len(rows) if total is None else total, "nextStart": next_start, **extra}


class FakePortal:
    """Synthetic Portal: one token per username, caller-specific directory data, every request recorded."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.overrides: dict[str, Callable[[httpx.Request], httpx.Response]] = {}
        self.gate: asyncio.Event | None = None
        self.entered = asyncio.Event()
        self.active = self.peak = 0

    def reads(self) -> list[httpx.Request]:
        return [
            request for request in self.calls if self.path(request) not in ("generateToken", "community/self")
        ]

    @staticmethod
    def path(request: httpx.Request) -> str:
        return request.url.path.removeprefix(REST)

    @staticmethod
    def caller(request: httpx.Request) -> str:
        bearer = request.headers.get("X-Esri-Authorization")
        return bearer.removeprefix("Bearer synthetic-token-") if bearer else "anonymous"

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = self.path(request)
        if path == "generateToken":
            form = parse_qs(request.content.decode())
            if form.get("password") != [PASSWORD]:
                return ok({"error": {"code": 400}})
            token = f"synthetic-token-{form['username'][0]}"
            return ok({"token": token, "expires": (time.time() + 3600) * 1000, "ssl": True})
        if path == "community/self":
            caller = self.caller(request)
            return ok({"username": caller, "fullName": "Synthetic", "role": "org_admin", "disabled": False})
        self.active += 1
        self.peak = max(self.peak, self.active)
        try:
            if self.gate:
                self.entered.set()
                await self.gate.wait()
            respond = self.overrides.get(path, self.default)
            return respond(request)
        finally:
            self.active -= 1

    def default(self, request: httpx.Request) -> httpx.Response:
        path, caller = self.path(request), self.caller(request)
        start = int(request.url.params.get("start", "1"))
        if path == "search":
            return ok(page("results", []))
        if path == "community/users":
            return ok(page("results", [user(caller)], start=start))
        if path.startswith("community/users/"):
            return ok(user(path.removeprefix("community/users/"), groups=[], privileges=[]))
        if path == "community/groups":
            return ok(page("results", [group(title=f"Visible to {caller}")], start=start))
        if path == f"community/groups/{G1}":
            return ok(group())
        if path.endswith("/userList"):
            return ok(page("users", [member("member1")], owner={"username": "owner1"}, start=start))
        if path == "portals/self/roles":
            return ok(page("roles", [role()], start=start))
        return httpx.Response(404)


@pytest.fixture
def portal(monkeypatch) -> FakePortal:
    """Route the real application lifespan's outbound client to the synthetic Portal."""
    fake = FakePortal()
    real_client = httpx.AsyncClient

    def mocked_client(**options):
        options.setdefault("transport", httpx.MockTransport(fake))
        return real_client(**options)

    monkeypatch.setattr("app.main.httpx.AsyncClient", mocked_client)
    return fake


def scenario(test) -> None:
    async def run():
        app = create_app(Settings(_env_file=None, portal_url=PORTAL, console_origin=ORIGIN))
        async with app.router.lifespan_context(app):
            await test(app)

    asyncio.run(run())


def browser(app, cookie: str | None = None) -> httpx.AsyncClient:
    headers = {"X-Console-Request": "1"}
    if cookie:
        headers["Cookie"] = f"{COOKIE}={cookie}"
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1", headers=headers
    )


def mutation(csrf: str) -> dict:
    return {"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin", "X-CSRF-Token": csrf}


async def sign_in(client: httpx.AsyncClient, username: str = "alice") -> dict:
    csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
    response = await client.post(
        "/api/auth/login", json={"username": username, "password": PASSWORD}, headers=mutation(csrf)
    )
    assert response.status_code == 200
    return response.json()


async def sign_out(client: httpx.AsyncClient) -> None:
    csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
    assert (await client.post("/api/auth/logout", headers=mutation(csrf))).status_code == 200


async def session_state(client: httpx.AsyncClient) -> str:
    return (await client.get("/api/auth/session")).json()["state"]


def test_directory_requires_a_signed_in_session_before_any_portal_request(portal):
    unvalidated = ["/api/users/detail?username=a/b", "/api/groups/not-a-group", "/api/users?num=1000"]

    async def test(app):
        async with browser(app) as client:
            for _ in ("no cookie", "pre-auth context"):
                for route in [*ROUTES, *unvalidated]:
                    response = await client.get(route)
                    assert (response.status_code, response.json()["code"]) == (403, "SIGN_IN_REQUIRED")
                    assert set(response.json()) == {"detail", "code"}
                # Anonymous is a choice, not an ended session.
                assert await session_state(client) == "anonymous"
        async with browser(app, cookie="forged-session") as forged:
            for route in ROUTES:
                response = await forged.get(route)
                assert (response.status_code, response.json()["code"]) == (401, "SESSION_EXPIRED")
        async with browser(app) as client:
            await sign_in(client)
            cross_site = await client.get("/api/users", headers={"Sec-Fetch-Site": "cross-site"})
            assert (cross_site.status_code, cross_site.json()["code"]) == (403, "ORIGIN_REJECTED")
        assert portal.reads() == []

    scenario(test)


def test_signed_in_reads_are_documented_gets_with_a_header_only_session_token(portal):
    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            responses = [await client.get(route) for route in ROUTES]
        assert [response.status_code for response in responses] == [200] * len(ROUTES)
        assert all(response.json()["scope"] == "Signed-in Portal user alice" for response in responses)
        assert not any("synthetic-token" in response.text for response in responses)

        reads = portal.reads()
        assert [portal.path(request) for request in reads] == list(ROUTES.values())
        for request in reads:
            assert request.method == "GET" and request.content == b""
            assert request.headers["X-Esri-Authorization"] == "Bearer synthetic-token-alice"
            assert request.headers["Referer"] == ORIGIN
            assert "synthetic-token" not in str(request.url)
        users, detail, groups, group_detail, members, roles = (dict(request.url.params) for request in reads)
        search = {"f": "json", "q": "*", "start": "1", "num": "20", "sortOrder": "asc"}
        assert users == {**search, "sortField": "username"}
        assert groups == {**search, "sortField": "title"}
        assert members == {
            "f": "json",
            "start": "1",
            "num": "20",
            "sortField": "username",
            "sortOrder": "asc",
        }
        assert roles == {"f": "json", "start": "1", "num": "20", "returnPrivileges": "true"}
        assert detail == group_detail == {"f": "json"}

    scenario(test)


def test_concurrent_sessions_read_the_directory_as_their_own_identity(portal):
    async def test(app):
        async with browser(app) as alice, browser(app) as bob:
            await sign_in(alice, "alice")
            await sign_in(bob, "bob")
            reads = await asyncio.gather(*(client.get("/api/users") for client in (alice, bob, alice, bob)))
            assert [read.json()["users"][0]["username"] for read in reads] == ["alice", "bob", "alice", "bob"]
            assert [read.json()["scope"] for read in reads[:2]] == [
                "Signed-in Portal user alice",
                "Signed-in Portal user bob",
            ]
            await sign_out(alice)
            ended = await alice.get("/api/users")
            assert (ended.status_code, ended.json()["code"]) == (403, "SIGN_IN_REQUIRED")
            assert (await bob.get("/api/users")).json()["users"][0]["username"] == "bob"
        assert all(portal.caller(request) in ("alice", "bob") for request in portal.reads())

    scenario(test)


def test_directory_and_content_reads_share_the_original_request_gate(portal):
    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            portal.gate = asyncio.Event()
            routes = ["/api/users", "/api/roles", "/api/groups", "/api/content", "/api/content", "/api/users"]
            pending = [asyncio.create_task(client.get(route)) for route in routes]
            async with asyncio.timeout(5):
                while portal.active < 4:
                    await asyncio.sleep(0)
            # Let the two queued reads run as far as they can; the shared gate must hold them.
            for _ in range(50):
                await asyncio.sleep(0)
            assert portal.active == 4
            portal.gate.set()
            assert [(await task).status_code for task in pending] == [200] * len(routes)
            assert portal.peak == 4

    scenario(test)


@pytest.mark.parametrize(
    "route,upstream", [("/api/users", "community/users"), ("/api/groups", "community/groups")]
)
def test_search_text_is_one_literal_phrase_and_inputs_are_bounded(portal, route, upstream):
    cases = [
        ("", "*"),
        ("   ", "*"),
        (" water ", '"water"'),
        ('a" OR access:public', '"a\\" OR access:public"'),
        ("orgid:other OR *", '"orgid:other OR *"'),
        ("trailing\\", '"trailing\\\\"'),
    ]

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            for text, expected in cases:
                response = await client.get(route, params={"q": text, "start": 21, "num": 5})
                assert response.status_code == 200 and response.json()["start"] == 21
                sent = portal.reads()[-1]
                assert portal.path(sent) == upstream
                assert (sent.url.params["q"], sent.url.params["start"], sent.url.params["num"]) == (
                    expected,
                    "21",
                    "5",
                )
            count = len(portal.reads())
            for params in ({"q": "x" * 201}, {"start": 0}, {"start": 10001}, {"num": 0}, {"num": 51}):
                assert (await client.get(route, params=params)).status_code == 422
            assert len(portal.reads()) == count

    scenario(test)


@pytest.mark.parametrize(
    "username",
    [
        "alice",
        "first.last@example.org",
        "DOMAIN\\jdoe",
        "José_Ñandú-1",
        "  padded.user  ",
        "名前@例え.jp",
        "x" * 128,
    ],
)
def test_enterprise_usernames_are_sent_as_one_encoded_path_segment(portal, username):
    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/users/detail", params={"username": username})
            assert response.status_code == 200
            assert response.json()["user"]["username"] == username.strip()
        [request] = portal.reads()
        raw_path = request.url.raw_path.split(b"?", 1)[0].decode("ascii")
        assert raw_path == f"{REST}community/users/{quote(username.strip(), safe='')}"

    scenario(test)


@pytest.mark.parametrize(
    "username",
    [
        "a/b",
        "../roles",
        "..",
        ".",
        "a?b",
        "a#b",
        "a%2Fb",
        "%2e%2e",
        "a\x00b",
        "a\nb",
        "a​b",
        "",
        "   ",
        "x" * 129,
    ],
)
def test_unsafe_usernames_are_rejected_without_a_portal_request(portal, username):
    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/users/detail", params={"username": username})
            assert (response.status_code, response.json()["code"]) == (422, "INVALID_INPUT")
            assert set(response.json()) == {"detail", "code"}
            if len(username.strip()) > 2:
                assert username not in response.text
            assert (await client.get("/api/users/detail")).status_code == 422
        assert portal.reads() == []

    scenario(test)


def test_user_search_maps_allowlisted_fields_and_keeps_unknown_values_null(portal):
    sensitive = {
        "email": "private-email",
        "idpUsername": "private-idp",
        "mfaEnabled": True,
        "availableCredits": 5,
        "storageQuota": 1,
        "description": "private-description",
        "thumbnail": "private.png",
    }
    rows = [
        user(
            "alice",
            role="org_admin",
            roleId="r0000000000000001",
            provider="enterprise",
            disabled=False,
            lastLogin=1_791_380_000_000,
            created=1_700_000_000_000,
            orgId="org1",
            **sensitive,
        ),
        {"username": "bob", "fullName": 5, "role": 3, "access": "shared", "disabled": "false"}
        | {"lastLogin": -1, "created": True, "orgId": ""},
        user("carol", lastLogin=8_640_000_000_000_001, created=1.5e12, access="public"),
    ]
    # The operation table names "users" while documented examples use "results"; both are validated.
    portal.overrides["community/users"] = lambda request: ok(page("users", rows, total=41, next_start=21))

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/users")
        body = response.json()
        assert (body["total"], body["next_start"], body["start"]) == (41, 21, 1)
        assert "private" not in response.text
        assert body["users"] == [
            {
                "username": "alice",
                "full_name": "Synthetic alice",
                "role": "org_admin",
                "role_id": "r0000000000000001",
                "access": "org",
                "provider": "enterprise",
                "disabled": False,
                "last_login_ms": 1_791_380_000_000,
                "created_ms": 1_700_000_000_000,
                "org_id": "org1",
                "user_type": None,
            },
            {
                "username": "bob",
                "full_name": None,
                "role": None,
                "role_id": None,
                "access": "unknown",
                "provider": None,
                "disabled": None,
                "last_login_ms": None,
                "created_ms": None,
                "org_id": None,
                "user_type": None,
            },
            {
                "username": "carol",
                "full_name": "Synthetic carol",
                "role": None,
                "role_id": None,
                "access": "public",
                "provider": None,
                "disabled": None,
                "last_login_ms": None,
                "created_ms": None,
                "org_id": None,
                "user_type": None,
            },
        ]

    scenario(test)


def test_user_detail_keeps_missing_empty_and_truncated_evidence_distinct(portal):
    profiles = [
        user("bob"),
        user("bob", groups=None, privileges=None),
        user("bob", groups=[], privileges=[]),
        user(
            "bob",
            groups=[group(f"{index:032x}") for index in range(150)],
            privileges=[f"portal:user:privilege{index}" for index in range(300)],
        ),
    ]
    portal.overrides["community/users/bob"] = lambda request: ok(profiles.pop(0))

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            missing, null, empty, large = [
                (await client.get("/api/users/detail", params={"username": "bob"})).json() for _ in range(4)
            ]
        for unreported in (missing, null):
            assert (unreported["groups"], unreported["groups_truncated"]) == (None, False)
            assert (unreported["privileges"], unreported["privileges_truncated"]) == (None, False)
            assert sum("does not mean the user has none" in note for note in unreported["notes"]) == 2
        assert (empty["groups"], empty["privileges"]) == ([], [])
        assert (empty["groups_truncated"], empty["privileges_truncated"]) == (False, False)
        assert not any("does not mean" in note for note in empty["notes"])
        assert len(large["groups"]) == 100 and large["groups_truncated"] is True
        assert large["groups"][-1]["group"]["id"] == f"{99:032x}"
        assert len(large["privileges"]) == 256 and large["privileges_truncated"] is True
        assert any("first 100" in note for note in large["notes"])
        assert any("first 256" in note for note in large["notes"])
        assert all("effective-access" in detail["notes"][0] for detail in (missing, empty, large))

    scenario(test)


def test_membership_type_is_only_taken_from_the_inspected_users_own_attribution(portal):
    groups = [
        group(G1, userMembership={"username": "BOB", "memberType": "admin"}),
        group(G2, userMembership={"username": "alice", "memberType": "owner"}),
        group(G3, userMembership={"username": "bob", "memberType": "superuser"}),
        group("c" * 32),
        group("d" * 32, userMembership={"username": "bob", "memberType": "none"}),
        group("e" * 32, userMembership={"username": "bob", "memberType": "owner"}),
        group("f" * 32, userMembership="bob"),
    ]
    portal.overrides["community/users/bob"] = lambda request: ok(user("bob", groups=groups))

    async def test(app):
        async with browser(app) as client:
            await sign_in(client, "alice")
            detail = (await client.get("/api/users/detail", params={"username": "bob"})).json()
        assert [membership["member_type"] for membership in detail["groups"]] == [
            "admin",
            "unknown",
            "unknown",
            "unknown",
            "none",
            "owner",
            "unknown",
        ]
        assert any("Membership type is unknown" in note for note in detail["notes"])

    scenario(test)


def test_group_detail_normalizes_the_id_and_members_keep_the_owner_separate(portal):
    portal.overrides[f"community/groups/{G2}"] = lambda request: ok(
        group(
            G2.upper(),
            snippet="Synthetic planning group",
            orgId="org1",
            created=1_700_000_000_000,
            modified=-5,
            isInvitationOnly="yes",
            isViewOnly=True,
        )
    )

    def members(request: httpx.Request) -> httpx.Response:
        first = request.url.params["start"] == "1"
        rows = [member("admin1", "admin"), member("member1")] if first else [member("owner1", "owner")]
        return ok(
            page("users", rows, total=3, next_start=3 if first else -1)
            | {
                "owner": {"username": "owner1", "fullName": "Synthetic owner"},
                "start": int(request.url.params["start"]),
            }
        )

    portal.overrides[f"community/groups/{G2}/userList"] = members
    portal.overrides[f"community/groups/{G3}/userList"] = lambda request: ok(page("users", []))

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            detail = (await client.get(f"/api/groups/{G2.upper()}")).json()
            first = (await client.get(f"/api/groups/{G2.upper()}/members", params={"num": 2})).json()
            second = (await client.get(f"/api/groups/{G2}/members", params={"start": 3, "num": 2})).json()
            ownerless = (await client.get(f"/api/groups/{G3}/members")).json()
        assert detail["group"] == {
            "id": G2,
            "title": "Group A",
            "owner": "owner1",
            "access": "org",
            "snippet": "Synthetic planning group",
            "org_id": "org1",
            "created_ms": 1_700_000_000_000,
            "modified_ms": None,
            "is_invitation_only": None,
            "is_view_only": True,
            "member_count": None,
            "member_type": None,
        }
        assert detail["notes"]
        assert [(row["username"], row["member_type"]) for row in first["members"]] == [
            ("admin1", "admin"),
            ("member1", "member"),
        ]
        assert first["owner"] == {"username": "owner1", "full_name": "Synthetic owner"}
        assert (first["total"], first["next_start"]) == (3, 3)
        assert [(row["username"], row["member_type"]) for row in second["members"]] == [("owner1", "unknown")]
        assert (second["total"], second["next_start"], second["start"]) == (3, -1, 3)
        assert (ownerless["owner"], ownerless["members"], ownerless["total"]) == (None, [], 0)
        reads = portal.reads()
        assert [portal.path(request) for request in reads[:3]] == [
            f"community/groups/{G2}",
            f"community/groups/{G2}/userList",
            f"community/groups/{G2}/userList",
        ]
        assert [(request.url.params["start"], request.url.params["num"]) for request in reads[1:3]] == [
            ("1", "2"),
            ("3", "2"),
        ]

    scenario(test)


def test_roles_keep_missing_and_empty_privileges_distinct_and_preserve_ids(portal):
    rows = [
        role("r1aBcDeFgHiJkLmN", description="Synthetic custom role", privileges=["portal:user:joinGroup"])
        | {"created": 1_700_000_000_000, "modified": 1_700_000_100_000},
        role("x"),
        role("z" * 40, privileges=[]),
        role("big", privileges=[f"portal:user:privilege{index}" for index in range(300)]),
    ]
    portal.overrides["portals/self/roles"] = lambda request: ok(page("roles", rows, start=1))

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            body = (await client.get("/api/roles")).json()
        assert [row["id"] for row in body["roles"]] == ["r1aBcDeFgHiJkLmN", "x", "z" * 40, "big"]
        assert body["roles"][0] == {
            "id": "r1aBcDeFgHiJkLmN",
            "name": "Role r1aBcDeFgHiJkLmN",
            "description": "Synthetic custom role",
            "privileges": ["portal:user:joinGroup"],
            "privileges_truncated": False,
            "created_ms": 1_700_000_000_000,
            "modified_ms": 1_700_000_100_000,
        }
        assert (body["roles"][1]["privileges"], body["roles"][1]["description"]) == (None, None)
        assert (body["roles"][2]["privileges"], body["roles"][2]["privileges_truncated"]) == ([], False)
        assert len(body["roles"][3]["privileges"]) == 256 and body["roles"][3]["privileges_truncated"] is True

    scenario(test)


DETAIL = "/api/users/detail?username=bob"
MEMBERS = f"/api/groups/{G1}/members"


@pytest.mark.parametrize(
    "route,path,body",
    [
        ("/api/users", "community/users", {"total": 1, "nextStart": -1}),
        ("/api/users", "community/users", page("results", [], total=True)),
        ("/api/users", "community/users", page("results", [], total=-1)),
        ("/api/users", "community/users", page("results", [], total=30, next_start=21)),
        ("/api/users", "community/users", page("results", [user("a")], total=30, next_start=1)),
        ("/api/users", "community/users", page("results", [user("a")]) | {"nextStart": "21"}),
        ("/api/users", "community/users", page("results", [user("a")], start=5)),
        ("/api/users", "community/users", page("results", [user("a")], start=True)),
        ("/api/users", "community/users", page("results", [user(f"u{index}") for index in range(21)])),
        ("/api/users", "community/users", page("results", {"username": "private-detail"})),
        ("/api/users", "community/users", page("results", [None])),
        ("/api/users", "community/users", page("results", [{"fullName": "private-detail"}])),
        ("/api/users", "community/users", page("results", [user("x" * 129)])),
        ("/api/users", "community/users", page("results", [user(" ")])),
        ("/api/users", "community/users", page("results", [{"username": 7}])),
        ("/api/groups", "community/groups", page("results", [group("not-a-group-id")])),
        ("/api/groups", "community/groups", page("results", [group(title="")])),
        ("/api/groups", "community/groups", page("results", [{"id": G1, "title": "No owner"}])),
        ("/api/groups", "community/groups", page("users", [group()])),
        (MEMBERS, f"community/groups/{G1}/userList", page("members", [member("m")])),
        (MEMBERS, f"community/groups/{G1}/userList", page("users", [{"fullName": "private-detail"}])),
        (MEMBERS, f"community/groups/{G1}/userList", page("users", [member("m")], owner="owner1")),
        (MEMBERS, f"community/groups/{G1}/userList", page("users", [], owner={"fullName": "private-detail"})),
        ("/api/roles", "portals/self/roles", page("roles", [{"name": "No id"}])),
        ("/api/roles", "portals/self/roles", page("roles", [{"id": "r1", "name": 3}])),
        ("/api/roles", "portals/self/roles", page("roles", [role(privileges="portal:user:joinGroup")])),
        ("/api/roles", "portals/self/roles", page("roles", [role(privileges=["portal:user:joinGroup", 5])])),
        ("/api/roles", "portals/self/roles", page("roles", [role(privileges=["x" * 257])])),
        ("/api/roles", "portals/self/roles", []),
        (DETAIL, "community/users/bob", {"fullName": "private-detail"}),
        (DETAIL, "community/users/bob", user("mallory", fullName="private-detail")),
        (DETAIL, "community/users/bob", user("bob", groups={"id": G1})),
        (DETAIL, "community/users/bob", user("bob", groups=[{"id": "private-detail"}])),
        (DETAIL, "community/users/bob", user("bob", groups=[None])),
        (DETAIL, "community/users/bob", user("bob", privileges="portal:admin:viewUsers")),
        (DETAIL, "community/users/bob", user("bob", privileges=[None])),
        (f"/api/groups/{G1}", f"community/groups/{G1}", group(G2, title="private-detail")),
        (f"/api/groups/{G1}", f"community/groups/{G1}", {"id": G1, "owner": "owner1"}),
    ],
)
def test_malformed_directory_responses_fail_closed(portal, route, path, body):
    portal.overrides[path] = lambda request: ok(body)

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get(route)
            assert (response.status_code, response.json()["code"]) == (502, "INVALID_RESPONSE")
            assert set(response.json()) == {"detail", "code"}
            assert "private" not in response.text
            assert await session_state(client) == "authenticated"

    scenario(test)


SAFE_INTEGER = 2**53 - 1


@pytest.mark.parametrize(
    "route,path,body",
    [
        ("/api/users", "community/users", page("results", [user("a")], total=0)),
        ("/api/users", "community/users", page("results", [user("a"), user("b")], total=1)),
        ("/api/users", "community/users", page("results", [], total=SAFE_INTEGER + 1)),
        ("/api/users", "community/users", page("results", [user("a")], total=5, next_start=SAFE_INTEGER + 1)),
        ("/api/users", "community/users", page("results", [], total=float("inf"))),
        ("/api/users", "community/users", page("results", [], total=float("nan"))),
        ("/api/users", "community/users", page("results", [user("a")], total=5.0)),
        ("/api/users", "community/users", page("results", [user("a")], total=5, next_start=21.0)),
        ("/api/groups", "community/groups", page("results", [group()], total=0)),
        (MEMBERS, f"community/groups/{G1}/userList", page("users", [member("m")], total=0)),
        ("/api/roles", "portals/self/roles", page("roles", [role()], total=0)),
    ],
)
def test_page_numbers_must_be_exact_browser_safe_counts(portal, route, path, body):
    # Serialized directly: Python's JSON decoder accepts Infinity and NaN, so they must be rejected.
    content = json.dumps(body).encode()
    portal.overrides[path] = lambda request: httpx.Response(
        200, content=content, headers={"Content-Type": "application/json"}
    )

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get(route)
            assert (response.status_code, response.json()["code"]) == (502, "INVALID_RESPONSE")
            assert set(response.json()) == {"detail", "code"}

    scenario(test)


@pytest.mark.parametrize(
    "start,total,next_start",
    [(1, SAFE_INTEGER, SAFE_INTEGER), (1, 30_000, 10_021), (10_000, 10_100, 10_020)],
)
def test_safe_next_start_beyond_the_console_start_limit_is_preserved(portal, start, total, next_start):
    portal.overrides["community/users"] = lambda request: ok(
        page("results", [user("a")], total=total, next_start=next_start, start=start)
    )

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            body = (await client.get("/api/users", params={"start": start})).json()
            assert (body["start"], body["total"], body["next_start"]) == (start, total, next_start)

    scenario(test)


INVALID_INPUTS = [
    "/api/users/detail",
    "/api/users?q=" + "private-" * 26,
    "/api/groups?q=" + "private-" * 26,
    "/api/users?start=0",
    "/api/users?start=10001",
    "/api/users?num=0",
    "/api/groups?num=51",
    "/api/users?start=private",
    "/api/groups/private-not-a-group-id",
    "/api/groups/private-not-a-group-id/members",
    f"/api/groups/{G1}/members?start=0",
    f"/api/groups/{G1}/members?num=51",
    "/api/roles?start=10001",
    "/api/roles?num=private",
    "/api/users/detail?username=private/name",
]


def test_directory_input_errors_are_sanitized_after_sign_in_and_reach_no_portal(portal):
    validator_phrases = ("Input should", "Field required", "String should", "pattern")

    async def test(app):
        async with browser(app) as client:
            for route in INVALID_INPUTS:
                anonymous = await client.get(route)
                assert (anonymous.status_code, anonymous.json()["code"]) == (403, "SIGN_IN_REQUIRED")
            await sign_in(client)
            for route in INVALID_INPUTS:
                response = await client.get(route)
                body = response.json()
                assert response.status_code == 422
                assert set(body) == {"detail", "code"} and body["code"] == "INVALID_INPUT"
                assert isinstance(body["detail"], str)
                assert not any(text in response.text for text in ("private", *validator_phrases))
                assert response.headers["cache-control"] == "no-store"
            # Routes outside the directory keep FastAPI's standard validation contract.
            for route in ("/api/content?num=1000", "/api/content/not-an-id", f"/api/access/{G1}?username="):
                standard = await client.get(route)
                assert standard.status_code == 422
                assert isinstance(standard.json()["detail"], list) and "code" not in standard.json()
        assert portal.reads() == []

    scenario(test)


@pytest.mark.parametrize(
    "route,path,respond,status,code",
    [
        ("/api/roles", "portals/self/roles", lambda request: httpx.Response(403), 404, "NOT_VISIBLE"),
        (
            "/api/roles",
            "portals/self/roles",
            lambda request: ok({"error": {"code": 403, "message": "private-detail"}}),
            404,
            "NOT_VISIBLE",
        ),
        (DETAIL, "community/users/bob", lambda request: ok({"error": {"code": 400}}), 404, "NOT_VISIBLE"),
        (MEMBERS, f"community/groups/{G1}/userList", lambda request: httpx.Response(404), 404, "NOT_VISIBLE"),
        (
            "/api/groups",
            "community/groups",
            lambda request: ok({"error": {"code": 500, "details": ["private-detail"]}}),
            502,
            "ARCGIS_ERROR",
        ),
        ("/api/users", "community/users", lambda request: httpx.Response(503), 502, "HTTP_RESPONSE"),
        (
            "/api/users",
            "community/users",
            lambda request: httpx.Response(302, headers={"Location": "https://idp.test/private-detail"}),
            502,
            "HTTP_RESPONSE",
        ),
        (
            "/api/users",
            "community/users",
            lambda request: ok(page("results", [user("a", fullName="private-detail" * 50)])),
            502,
            "RESPONSE_LIMIT",
        ),
    ],
)
def test_denials_and_failures_stay_unavailable_and_are_not_retried(
    portal, monkeypatch, route, path, respond, status, code
):
    # Only the oversized page exceeds this limit; every other synthetic body fits.
    monkeypatch.setattr(SharingClient, "MAX_RESPONSE_BYTES", 512)
    portal.overrides[path] = respond

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get(route)
            assert (response.status_code, response.json()["code"]) == (status, code)
            assert set(response.json()) == {"detail", "code"}
            assert "private" not in response.text and "item" not in response.json()["detail"].lower()
            assert await session_state(client) == "authenticated"
        assert [portal.path(request) for request in portal.reads()] == [path]

    scenario(test)


@pytest.mark.parametrize(
    "respond",
    [
        lambda request: httpx.Response(401),
        lambda request: httpx.Response(498),
        lambda request: httpx.Response(499),
        lambda request: ok({"error": {"code": 498, "message": "private-detail"}}),
        lambda request: ok({"error": {"code": 499}}),
    ],
)
@pytest.mark.parametrize("route", ROUTES)
def test_rejected_session_token_ends_the_session_for_every_directory_read(portal, route, respond):
    portal.overrides[ROUTES[route]] = respond

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            rejected = await client.get(route)
            assert (rejected.status_code, rejected.json()["code"]) == (401, "SESSION_EXPIRED")
            assert "private" not in rejected.text
            assert await session_state(client) == "expired"
            calls = len(portal.calls)
            assert (await client.get(route)).status_code == 401
            assert len(portal.calls) == calls

    scenario(test)


@pytest.mark.parametrize("route", ["/api/users", DETAIL, MEMBERS])
def test_late_directory_response_after_sign_out_is_withheld(portal, route):
    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            portal.gate = asyncio.Event()
            pending = asyncio.create_task(client.get(route))
            await portal.entered.wait()
            await sign_out(client)
            portal.gate.set()
            late = await pending
            assert (late.status_code, late.json()["code"]) == (401, "SESSION_EXPIRED")
            assert "Synthetic" not in late.text and "bob" not in late.text

    scenario(test)


def test_directory_reads_do_not_log_subjects_queries_or_tokens(portal, caplog):
    caplog.set_level(logging.DEBUG)
    secrets = ("subject-search-text", "subject.person", "synthetic-token", PASSWORD)

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            assert (await client.get("/api/users", params={"q": "subject-search-text"})).status_code == 200
            detail = await client.get("/api/users/detail", params={"username": "subject.person@example.org"})
            assert detail.status_code == 200

    scenario(test)
    assert len(portal.reads()) == 2
    assert not any(secret in record.getMessage() for record in caplog.records for secret in secrets)


@pytest.mark.parametrize(
    "route, body",
    [
        ("/api/groups", page("results", [group(title=f"invalid-{chr(0xD800)}")])),
        (f"/api/groups/{G1}", group(title=f"invalid-{chr(0xDC00)}")),
        ("/api/users", page("results", [user(f"invalid-{chr(0xD800)}")])),
        (MEMBERS, page("users", [member(f"invalid-{chr(0xDC00)}")], owner=None)),
        (MEMBERS, page("users", [], owner={"username": f"invalid-{chr(0xD800)}"})),
        ("/api/roles", page("roles", [role(name=f"invalid-{chr(0xDC00)}")])),
        (DETAIL, user("bob", groups=[], privileges=[f"portal:{chr(0xD800)}"])),
        ("/api/roles", page("roles", [role(privileges=[f"portal:{chr(0xDC00)}"])])),
    ],
    ids=[
        "group-search",
        "group-detail",
        "user-search",
        "member",
        "owner",
        "role-name",
        "user-privilege",
        "role-privilege",
    ],
)
def test_escaped_non_scalar_required_directory_text_is_refused_without_response_encoding_failure(
    portal, route, body
):
    # Real native ASCII JSON reaches the HTTP parser; httpx json= cannot encode a lone surrogate.
    raw = json.dumps(body, ensure_ascii=True).encode("ascii")
    assert b"\x5cud" in raw
    portal.overrides[ROUTES[route]] = lambda request: httpx.Response(
        200, content=raw, headers={"Content-Type": "application/json"}
    )

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get(route)
            assert (response.status_code, response.json()["code"]) == (502, "INVALID_RESPONSE")
            assert set(response.json()) == {"detail", "code"}
            assert "invalid-" not in response.text and "portal:" not in response.text
            assert await session_state(client) == "authenticated"
        assert [portal.path(request) for request in portal.reads()] == [ROUTES[route]]

    scenario(test)


def test_directory_keeps_maximum_valid_escaped_astral_group_title_and_unknown_optional_text(portal):
    title = "\U0001f310" * 1024
    body = group(title=title, snippet=f"invalid-{chr(0xD800)}", orgId=f"invalid-{chr(0xDC00)}")
    raw = json.dumps(body, ensure_ascii=True).encode("ascii")
    assert b"\x5cud83c\x5cudf10" in raw
    portal.overrides[f"community/groups/{G1}"] = lambda request: httpx.Response(
        200, content=raw, headers={"Content-Type": "application/json"}
    )

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get(f"/api/groups/{G1}")
            assert response.status_code == 200
            facts = response.json()["group"]
            assert facts["id"] == G1 and facts["title"] == title and facts["owner"] == "owner1"
            assert facts["snippet"] is None and facts["org_id"] is None
            assert "invalid-" not in response.text
            assert await session_state(client) == "authenticated"

    scenario(test)


def test_non_scalar_optional_profile_facts_are_unknown_while_valid_pairs_survive(portal):
    invalid = f"invalid-{chr(0xDC00)}"
    fields = ("fullName", "role", "roleId", "provider", "orgId")
    body = user("bob", groups=[], privileges=[], **dict.fromkeys(fields, invalid))

    async def test(app):
        async with browser(app) as client:
            await sign_in(client)
            # MAX_DISPLAY counts Unicode scalars: 256 astrals survive, 257 are cut to 255 plus an ellipsis.
            cases = (
                (invalid, None),
                ("\U0001f310" * 128, "\U0001f310" * 128),
                ("\U0001f310" * 256, "\U0001f310" * 256),
                ("\U0001f310" * 257, "\U0001f310" * 255 + "\N{HORIZONTAL ELLIPSIS}"),
            )
            for title, expected in cases:
                body["fullName"] = title
                raw = json.dumps(body, ensure_ascii=True).encode("ascii")
                if expected is not None:
                    # Escaped surrogate pairs reach decoding, not already-decoded astral text.
                    assert b"\x5cud83c\x5cudf10" in raw
                portal.overrides["community/users/bob"] = lambda request, raw=raw: httpx.Response(
                    200, content=raw, headers={"Content-Type": "application/json"}
                )
                response = await client.get(DETAIL)
                assert response.status_code == 200
                facts = response.json()["user"]
                assert facts["username"] == "bob" and facts["full_name"] == expected
                assert all(facts[field] is None for field in ("role", "role_id", "provider", "org_id"))
                assert "invalid-" not in response.text
            assert await session_state(client) == "authenticated"

    scenario(test)


def _owned_groups(portal) -> None:
    """Alice's profile owns "Sample Group" and belongs to "Water Team"; the global search sees nothing."""
    portal.overrides["community/users/alice"] = lambda request: ok(
        user(
            "alice",
            groups=[
                group(
                    G2,
                    title="Sample Group",
                    owner="alice",
                    access="private",
                    userMembership={"username": "alice", "memberType": "owner"},
                ),
                group(
                    G3,
                    title="Water Team",
                    owner="owner1",
                    access="org",
                    userMembership={"username": "alice", "memberType": "member"},
                ),
            ],
        )
    )
    portal.overrides["community/groups"] = lambda request: ok(page("results", [], total=0))
    portal.overrides[f"community/groups/{G2}/userList"] = lambda request: ok(
        page("users", [member("alice", "owner")], total=1)
    )
    portal.overrides[f"community/groups/{G3}/userList"] = lambda request: ok(
        page("users", [member("alice")], total=2)
    )


def test_group_picker_lists_owned_groups_when_global_search_is_empty(portal):
    """The /groups bug: a picker fed only by global search showed "0 of 0" for an owner.

    The mine listing reads the signed-in user's own profile, so the group they
    own is present with its owner, access, membership and member count.
    """

    async def test(app):
        _owned_groups(portal)
        async with browser(app) as client:
            await sign_in(client)
            mine = await client.get("/api/groups", params={"mine": "true"})
            assert mine.status_code == 200
            body = mine.json()
            assert (body["total"], body["next_start"]) == (2, -1)
            rows = {row["id"]: row for row in body["groups"]}
            assert rows[G2]["title"] == "Sample Group"
            assert (rows[G2]["owner"], rows[G2]["access"]) == ("alice", "private")
            assert (rows[G2]["member_type"], rows[G2]["member_count"]) == ("owner", 1)
            assert (rows[G3]["member_type"], rows[G3]["member_count"]) == ("member", 2)
            search = await client.get("/api/groups")
            # A blank search that comes back empty now falls back to the user's own groups.
            assert search.json()["total"] == 2

    scenario(test)


def test_group_picker_mine_supports_name_search_and_pagination(portal):
    async def test(app):
        _owned_groups(portal)
        async with browser(app) as client:
            await sign_in(client)
            by_name = await client.get("/api/groups", params={"mine": "true", "q": "sample"})
            assert [row["title"] for row in by_name.json()["groups"]] == ["Sample Group"]
            assert by_name.json()["total"] == 1
            assert (await client.get("/api/groups", params={"mine": "true", "q": "zzz"})).json()["total"] == 0
            first = await client.get("/api/groups", params={"mine": "true", "num": 1})
            assert (first.json()["total"], first.json()["next_start"]) == (2, 2)
            second = await client.get("/api/groups", params={"mine": "true", "num": 1, "start": 2})
            assert [row["title"] for row in second.json()["groups"]] == ["Water Team"]

    scenario(test)


def test_group_picker_mine_search_matches_snippet_and_owner_not_only_title(portal):
    """The "مستقبل" repro: the mine search only matched group titles, so an
    Arabic term found nothing when the group title was in English but its
    description named it. The search now matches title, owner, and snippet."""

    async def test(app):
        portal.overrides["community/users/alice"] = lambda request: ok(
            user(
                "alice",
                groups=[
                    group(
                        G2,
                        title="Future of Egypt",
                        owner="alice",
                        access="org",
                        snippet="مستقبل مصر",
                        memberCount=3,
                        userMembership={"username": "alice", "memberType": "owner"},
                    ),
                    group(
                        G3,
                        title="Water Team",
                        owner="owner1",
                        access="org",
                        memberCount=2,
                        userMembership={"username": "alice", "memberType": "member"},
                    ),
                ],
            )
        )
        portal.overrides["community/groups"] = lambda request: ok(page("results", [], total=0))
        async with browser(app) as client:
            await sign_in(client)
            by_arabic = await client.get("/api/groups", params={"mine": "true", "q": "مستقبل"})
            assert [row["title"] for row in by_arabic.json()["groups"]] == ["Future of Egypt"]
            by_owner = await client.get("/api/groups", params={"mine": "true", "q": "owner1"})
            assert [row["title"] for row in by_owner.json()["groups"]] == ["Water Team"]

    scenario(test)


def test_group_search_row_member_count_is_reported_without_an_extra_read(portal):
    async def test(app):
        portal.overrides["community/groups"] = lambda request: ok(
            page("results", [group(G1, memberCount=7)], total=1)
        )
        async with browser(app) as client:
            await sign_in(client)
            response = await client.get("/api/groups")
            assert response.json()["groups"][0]["member_count"] == 7
        assert not any(portal.path(request).endswith("/userList") for request in portal.reads())

    scenario(test)


def test_user_picker_searches_by_name(portal):
    async def test(app):
        portal.overrides["community/users"] = lambda request: ok(
            page("results", [user("bob")] if request.url.params.get("q") == '"bob"' else [])
        )
        async with browser(app) as client:
            await sign_in(client)
            found = await client.get("/api/users", params={"q": "bob"})
            assert [row["username"] for row in found.json()["users"]] == ["bob"]
            assert found.json()["users"][0]["full_name"] == "Synthetic bob"
            assert (await client.get("/api/users", params={"q": "zzz"})).json()["total"] == 0

    scenario(test)
