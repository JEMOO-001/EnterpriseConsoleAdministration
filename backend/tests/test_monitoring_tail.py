"""Actual ASGI WebSocket route, real leases/trace/storage and synthetic outbound Portal only."""

import asyncio
import json
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import pytest

from app.monitoring.logs.tail import TailAdmission
from tests.operations_support import COOKIE, ORIGIN, browser, console, ok, sign_in, sign_out
from tests.test_monitoring_api import log_page

pytest_plugins = ("tests.test_monitoring_api",)
pytestmark = pytest.mark.usefixtures("portal")


class Socket:
    def __init__(self, app, cookie=None, *, origin=ORIGIN, query=b""):
        self.app, self.cookie, self.origin, self.query = app, cookie, origin, query
        self.incoming, self.outgoing = asyncio.Queue(), asyncio.Queue()
        self.task = None
        self.block_frames = False

    async def send_output(self, message):
        if self.block_frames and message["type"] == "websocket.send":
            await asyncio.Event().wait()
        await self.outgoing.put(message)

    async def __aenter__(self):
        headers = [(b"host", b"127.0.0.1")]
        if self.origin is not None:
            headers.append((b"origin", self.origin.encode()))
        if self.cookie:
            headers.append((b"cookie", f"{COOKIE}={self.cookie}".encode()))
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "scheme": "ws",
            "path": "/api/logs/tail",
            "raw_path": b"/api/logs/tail",
            "query_string": self.query,
            "headers": headers,
            "client": ("127.0.0.1", 1234),
            "server": ("127.0.0.1", 80),
            "subprotocols": [],
            "state": {},
        }
        await self.incoming.put({"type": "websocket.connect"})
        self.task = asyncio.create_task(self.app(scope, self.incoming.get, self.send_output))
        return self

    async def __aexit__(self, *error):
        await self.incoming.put({"type": "websocket.disconnect", "code": 1000})
        async with asyncio.timeout(3):
            await self.task

    async def receive(self):
        async with asyncio.timeout(3):
            return await self.outgoing.get()

    async def send(self, value):
        await self.incoming.put({"type": "websocket.receive", "text": json.dumps(value)})


@asynccontextmanager
async def signed_socket(app, **options):
    async with browser(app) as client:
        await sign_in(client)
        async with Socket(app, client.cookies.get(COOKIE), **options) as socket:
            yield client, socket


@pytest.mark.parametrize("origin", [None, "https://foreign.test", ORIGIN])
def test_tail_requires_exact_origin_and_authenticated_cookie_before_acceptance(portal, origin):
    async def run():
        async with console() as app, Socket(app, origin=origin) as socket:
            message = await socket.receive()
            assert message["type"] == "websocket.close"
            assert message["code"] == (4401 if origin == ORIGIN else 4403)
            assert portal.calls == []

    asyncio.run(run())


@pytest.mark.parametrize(
    "selection",
    [
        {"source": "https://foreign.test"},
        {"source": "unconfigured"},
        {"source": "Portal", "from_time": "2026-01-01"},
        {"source": "Portal", "text": "x" * 9000},
        {"source": "Portal", "command": "restart"},
    ],
)
def test_tail_rejects_invalid_or_unconfigured_selection_without_source_contact(portal, selection):
    async def run():
        async with console() as app, signed_socket(app) as (_, socket):
            assert (await socket.receive())["type"] == "websocket.accept"
            count = len(portal.calls)
            await socket.send(selection)
            assert (await socket.receive())["code"] == 4400
            assert len(portal.calls) == count

    asyncio.run(run())


def recent_page():
    page = log_page()
    page["logMessages"][0]["time"] = int((datetime.now(UTC) - timedelta(seconds=20)).timestamp() * 1000)
    page["logMessages"].append(dict(page["logMessages"][0]))
    return page


