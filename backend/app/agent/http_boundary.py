"""An ASGI boundary rejecting unauthorized requests before any source work."""

import asyncio
import hmac
from collections.abc import Callable
from datetime import datetime

from starlette.responses import JSONResponse

from .clock_protocol import (
    NONCE_BYTES_PATTERN,
    NONCE_HEADER,
    RESERVED_RESPONSE_HEADERS,
    RESPONSE_TIME_HEADER,
    response_time_text,
)


class AgentHttpBoundary:
    def __init__(self, app: Callable, *, credential: bytes, clock: Callable[[], datetime]) -> None:
        self._app = app
        self._credential = credential
        self._clock = clock

    def _clock_headers(self, nonce: bytes) -> list[tuple[bytes, bytes]]:
        # A clock fault omits the pair; the telemetry response itself stays usable.
        try:
            stamp = response_time_text(self._clock()).encode("ascii")
        except Exception:
            return []
        return [(NONCE_HEADER.encode("ascii"), nonce), (RESPONSE_TIME_HEADER.encode("ascii"), stamp)]

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        # Request-local binding: set only after authority and validation, never shared between calls.
        clock_nonce: bytes | None = None

        async def safe_send(message):
            if message["type"] == "http.response.start":
                message["headers"] = [
                    *(
                        header
                        for header in message.get("headers", [])
                        if header[0].lower() not in {b"cache-control", b"pragma"}
                        and header[0].lower() not in RESERVED_RESPONSE_HEADERS
                    ),
                    (b"cache-control", b"no-store"),
                    (b"pragma", b"no-cache"),
                    (b"x-content-type-options", b"nosniff"),
                ]
                # Stamped when the eligible telemetry response starts, after the reader returned.
                if clock_nonce is not None and message.get("status") == 200:
                    message["headers"].extend(self._clock_headers(clock_nonce))
            await send(message)

        async def reject(status: int, code: str, detail: str):
            response = JSONResponse({"detail": detail, "code": code}, status_code=status)
            await response(scope, receive, safe_send)

        if scope["path"] != "/v1/telemetry":
            await reject(404, "not_found", "The requested agent endpoint is unavailable.")
            return
        headers = scope.get("headers", [])
        credentials = [value for name, value in headers if name.lower() == b"x-agent-read-key"]
        supplied = credentials[0] if len(credentials) == 1 and len(credentials[0]) <= 256 else b""
        if not hmac.compare_digest(supplied, self._credential):
            await reject(401, "unauthorized", "An agent read credential is required.")
            return
        if any(name.lower() in {b"origin", b"cookie"} for name, _ in headers):
            await reject(403, "browser_request_rejected", "Browser requests are not accepted by this agent.")
            return
        if scope["method"] != "GET":
            await reject(405, "method_not_allowed", "Only the telemetry read operation is supported.")
            return
        if scope.get("query_string"):
            await reject(400, "invalid_request", "Telemetry requests do not accept parameters.")
            return
        nonces = [value for name, value in headers if name.lower() == NONCE_HEADER.encode("ascii")]
        if nonces and (len(nonces) != 1 or NONCE_BYTES_PATTERN.fullmatch(nonces[0]) is None):
            await reject(400, "invalid_request", "The telemetry clock binding is invalid.")
            return
        lengths = [value for name, value in headers if name.lower() == b"content-length"]
        if (
            len(lengths) > 1
            or lengths
            and lengths[0] != b"0"
            or any(name.lower() == b"transfer-encoding" for name, _ in headers)
        ):
            await reject(400, "invalid_request", "Telemetry requests do not accept a body.")
            return
        # Even with absent/false Content-Length, stream at most 512 bytes; never
        # accumulate a body. A two-second total deadline bounds slow bodies.
        body_size = 0
        try:
            async with asyncio.timeout(2):
                while True:
                    message = await receive()
                    if message["type"] == "http.disconnect":
                        return
                    if message["type"] != "http.request":
                        await reject(400, "invalid_request", "The telemetry request is invalid.")
                        return
                    body_size += len(message.get("body", b""))
                    if body_size > 512:
                        await reject(413, "body_limit", "The telemetry request exceeds the body limit.")
                        return
                    if not message.get("more_body", False):
                        break
        except TimeoutError:
            await reject(408, "request_timeout", "The telemetry request did not complete in time.")
            return
        except Exception:
            await reject(400, "invalid_request", "The telemetry request is invalid.")
            return
        if body_size:
            await reject(400, "invalid_request", "Telemetry requests do not accept a body.")
            return

        async def empty_receive():
            return {"type": "http.request", "body": b"", "more_body": False}

        clock_nonce = nonces[0] if nonces else None
        await self._app(scope, empty_receive, safe_send)
