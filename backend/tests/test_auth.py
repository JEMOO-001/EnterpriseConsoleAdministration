import asyncio
import logging
import time
from contextlib import asynccontextmanager
from datetime import datetime
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.auth.browser import BrowserBoundary
from app.auth.connections import ConnectionFactory
from app.auth.errors import ConsoleAuthError
from app.auth.limiter import LoginRateLimiter
from app.auth.service import AuthService
from app.auth.store import SessionStore
from app.clients.portal import PortalClient
from app.clients.portal_auth import PortalAuthClient, PortalIdentity
from app.content.extractor import ReferenceExtractor
from app.core.config import Settings, is_local_network_host
from app.health.service import HealthService
from app.main import create_app

A, B = "a" * 32, "b" * 32
PORTAL = "https://example.test/portal"
ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "synthetic-password-0123"
COOKIE = BrowserBoundary(ORIGIN).cookie_name


class Clock:
    def __init__(self):
        self.mono, self.wall = 1000.0, 1_800_000_000.0

    def monotonic(self) -> float:
        return self.mono

    def time(self) -> float:
        return self.wall

    def advance(self, seconds: float) -> None:
        self.mono += seconds
        self.wall += seconds


def item(item_id=A, owner="owner", sharing="public"):
    return {
        "id": item_id,
        "title": f"Item {item_id[0]}",
        "type": "Web Map",
        "owner": owner,
        "access": sharing,
    }


class FakePortal:
    """Synthetic Portal: records every request; individual paths can be overridden."""

    def __init__(self, wall):
        self.wall = wall
        self.calls: list[httpx.Request] = []
        self.expires_in = 3600
        self.overrides = {}
        self.token_gate: asyncio.Event | None = None
        self.item_gate: asyncio.Event | None = None
        self.item_entered = asyncio.Event()

    def sent(self, suffix: str) -> list[httpx.Request]:
        return [request for request in self.calls if request.url.path.endswith(suffix)]

    @staticmethod
    def user(request: httpx.Request) -> str:
        bearer = request.headers.get("X-Esri-Authorization")
        return bearer.removeprefix("Bearer synthetic-token-") if bearer else "anonymous"

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = request.url.path
        for suffix, respond in self.overrides.items():
            if path.endswith(suffix):
                return respond()
        if path.endswith("/generateToken"):
            if self.token_gate:
                await self.token_gate.wait()
            form = {key: values[0] for key, values in parse_qs(request.content.decode()).items()}
            if form.get("password") != PASSWORD:
                error = {"code": 400, "message": "Unable to generate token.", "details": ["private-detail"]}
                return httpx.Response(200, json={"error": error})
            expires = (self.wall() + self.expires_in) * 1000
            return httpx.Response(
                200, json={"token": f"synthetic-token-{form['username']}", "expires": expires, "ssl": True}
            )
        if path.endswith("/community/self"):
            return httpx.Response(
                200,
                json={
                    "username": self.user(request),
                    "fullName": "Synthetic User",
                    "role": "org_user",
                    "orgId": "org1",
                    "email": "private-email",
                    "groups": [{"id": "private-group"}],
                    "privileges": ["private-privilege"],
                    "disabled": False,
                },
            )
        if path.endswith("healthCheck") or path.endswith("/info"):
            return httpx.Response(200, json={"status": "success", "currentVersion": 11.4})
        if path.endswith("/search"):
            return httpx.Response(
                200, json={"results": [item(owner=self.user(request))], "total": 1, "nextStart": -1}
            )
        if path.endswith("/data"):
            return httpx.Response(200, json={})
        if self.item_gate:
            self.item_entered.set()
            await self.item_gate.wait()
        return httpx.Response(200, json=item(path.rsplit("/", 1)[-1], owner=self.user(request)))