def test_tail_frames_replace_overlapping_windows_and_keep_actual_private_traces(portal, tmp_path):
    async def run():
        portal.overrides["portaladmin/logs/query"] = lambda _: ok(recent_page())
        async with console() as app, signed_socket(app) as (client, socket):
            app.state.log_tail.POLL_SECONDS = 0.01
            assert (await socket.receive())["type"] == "websocket.accept"
            await socket.send({"source": "Portal"})
            frames = [json.loads((await socket.receive())["text"]) for _ in range(2)]
            for frame in frames:
                assert frame["kind"] == "window" and frame["window_seconds"] == 120
                assert len(frame["inspection"]["result"]["logs"]) == 2
                assert frame["inspection"]["patterns"][0]["count"] == 2
                assert "not a lossless" in frame["interpretation"]
                trace = await client.get(f"/api/traces/{frame['trace_id']}")
                assert trace.status_code == 200 and trace.json()["trace"]["status"] == "succeeded"
                assert trace.json()["steps"][0]["endpoint"] == "portaladmin/logs/query"
                assert not any(
                    secret in json.dumps(frame)
                    for secret in ("private-password", "10.0.0.1", "private-machine", "private-request")
                )
            forms = [parse_qs(call.url.query.decode()) for call in portal.sent("portaladmin/logs/query")]
            assert all(int(form["startTime"][0]) - int(form["endTime"][0]) == 120000 for form in forms)
            await socket.send({"action": "stop"})
            # A final completed window may already be queued; consume until the actual close.
            while (message := await socket.receive())["type"] != "websocket.close":
                pass
            assert message["code"] == 1000

    asyncio.run(run())


def test_sign_out_closes_idle_tail_and_releases_admission(portal):
    async def run():
        async with console() as app, signed_socket(app) as (client, socket):
            assert (await socket.receive())["type"] == "websocket.accept"
            await socket.send({"source": "Portal"})
            assert (await socket.receive())["type"] == "websocket.send"
            count = len(portal.calls)
            await sign_out(client)
            assert (await socket.receive())["code"] == 4401
            assert len(portal.calls) == count
            assert not app.state.tail_admission._actors

    asyncio.run(run())


def test_actor_tail_admission_is_released_after_disconnect(portal):
    async def run():
        async with console() as app, browser(app) as client:
            await sign_in(client)
            cookie = client.cookies.get(COOKIE)
            app.state.tail_admission = TailAdmission(global_cap=2, actor_cap=1)
            async with Socket(app, cookie) as first:
                assert (await first.receive())["type"] == "websocket.accept"
                async with Socket(app, cookie) as second:
                    assert (await second.receive())["code"] == 4429
            async with Socket(app, cookie) as after:
                assert (await after.receive())["type"] == "websocket.accept"

    asyncio.run(run())


def test_slow_initial_selection_times_out_without_contact(portal):
    async def run():
        async with console() as app, signed_socket(app) as (_, socket):
            app.state.log_tail.INPUT_SECONDS = 0.01
            assert (await socket.receive())["type"] == "websocket.accept"
            count = len(portal.calls)
            assert (await socket.receive())["code"] == 4408
            assert len(portal.calls) == count

    asyncio.run(run())


def test_tail_refuses_url_query_credentials_before_acceptance(portal):
    async def run():
        async with console() as app, signed_socket(app, query=b"token=private") as (_, socket):
            count = len(portal.calls)
            assert (await socket.receive())["code"] == 4400
            assert len(portal.calls) == count

    asyncio.run(run())


@pytest.mark.parametrize("blocked", [False, True])
def test_tail_response_bound_or_slow_peer_closes_and_releases_admission(portal, blocked):
    async def run():
        async with console() as app, signed_socket(app) as (_, socket):
            assert (await socket.receive())["type"] == "websocket.accept"
            if blocked:
                app.state.log_tail.SEND_SECONDS = 0.01
                socket.block_frames = True
            else:
                app.state.log_tail.MAX_FRAME = 16
            await socket.send({"source": "Portal"})
            assert (await socket.receive())["code"] == (4408 if blocked else 4409)
            assert not app.state.tail_admission._actors

    asyncio.run(run())


def test_sign_out_cancels_an_inflight_source_and_withholds_its_window(portal):
    async def run():
        started, cancelled = asyncio.Event(), asyncio.Event()

        async def held(_):
            started.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        portal.overrides["portaladmin/logs/query"] = held
        async with console() as app, signed_socket(app) as (client, socket):
            assert (await socket.receive())["type"] == "websocket.accept"
            await socket.send({"source": "Portal"})
            async with asyncio.timeout(2):
                await started.wait()
            await sign_out(client)
            message = await socket.receive()
            assert message["type"] == "websocket.close" and message["code"] == 4401
            assert cancelled.is_set() and not app.state.tail_admission._actors

    asyncio.run(run())
