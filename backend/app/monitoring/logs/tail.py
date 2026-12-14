"""Bounded, session-bound log polling over WebSocket; each frame replaces one window."""

import asyncio
import json
import logging
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Literal

from fastapi import WebSocket
from pydantic import BaseModel, ConfigDict, ValidationError
from starlette.websockets import WebSocketDisconnect

from app.auth.errors import ConsoleAuthError
from app.auth.store import SessionLease
from app.clients.sharing import PortalAuthenticationError
from app.core.clock import Clock
from app.monitoring.logs.log_models import LogFilters
from app.monitoring.models import LogRequest, SourceKey
from app.monitoring.storage import CollectionStorage
from app.operations.catalog import Operation
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import StorageUnavailable


class TailSelection(LogFilters):
    # Time bounds are generated on the backend for each window, not accepted from the browser.
    source: SourceKey = "Portal"


class TailControl(BaseModel):
    model_config = ConfigDict(extra="forbid")
    action: Literal["stop"]


class TailClosed(Exception):
    def __init__(self, code: int):
        self.code = code


class TailAdmission:
    """One-process caps, acquired before acceptance and released on every exit."""

    def __init__(self, global_cap: int = 8, actor_cap: int = 2):
        self.global_cap, self.actor_cap = global_cap, actor_cap
        self._actors: Counter[Actor] = Counter()

    @contextmanager
    def enter(self, actor: Actor) -> Iterator[None]:
        if sum(self._actors.values()) >= self.global_cap or self._actors[actor] >= self.actor_cap:
            raise TailClosed(4429)
        self._actors[actor] += 1
        try:
            yield
        finally:
            self._actors[actor] -= 1
            if not self._actors[actor]:
                del self._actors[actor]


class LogTail:
    MAX_INPUT = 8 * 1024
    MAX_FRAME = 1024 * 1024
    INPUT_SECONDS = 5
    SEND_SECONDS = 3
    POLL_SECONDS = 15
    WINDOW_SECONDS = 120

    def __init__(self, clock: Clock | None = None):
        self.clock = clock or Clock()

    async def receive(self, socket: WebSocket) -> object:
        async with asyncio.timeout(self.INPUT_SECONDS):
            message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1000))
        raw = message.get("text")
        if raw is None or len(raw.encode("utf-8")) > self.MAX_INPUT:
            raise TailClosed(4400)
        try:
            return json.loads(raw)
        except (ValueError, RecursionError):
            raise TailClosed(4400) from None

    async def controls(self, socket: WebSocket) -> None:
        # No source replacement, token or arbitrary request is accepted after initial selection.
        message = await socket.receive()
        if message["type"] == "websocket.disconnect":
            raise WebSocketDisconnect(message.get("code", 1000))
        raw = message.get("text")
        if raw is None or len(raw.encode("utf-8")) > self.MAX_INPUT:
            raise TailClosed(4400)
        try:
            TailControl.model_validate_json(raw)
        except (ValidationError, ValueError, RecursionError):
            raise TailClosed(4400) from None

    async def watch_session(self, lease: SessionLease) -> None:
        while True:
            lease.confirm()
            await asyncio.sleep(1)

    async def produce(self, socket: WebSocket, lease: SessionLease, selection: TailSelection) -> None:
        operations = socket.app.state.operations
        actor = operations.actor(lease)
        while True:
            lease.confirm()
            end = self.clock.now()
            query = LogRequest.model_validate(
                selection.model_dump()
                | {"from_time": end - timedelta(seconds=self.WINDOW_SECONDS), "to_time": end}
            )
            async with operations.traces.record_request(actor, Operation.LOGS_QUERY) as recorder:
                services = socket.app.state.connections.for_session(lease, recorder)
                result = await services.monitoring.logs(query)
                saved = await CollectionStorage(operations.database).save(
                    actor, result, confirm=lease.confirm
                )
                result.retained_id = saved.id
            lease.confirm()
            payload = json.dumps(
                {
                    "kind": "window",
                    "trace_id": recorder.trace_id,
                    "poll_seconds": self.POLL_SECONDS,
                    "window_seconds": self.WINDOW_SECONDS,
                    "interpretation": "Each frame replaces the recent source window. Windows overlap and events may be omitted by polling, native paging or source retention; this is not a lossless event stream.",
                    "inspection": result.model_dump(mode="json"),
                },
                separators=(",", ":"),
            )
            if len(payload.encode()) > self.MAX_FRAME:
                raise TailClosed(4409)
            lease.confirm()
            async with asyncio.timeout(self.SEND_SECONDS):
                await socket.send_text(payload)
            lease.confirm()
            await asyncio.sleep(self.POLL_SECONDS)

    async def run(self, socket: WebSocket, lease: SessionLease) -> None:
        tasks: list[asyncio.Task] = []
        try:
            selection = TailSelection.model_validate(await self.receive(socket))
            if selection.source not in {
                source.key for source in socket.app.state.connections.monitoring_sources()
            }:
                raise TailClosed(4400)
            lease.confirm()
            tasks = [
                asyncio.create_task(self.produce(socket, lease, selection)),
                asyncio.create_task(self.controls(socket)),
                asyncio.create_task(self.watch_session(lease)),
            ]
            done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
            # Surface a failed task even if a simultaneous stop/disconnect also finished.
            for task in done:
                task.result()
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)


async def serve_tail(socket: WebSocket) -> None:
    browser = socket.app.state.browser
    code = 1000
    try:
        if len(socket.headers.getlist("origin")) != 1 or socket.headers.get("origin") != browser.origin:
            raise TailClosed(4403)
        browser.check_read(socket)
        if socket.query_params or socket.scope.get("subprotocols"):
            raise TailClosed(4400)
        lease = socket.app.state.auth_service.operator(browser.session_id(socket), activity=False)
        if not lease.access.admin:
            raise TailClosed(4403)
        operations = socket.app.state.operations
        with socket.app.state.tail_admission.enter(operations.actor(lease)):
            await socket.accept()
            await socket.app.state.log_tail.run(socket, lease)
    except TailClosed as error:
        code = error.code
    except (PortalAuthenticationError, ConsoleAuthError):
        code = 4401
    except (ValidationError, ValueError, RecursionError):
        code = 4400
    except TimeoutError:
        code = 4408
    except (StorageUnavailable, OperationsError):
        code = 4503
    except WebSocketDisconnect:
        return
    except Exception as error:
        code = 4500
        logging.getLogger("enterprise_console").error("Log tail ended: %s", type(error).__name__)
    finally:
        # Slow/closed peers cannot hold admission through an unbounded close write.
        try:
            async with asyncio.timeout(3):
                await socket.close(code)
        except (TimeoutError, WebSocketDisconnect, RuntimeError):
            pass