@asynccontextmanager
async def console(portal: FakePortal, clock: Clock):
    settings = Settings(_env_file=None, portal_url=PORTAL)
    app = create_app(settings)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.MockTransport(portal)) as http,
    ):
        app.state.health_service = HealthService(PortalClient(http, PORTAL, 30000), settings)
        connections = ConnectionFactory(http, PORTAL, ORIGIN, ReferenceExtractor(PORTAL))
        anonymous = connections.anonymous()
        app.state.connections = connections
        app.state.content_service = anonymous.content
        app.state.dependency_service = anonymous.dependencies
        app.state.access_service = anonymous.access
        app.state.auth_service = AuthService(
            PortalAuthClient(http, PORTAL, ORIGIN, clock.time),
            SessionStore(clock.monotonic, clock.time),
            LoginRateLimiter(clock.monotonic),
            PORTAL,
        )
        yield app


def browser(app, cookie: str | None = None) -> httpx.AsyncClient:
    headers = {"X-Console-Request": "1"}
    if cookie:
        headers["Cookie"] = f"{COOKIE}={cookie}"
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1", headers=headers
    )


def mutation(csrf: str | None, **extra) -> dict:
    headers = {"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin", **extra}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    return headers


async def sign_in(client, username="alice", password=PASSWORD):
    csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
    return await client.post(
        "/api/auth/login", json={"username": username, "password": password}, headers=mutation(csrf)
    )


def scenario(test):
    clock = Clock()
    portal = FakePortal(clock.time)

    async def run():
        async with console(portal, clock) as app:
            await test(app, portal, clock)

    asyncio.run(run())


def test_sign_in_handshake_keeps_credentials_server_side(caplog):
    caplog.set_level(logging.DEBUG)

    async def test(app, portal, clock):
        async with browser(app) as client:
            first = await client.get("/api/auth/session")
            assert first.json()["state"] == "anonymous"
            assert first.json()["identity"] is None and first.json()["idle_timeout_minutes"] == 15
            cookie = first.headers["set-cookie"].lower()
            assert all(part in cookie for part in ("httponly", "samesite=strict", "path=/api"))
            assert not any(part in cookie for part in ("secure", "max-age", "expires"))
            preauth = client.cookies[COOKIE]

            response = await sign_in(client)
            assert response.status_code == 200
            body = response.json()
            assert body["state"] == "authenticated"
            assert body["identity"] == {
                "username": "alice",
                "full_name": "Synthetic User",
                "role": "org_user",
                "org_id": "org1",
                "capabilities": [],
            }
            assert body["context_id"] != first.json()["context_id"]
            assert body["csrf_token"] != first.json()["csrf_token"]
            assert client.cookies[COOKIE] != preauth
            assert not any(secret in response.text for secret in (PASSWORD, "synthetic-token", "private"))

            [token_request] = portal.sent("/generateToken")
            assert token_request.method == "POST" and token_request.url.query == b""
            assert parse_qs(token_request.content.decode()) == {
                "f": ["json"],
                "username": ["alice"],
                "password": [PASSWORD],
                "client": ["referer"],
                "referer": [ORIGIN],
                "expiration": ["60"],
            }
            assert token_request.headers["Referer"] == ORIGIN
            [identity_request] = portal.sent("/community/self")
            assert identity_request.headers["X-Esri-Authorization"] == "Bearer synthetic-token-alice"
            assert identity_request.headers["Referer"] == ORIGIN
            assert PASSWORD not in str(identity_request.url) + identity_request.content.decode()

            detail = await client.get(f"/api/content/{A}")
            assert detail.status_code == 200
            assert detail.json()["scope"] == "Signed-in Portal user alice"
            assert detail.json()["item"]["owner"] == "alice"
            read = portal.sent(f"/{A}")[-1]
            assert read.headers["Referer"] == ORIGIN and "synthetic-token" not in str(read.url)
            assert "synthetic-token" not in detail.text

            store = app.state.auth_service._store
            for record in store._records.values():
                assert PASSWORD not in repr(record) and "synthetic-token" not in repr(record)
            secrets = (PASSWORD, "synthetic-token", "alice", preauth, client.cookies[COOKIE])
            assert not any(secret in entry.getMessage() for entry in caplog.records for secret in secrets)

    scenario(test)


