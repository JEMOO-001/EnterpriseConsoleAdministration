"""Shared helpers for operation-record tests: a synthetic outbound Portal, the real application
composition on migrated temporary storage, and raw inspection of what was persisted."""

import asyncio
import inspect
import sqlite3
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs

import httpx

from app.auth.browser import BrowserBoundary
from app.core.clock import Clock
from app.core.config import Settings
from app.main import create_app

PORTAL = "https://example.test/portal"
REST = "/portal/sharing/rest/"
ORIGIN = "http://127.0.0.1:5173"
PASSWORD = "synthetic-password-0123"
# Test accounts are Portal administrators unless named here: username -> (role, privileges).
ROLE_FOR: dict[str, tuple[str, list[str]]] = {}
COOKIE = BrowserBoundary(ORIGIN).cookie_name
ITEM = "a" * 32
MAP = "b" * 32


def ok(body) -> httpx.Response:
    return httpx.Response(200, json=body)


class ManualClock(Clock):
    """Controlled wall and monotonic time, starting ten minutes ahead of real time."""

    def __init__(self, start: datetime | None = None):
        self._now = start or datetime.now(UTC) + timedelta(minutes=10)
        self._monotonic = 1_000.0

    def now(self) -> datetime:
        return self._now

    def monotonic(self) -> float:
        return self._monotonic

    def advance(self, seconds: float) -> None:
        self._now += timedelta(seconds=seconds)
        self._monotonic += seconds


class FakePortal:
    """Synthetic outbound Portal. Every request is recorded; any path can be overridden or held."""

    def __init__(self):
        self.calls: list[httpx.Request] = []
        self.overrides: dict[str, Callable] = {}
        self.items = {
            ITEM: {
                "id": ITEM,
                "title": "Item a",
                "type": "Web Experience",
                "owner": "owner1",
                "access": "public",
            },
            MAP: {"id": MAP, "title": "Item b", "type": "Web Map", "owner": "owner1", "access": "org"},
        }

    @staticmethod
    def path(request: httpx.Request) -> str:
        return request.url.path.removeprefix("/portal/")

    def sent(self, path: str) -> list[httpx.Request]:
        return [request for request in self.calls if self.path(request) == path]

    def reads(self) -> list[str]:
        return [
            self.path(request)
            for request in self.calls
            if self.path(request) not in ("sharing/rest/generateToken", "sharing/rest/community/self")
        ]

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        path = self.path(request)
        respond = self.overrides.get(path, self.default)
        response = respond(request)
        return await response if inspect.isawaitable(response) else response

    def default(self, request: httpx.Request) -> httpx.Response:
        path = self.path(request).removeprefix("sharing/rest/")
        if path == "generateToken":
            form = parse_qs(request.content.decode())
            if form.get("password") != [PASSWORD]:
                return ok({"error": {"code": 400}})
            token = f"synthetic-token-{form['username'][0]}"
            return ok({"token": token, "expires": (time.time() + 3600) * 1000, "ssl": True})
        caller = request.headers.get("X-Esri-Authorization", "").removeprefix("Bearer synthetic-token-")
        if path == "community/self":
            # Portal reports the identity exactly as its identity store holds it.
            role, privileges = ROLE_FOR.get(caller, ("org_admin", []))
            return ok(
                {
                    "username": caller,
                    "fullName": "Synthetic",
                    "role": role,
                    "privileges": privileges,
                    "disabled": False,
                }
            )
        if path == "portaladmin/healthCheck":
            return ok({"status": "success"})
        if path == "info":
            return ok({"authInfo": {"isTokenBasedSecurity": True}, "currentVersion": "11.4"})
        if path == "search":
            return ok({"results": [], "total": 0, "nextStart": -1})
        if path == "community/users":
            return ok({"results": [], "total": 0, "nextStart": -1})
        if path.startswith("community/users/"):
            name = path.removeprefix("community/users/")
            return ok({"username": name, "fullName": "Synthetic subject", "groups": [], "privileges": []})
        item_id = path.removeprefix("content/items/").split("/")[0]
        if item_id not in self.items:
            return ok({"error": {"code": 400}})
        if path.endswith("/data"):
            return ok({})
        return ok(self.items[item_id])


def route_outbound(monkeypatch, portal: FakePortal) -> None:
    """The real application lifespan builds its own client; give it a mock transport."""
    real_client = httpx.AsyncClient

    def mocked_client(**options):
        options.setdefault("transport", httpx.MockTransport(portal))
        return real_client(**options)

    monkeypatch.setattr("app.main.httpx.AsyncClient", mocked_client)


def settings(**values) -> Settings:
    return Settings(_env_file=None, portal_url=PORTAL, console_origin=ORIGIN, **values)


@asynccontextmanager
async def console(**values) -> AsyncIterator:
    app = create_app(settings(**values))
    async with app.router.lifespan_context(app):
        yield app


def browser(app, cookie: str | None = None) -> httpx.AsyncClient:
    headers = {"X-Console-Request": "1"}
    if cookie:
        headers["Cookie"] = f"{COOKIE}={cookie}"
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://127.0.0.1", headers=headers
    )


def mutation(csrf: str | None, origin: str = ORIGIN) -> dict:
    headers = {"Origin": origin, "Sec-Fetch-Site": "same-origin"}
    if csrf is not None:
        headers["X-CSRF-Token"] = csrf
    return headers


async def csrf(client: httpx.AsyncClient) -> str:
    return (await client.get("/api/auth/session")).json()["csrf_token"]


async def sign_in(client: httpx.AsyncClient, username: str = "alice") -> None:
    response = await client.post(
        "/api/auth/login",
        json={"username": username, "password": PASSWORD},
        headers=mutation(await csrf(client)),
    )
    assert response.status_code == 200


async def sign_out(client: httpx.AsyncClient) -> None:
    assert (await client.post("/api/auth/logout", headers=mutation(await csrf(client)))).status_code == 200


async def post(client: httpx.AsyncClient, path: str, body: dict | None = None) -> httpx.Response:
    return await client.post(path, json=body, headers=mutation(await csrf(client)))


async def patch(client: httpx.AsyncClient, path: str, body: dict) -> httpx.Response:
    return await client.patch(path, json=body, headers=mutation(await csrf(client)))


async def settle(app_or_worker, seconds: float = 10) -> None:
    """Wait until every job task of a worker has ended (and recorded its outcome)."""
    worker = getattr(getattr(app_or_worker, "state", None), "operations", None)
    worker = worker.worker if worker is not None else app_or_worker
    async with asyncio.timeout(seconds):
        while worker.active_jobs:
            await asyncio.sleep(0.01)


def job_tasks() -> list[asyncio.Task]:
    return [task for task in asyncio.all_tasks() if task.get_name().startswith("console-job")]


def persisted_text(path: Path) -> str:
    """Everything stored: every row of every table, plus the raw database and WAL bytes."""
    connection = sqlite3.connect(path)
    try:
        tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")]
        rows = [repr(row) for table in tables for row in connection.execute(f'SELECT * FROM "{table}"')]
    finally:
        connection.close()
    raw = b"".join(
        Path(f"{path}{suffix}").read_bytes() for suffix in ("", "-wal") if Path(f"{path}{suffix}").exists()
    )
    return "\n".join(rows) + raw.decode("utf-8", errors="ignore")


def table(path: Path, query: str) -> list[tuple]:
    connection = sqlite3.connect(path)
    try:
        return connection.execute(query).fetchall()
    finally:
        connection.close()
