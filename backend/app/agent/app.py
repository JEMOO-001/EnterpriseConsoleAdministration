"""Optional standalone factory. Importing it neither launches nor wires an agent."""

from collections.abc import Callable
from datetime import UTC, datetime
from threading import Lock

from fastapi import FastAPI
from pydantic import SecretStr
from starlette.responses import JSONResponse, Response

from .http_boundary import AgentHttpBoundary
from .models import AgentTelemetry
from .reader import AgentReader


def create_agent_app(
    reader: AgentReader,
    read_credential: SecretStr,
    *,
    max_response_bytes: int = 1024 * 1024,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> FastAPI:
    """One fixed authenticated operation; a separate backend-only credential.

    `clock` stamps the optional nonce-bound response time; it never changes the body.
    """
    if not isinstance(read_credential, SecretStr):
        raise ValueError("A separate secret agent read credential is required.")
    credential = read_credential.get_secret_value()
    if (
        not 32 <= len(credential) <= 256
        or not credential.isascii()
        or any(ord(char) <= 32 or ord(char) == 127 for char in credential)
    ):
        raise ValueError("The agent read credential does not meet the configured bounds.")
    if type(max_response_bytes) is not int or not 1024 <= max_response_bytes <= 1024 * 1024:
        raise ValueError("The telemetry response limit is invalid.")
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, redirect_slashes=False, debug=False)
    app.add_middleware(AgentHttpBoundary, credential=credential.encode("ascii"), clock=clock)
    read_gate = Lock()

    @app.get("/v1/telemetry", response_class=Response)
    def telemetry() -> Response:
        if not read_gate.acquire(blocking=False):
            return JSONResponse(
                {"detail": "A telemetry read is already in progress.", "code": "agent_busy"}, status_code=503
            )
        try:
            result = AgentTelemetry.model_validate(reader.read())
            body = result.model_dump_json().encode("utf-8")
            if len(body) > max_response_bytes:
                return JSONResponse(
                    {"detail": "The telemetry result exceeds the response limit.", "code": "response_limit"},
                    status_code=503,
                )
            return Response(body, media_type="application/json")
        except Exception:
            return JSONResponse(
                {"detail": "Telemetry could not be read.", "code": "telemetry_unavailable"}, status_code=503
            )
        finally:
            read_gate.release()

    return app