def test_cookie_names_and_console_origin_are_bound_to_loopback(monkeypatch):
    monkeypatch.delenv("CONSOLE_ORIGIN", raising=False)
    monkeypatch.setenv("CONSOLE_CONSOLE_ORIGIN", "http://127.0.0.1:9999")
    assert BrowserBoundary("http://127.0.0.1:5174").cookie_name != COOKIE
    assert Settings(_env_file=None).console_origin == ORIGIN
    monkeypatch.setenv("CONSOLE_ORIGIN", "http://localhost:5174")
    assert Settings(_env_file=None).console_origin == "http://localhost:5174"
    assert Settings(_env_file=None, console_origin=ORIGIN).console_origin == ORIGIN
    monkeypatch.setenv("CONSOLE_ORIGIN", "http://evil.test:5173")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    monkeypatch.delenv("CONSOLE_ORIGIN")
    for value in ("http://localhost:5173", "https://127.0.0.1:8443", "http://[::1]:5173"):
        assert Settings(_env_file=None, console_origin=value).console_origin == value
    for value in (
        "http://example.com:5173",
        "http://10.0.0.5:5173",
        "http://127.0.0.1:5173/app",
        "http://user@127.0.0.1:5173",
        "http://127.0.0.1:5173?next=1",
        "ftp://127.0.0.1",
    ):
        with pytest.raises(ValidationError):
            Settings(_env_file=None, console_origin=value)


@pytest.mark.parametrize(
    "hostname",
    [
        "localhost",
        "127.0.0.1",
        "::1",
        "10.0.0.5",
        "172.16.0.1",
        "172.31.255.255",
        "192.168.1.13",
        "169.254.1.2",
        "fc00::1",
        "fe80::1",
    ],
)
def test_local_network_host_accepts_loopback_and_private_addresses(hostname):
    assert is_local_network_host(hostname) is True


@pytest.mark.parametrize(
    "hostname",
    [
        "example.com",
        "8.8.8.8",
        "172.32.0.1",
        # Documentation range: `is_private` is True for it, but it is not on
        # this machine's local network.
        "203.0.113.5",
        "192.0.2.1",
        "",
    ],
)
def test_local_network_host_rejects_public_and_documentation_addresses(hostname):
    assert is_local_network_host(hostname) is False


def test_local_network_origin_is_accepted_on_the_console_port():
    async def test(app, portal, clock):
        async with browser(app) as client:
            csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
            valid = {"username": "alice", "password": PASSWORD}
            for origin in (
                "http://192.168.1.13:5174",
                "http://8.8.8.8:5173",
                "http://203.0.113.5:5173",
            ):
                response = await client.post(
                    "/api/auth/login",
                    json=valid,
                    headers=mutation(csrf, Origin=origin),
                )
                assert (response.status_code, response.json()["code"]) == (403, "ORIGIN_REJECTED")
            response = await client.post(
                "/api/auth/login",
                json=valid,
                headers=mutation(csrf, Origin="http://192.168.1.13:5173"),
            )
            assert response.status_code == 200
            assert response.json()["state"] == "authenticated"

        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://192.168.1.13",
            headers={"X-Console-Request": "1"},
        ) as lan_client:
            assert (await lan_client.get("/api/auth/session")).status_code == 200
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://8.8.8.8",
            headers={"X-Console-Request": "1"},
        ) as public_client:
            assert (await public_client.get("/api/auth/session")).status_code == 400

    scenario(test)


@pytest.mark.parametrize(
    "respond,status,code",
    [
        (None, 401, "INVALID_CREDENTIALS"),
        (
            lambda: httpx.Response(200, json={"token": "", "expires": 2_000_000_000_000}),
            502,
            "INVALID_RESPONSE",
        ),
        (lambda: httpx.Response(200, json={"token": "t", "expires": 1000}), 502, "INVALID_RESPONSE"),
        (lambda: httpx.Response(200, json={"token": "t", "expires": True}), 502, "INVALID_RESPONSE"),
        (
            lambda: httpx.Response(200, json={"token": "t", "expires": "9999999999999"}),
            502,
            "INVALID_RESPONSE",
        ),
        (lambda: httpx.Response(200, text="<html>private-detail</html>"), 502, "INVALID_RESPONSE"),
        (
            lambda: httpx.Response(302, headers={"Location": "https://idp.test/private-detail"}),
            502,
            "HTTP_RESPONSE",
        ),
    ],
)
def test_rejected_sign_in_is_generic_and_never_retried(respond, status, code):
    async def test(app, portal, clock):
        if respond:
            portal.overrides["/generateToken"] = respond
        async with browser(app) as client:
            before = (await client.get("/api/auth/session")).json()
            response = await sign_in(client, password=PASSWORD if respond else "wrong-password")
            assert (response.status_code, response.json()["code"]) == (status, code)
            assert set(response.json()) == {"detail", "code"}
            assert "private-detail" not in response.text and "password" not in response.text
            assert len(portal.sent("/generateToken")) == 1
            assert portal.sent("/community/self") == []
            after = (await client.get("/api/auth/session")).json()
            assert after["state"] == "anonymous" and after["context_id"] == before["context_id"]

    scenario(test)


@pytest.mark.parametrize(
    "identity",
    [
        {"error": {"code": 498, "message": "private-detail"}},
        {"username": "mallory", "role": "org_user"},
        {"username": "alice", "role": "org_user", "disabled": True},
        {"fullName": "No user", "role": "org_user"},
        {"username": "alice"},
        [],
    ],
)
def test_portal_identity_must_be_confirmed(identity):
    async def test(app, portal, clock):
        portal.overrides["/community/self"] = lambda: httpx.Response(200, json=identity)
        async with browser(app) as client:
            response = await sign_in(client)
            assert response.status_code in (401, 502)
            assert "synthetic-token" not in response.text and "private-detail" not in response.text
            assert (await client.get("/api/auth/session")).json()["state"] == "anonymous"
            await client.get(f"/api/content/{A}")
            assert "X-Esri-Authorization" not in portal.sent(f"/{A}")[-1].headers

    scenario(test)


def test_requests_require_console_origin_csrf_and_bounded_input():
    async def test(app, portal, clock):
        async with browser(app) as client:
            csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
            valid = {"username": "alice", "password": PASSWORD}

            async def oversized_stream():
                yield b'{"username": "alice", "password": "'
                yield b"x" * 9000
                yield b'"}'

            cases = [
                (dict(json=valid, headers={"X-CSRF-Token": csrf}), 403, "ORIGIN_REJECTED"),
                (
                    dict(json=valid, headers=mutation(csrf, Origin="http://127.0.0.1:5174")),
                    403,
                    "ORIGIN_REJECTED",
                ),
                (
                    dict(json=valid, headers=mutation(csrf, **{"Sec-Fetch-Site": "cross-site"})),
                    403,
                    "ORIGIN_REJECTED",
                ),
                (dict(json=valid, headers=mutation(None)), 403, "CSRF_REJECTED"),
                (dict(json=valid, headers=mutation("forged")), 403, "CSRF_REJECTED"),
                (dict(content=b"{}", headers=mutation(csrf, **{"Content-Type": "text/plain"})), 415, None),
                (
                    dict(json={**valid, "password": "x" * 9000}, headers=mutation(csrf)),
                    413,
                    "REQUEST_TOO_LARGE",
                ),
                (
                    dict(
                        content=oversized_stream(),
                        headers=mutation(csrf, **{"Content-Type": "application/json"}),
                    ),
                    413,
                    None,
                ),
                (
                    dict(
                        content=b"{not json", headers=mutation(csrf, **{"Content-Type": "application/json"})
                    ),
                    422,
                    None,
                ),
                (
                    dict(json={**valid, "password": PASSWORD * 20}, headers=mutation(csrf)),
                    422,
                    "INVALID_INPUT",
                ),
                (dict(json={**valid, "remember": True}, headers=mutation(csrf)), 422, "INVALID_INPUT"),
                (
                    dict(json={"username": " ", "password": PASSWORD}, headers=mutation(csrf)),
                    422,
                    "INVALID_INPUT",
                ),
                (
                    dict(json={"username": "alice", "password": 7}, headers=mutation(csrf)),
                    422,
                    "INVALID_INPUT",
                ),
            ]
            for request, status, code in cases:
                response = await client.post("/api/auth/login", **request)
                assert response.status_code == status
                assert set(response.json()) == {"detail", "code"}
                assert code is None or response.json()["code"] == code
                assert PASSWORD not in response.text and "xxxx" not in response.text
            assert (await client.post("/api/auth/logout", headers=mutation(None))).status_code == 403
            assert (
                await client.post("/api/auth/anonymous", headers={"X-CSRF-Token": csrf})
            ).status_code == 403
            assert (
                await client.get("/api/auth/session", headers={"X-Console-Request": "0"})
            ).status_code == 403
            assert (
                await client.get("/api/auth/session", headers={"Origin": "https://evil.test"})
            ).status_code == 403
            cross_site = await client.get(f"/api/content/{A}", headers={"Sec-Fetch-Site": "cross-site"})
            assert cross_site.status_code == 403
            assert portal.calls == []
            assert (await sign_in(client)).status_code == 200

    scenario(test)


def test_rate_limit_counts_failures_and_recovers():
    async def test(app, portal, clock):
        async with browser(app) as client:
            for _ in range(5):
                assert (await sign_in(client, password="wrong-password")).status_code == 401
            limited = await sign_in(client)
            assert limited.status_code == 429 and limited.json()["code"] == "RATE_LIMITED"
            assert 0 < int(limited.headers["retry-after"]) <= 900
            assert len(portal.sent("/generateToken")) == 5
            clock.advance(15 * 60)
            assert (await sign_in(client)).status_code == 200
            assert len(portal.sent("/generateToken")) == 6

    scenario(test)


def test_sign_out_and_anonymous_end_the_session_server_side():
    async def test(app, portal, clock):
        async with browser(app) as client:
            signed_in = (await sign_in(client)).json()
            old_cookie = client.cookies[COOKIE]
            signed_out = await client.post("/api/auth/logout", headers=mutation(signed_in["csrf_token"]))
            assert signed_out.json()["state"] == "anonymous" and signed_out.json()["identity"] is None
            assert signed_out.json()["context_id"] != signed_in["context_id"]
            assert client.cookies[COOKIE] != old_cookie
            assert (await client.get(f"/api/content/{A}")).json()["item"]["owner"] == "anonymous"
            stale = await client.post("/api/auth/logout", headers=mutation(signed_in["csrf_token"]))
            assert stale.status_code == 403

            again = (await sign_in(client)).json()
            chosen = await client.post("/api/auth/anonymous", headers=mutation(again["csrf_token"]))
            assert chosen.json()["state"] == "anonymous"
            assert (await client.get("/api/content")).json()["scope"] == "Anonymous Portal visibility"

        async with browser(app, cookie=old_cookie) as replay:
            ended = await replay.get(f"/api/content/{A}")
            assert ended.status_code == 401 and ended.json()["code"] == "SESSION_EXPIRED"
            status = (await replay.get("/api/auth/session")).json()
            assert status["state"] == "expired" and status["identity"] is None

    scenario(test)


def test_two_browsers_keep_isolated_identities():
    async def test(app, portal, clock):
        async with browser(app) as alice, browser(app) as bob:
            assert (await sign_in(alice, "alice")).status_code == 200
            assert (await sign_in(bob, "bob")).status_code == 200
            reads = await asyncio.gather(
                *(client.get(f"/api/content/{A}") for client in (alice, bob, alice, bob))
            )
            assert [read.json()["item"]["owner"] for read in reads] == ["alice", "bob", "alice", "bob"]
            csrf = (await alice.get("/api/auth/session")).json()["csrf_token"]
            await alice.post("/api/auth/logout", headers=mutation(csrf))
            assert (await bob.get(f"/api/content/{A}")).json()["item"]["owner"] == "bob"
            assert (await alice.get(f"/api/content/{A}")).json()["item"]["owner"] == "anonymous"

    scenario(test)


def remaining(status: dict, clock: Clock) -> float:
    return datetime.fromisoformat(status["expires_at"]).timestamp() - clock.time()


def test_idle_timeout_ignores_status_polling_but_counts_content_reads():
    async def test(app, portal, clock):
        async with browser(app) as polled, browser(app) as active:
            signed_in = (await sign_in(polled)).json()
            assert remaining(signed_in, clock) == pytest.approx(15 * 60, abs=1e-3)
            clock.advance(10 * 60)
            polled_status = (await polled.get("/api/auth/session")).json()
            assert polled_status["state"] == "authenticated"
            assert polled_status["expires_at"] == signed_in["expires_at"]
            assert remaining(polled_status, clock) == pytest.approx(5 * 60, abs=1e-3)
            await sign_in(active, "bob")
            clock.advance(5 * 60)
            ended = (await polled.get("/api/auth/session")).json()
            assert ended["state"] == "expired" and ended["expires_at"] is None
            assert (await polled.get(f"/api/content/{A}")).status_code == 401
            assert (await polled.get("/api/auth/session")).json()["state"] == "expired"

            assert (await active.get(f"/api/content/{A}")).status_code == 200
            renewed = (await active.get("/api/auth/session")).json()
            assert remaining(renewed, clock) == pytest.approx(15 * 60, abs=1e-3)
            clock.advance(15 * 60 - 1)
            assert (await active.get("/api/auth/session")).json()["state"] == "authenticated"
            clock.advance(1)
            assert (await active.get("/api/auth/session")).json()["state"] == "expired"

    scenario(test)


@pytest.mark.parametrize("portal_minutes,absolute_seconds", [(20, 20 * 60 - 30), (120, 60 * 60)])
def test_absolute_expiry_is_capped_by_portal_token(portal_minutes, absolute_seconds):
    async def test(app, portal, clock):
        portal.expires_in = portal_minutes * 60
        async with browser(app) as client:
            status = (await sign_in(client)).json()
            assert remaining(status, clock) == pytest.approx(15 * 60, abs=1e-3)
            elapsed = 0
            while elapsed + 5 * 60 < absolute_seconds:
                clock.advance(5 * 60)
                elapsed += 5 * 60
                assert (await client.get(f"/api/content/{A}")).status_code == 200
                status = (await client.get("/api/auth/session")).json()
                expected = min(absolute_seconds - elapsed, 15 * 60)
                assert remaining(status, clock) == pytest.approx(expected, abs=1e-3)
            clock.advance(absolute_seconds - elapsed)
            assert (await client.get(f"/api/content/{A}")).status_code == 401
            ended = (await client.get("/api/auth/session")).json()
            assert ended["state"] == "expired" and ended["expires_at"] is None

    scenario(test)


def test_account_switch_at_capacity_replaces_its_own_session(monkeypatch):
    monkeypatch.setattr(SessionStore, "MAX_AUTHENTICATED", 2)

    async def test(app, portal, clock):
        async with browser(app) as first, browser(app) as second, browser(app) as third:
            assert (await sign_in(first, "alice")).status_code == 200
            assert (await sign_in(second, "bob")).status_code == 200
            switched = await sign_in(first, "carol")
            assert switched.status_code == 200 and switched.json()["identity"]["username"] == "carol"
            assert (await first.get(f"/api/content/{A}")).json()["item"]["owner"] == "carol"

            issued = len(portal.sent("/generateToken"))
            full = await sign_in(third, "dave")
            assert (full.status_code, full.json()["code"]) == (503, "SESSION_CAPACITY")
            assert len(portal.sent("/generateToken")) == issued
            assert (await third.get("/api/auth/session")).json()["state"] == "anonymous"

            csrf = (await second.get("/api/auth/session")).json()["csrf_token"]
            await second.post("/api/auth/logout", headers=mutation(csrf))
            assert (await sign_in(third, "dave")).status_code == 200

    scenario(test)


def test_ended_sessions_never_fall_back_to_configured_token(monkeypatch):
    portal = FakePortal(time.time)
    real_client = httpx.AsyncClient

    def mocked_client(**options):
        options.setdefault("transport", httpx.MockTransport(portal))
        return real_client(**options)

    monkeypatch.setattr("app.main.httpx.AsyncClient", mocked_client)

    async def run():
        app = create_app(
            Settings(_env_file=None, portal_url=PORTAL, portal_token=SecretStr("synthetic-env-token"))
        )
        async with app.router.lifespan_context(app):
            async with browser(app) as client:
                anonymous = await client.get(f"/api/content/{A}")
                assert anonymous.json()["scope"] == "Anonymous Portal visibility"
                assert (await sign_in(client)).status_code == 200
                csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
                await client.post("/api/auth/logout", headers=mutation(csrf))
                assert (await client.get(f"/api/content/{A}")).json()["item"]["owner"] == "anonymous"
            calls = len(portal.calls)
            async with browser(app, cookie="forged-session") as forged:
                assert (await forged.get(f"/api/content/{A}")).status_code == 401
                assert (await forged.get(f"/api/dependencies/{A}")).status_code == 401
                assert len(portal.calls) == calls
                assert (await forged.get("/api/auth/session")).json()["state"] == "expired"
                health = await forged.get("/api/health/overview")
                assert health.status_code == 200 and "set-cookie" not in health.headers
            item_reads = [request for request in portal.calls if "/content/items/" in request.url.path]
            assert all(
                request.headers.get("X-Esri-Authorization") in (None, "Bearer synthetic-token-alice")
                for request in item_reads
            )
            assert not any("synthetic-env-token" in str(request.headers) for request in portal.calls)

    asyncio.run(run())


@pytest.mark.parametrize(
    "route,suffix,respond",
    [
        (f"/api/content/{A}", f"/{A}/data", lambda: httpx.Response(200, json={"error": {"code": 498}})),
        (f"/api/dependencies/{A}", f"/{B}", lambda: httpx.Response(200, json={"error": {"code": 499}})),
        (f"/api/access/{A}", f"/{B}", lambda: httpx.Response(200, json={"error": {"code": 498}})),
        ("/api/content", "/search", lambda: httpx.Response(401)),
        ("/api/content", "/search", lambda: httpx.Response(498)),
        (f"/api/content/{A}", f"/{A}", lambda: httpx.Response(499)),
        (f"/api/dependencies/{A}", f"/{B}", lambda: httpx.Response(498)),
    ],
)
def test_rejected_session_token_returns_401_through_detail_and_graph(route, suffix, respond):
    async def test(app, portal, clock):
        portal.overrides[f"/{A}/data"] = lambda: httpx.Response(
            200, json={"webmap": B, "other": {"itemId": A}}
        )
        portal.overrides[suffix] = respond
        async with browser(app) as client:
            await sign_in(client)
            rejected = await client.get(route)
            assert rejected.status_code == 401 and rejected.json()["code"] == "SESSION_EXPIRED"
            assert (await client.get("/api/auth/session")).json()["state"] == "expired"
            calls = len(portal.calls)
            assert (await client.get(f"/api/content/{A}")).status_code == 401
            assert len(portal.calls) == calls

    scenario(test)


@pytest.mark.parametrize("status", [498, 499])
def test_anonymous_plain_http_498_499_keep_the_generic_failure(status):
    async def test(app, portal, clock):
        portal.overrides["/search"] = lambda: httpx.Response(status)
        async with browser(app) as client:
            for _ in ("no cookie", "pre-auth cookie"):
                response = await client.get("/api/content")
                assert (response.status_code, response.json()["code"]) == (502, "HTTP_RESPONSE")
                assert (await client.get("/api/auth/session")).json()["state"] == "anonymous"

    scenario(test)


def test_item_permission_errors_do_not_end_the_session_and_anonymous_499_is_not_visible():
    async def test(app, portal, clock):
        portal.overrides[f"/{A}/data"] = lambda: httpx.Response(200, json={"webmap": B})
        portal.overrides[f"/{B}"] = lambda: httpx.Response(200, json={"error": {"code": 403}})
        async with browser(app) as client:
            await sign_in(client)
            report = await client.get(f"/api/dependencies/{A}")
            assert report.status_code == 200
            assert next(node for node in report.json()["nodes"] if node["key"] == B)["state"] == "unavailable"
            assert (await client.get("/api/auth/session")).json()["state"] == "authenticated"
        portal.overrides[f"/{B}"] = lambda: httpx.Response(200, json={"error": {"code": 499}})
        async with browser(app) as anonymous:
            report = await anonymous.get(f"/api/dependencies/{A}")
            assert report.status_code == 200
            assert next(node for node in report.json()["nodes"] if node["key"] == B)["state"] == "unavailable"

    scenario(test)


def test_late_response_after_sign_out_is_withheld():
    async def test(app, portal, clock):
        async with browser(app) as client:
            csrf = (await sign_in(client)).json()["csrf_token"]
            portal.item_gate = asyncio.Event()
            pending = asyncio.create_task(client.get(f"/api/content/{A}"))
            await portal.item_entered.wait()
            assert (await client.post("/api/auth/logout", headers=mutation(csrf))).status_code == 200
            portal.item_gate.set()
            late = await pending
            assert late.status_code == 401 and "alice" not in late.text

    scenario(test)


def test_concurrent_sign_in_for_one_session_reaches_portal_once():
    async def test(app, portal, clock):
        portal.token_gate = asyncio.Event()
        async with browser(app) as client:
            csrf = (await client.get("/api/auth/session")).json()["csrf_token"]
            body = {"username": "alice", "password": PASSWORD}
            first = asyncio.create_task(client.post("/api/auth/login", json=body, headers=mutation(csrf)))
            second = asyncio.create_task(client.post("/api/auth/login", json=body, headers=mutation(csrf)))
            while not portal.sent("/generateToken"):
                await asyncio.sleep(0)
            await asyncio.wait({second}, timeout=1)
            portal.token_gate.set()
            statuses = sorted([(await first).status_code, (await second).status_code])
            assert statuses == [200, 409]
            assert len(portal.sent("/generateToken")) == 1

    scenario(test)


def test_session_store_is_bounded_and_keeps_tokens_private(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(SessionStore, "MAX_UNAUTHENTICATED", 3)
    store = SessionStore(clock.monotonic, clock.time)
    _, pending = store.issue()
    session_id, signed_in = store.establish(
        pending,
        PortalIdentity("alice", "", "org_user", None),
        SecretStr("synthetic-token"),
        clock.time() + 3600,
    )
    for _ in range(10):
        clock.advance(1)
        store.issue()
    assert len(store._records) == 3 + 1
    assert store.find(session_id) is signed_in
    assert session_id not in store._records and "synthetic-token" not in repr(signed_in)
    assert store.lease(signed_in).token().get_secret_value() == "synthetic-token"

    # establish() re-checks capacity after Portal returns, so a race cannot exceed the limit.
    monkeypatch.setattr(SessionStore, "MAX_AUTHENTICATED", 1)
    identity = PortalIdentity("bob", "", "org_user", None)
    _, newcomer = store.issue()
    with pytest.raises(ConsoleAuthError) as full:
        store.establish(newcomer, identity, SecretStr("synthetic-token-2"), clock.time() + 3600)
    assert (full.value.status, full.value.code) == (503, "SESSION_CAPACITY")
    switched_id, switched = store.establish(
        signed_in, identity, SecretStr("synthetic-token-2"), clock.time() + 3600
    )
    assert store.find(session_id) is None and store.find(switched_id) is switched
