import logging
import ssl
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.health import router
from app.clients.portal import PortalClient
from app.core.config import Settings
from app.health.service import HealthService


def create_app(settings: Settings | None = None) -> FastAPI:
    configuration = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        tls_context = ssl.create_default_context(cafile=configuration.ca_bundle or None)
        async with httpx.AsyncClient(
            timeout=configuration.probe_timeout_seconds,
            verify=tls_context,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=2, max_keepalive_connections=2),
        ) as client:
            portal = PortalClient(client, configuration.portal_url, configuration.slow_threshold_ms)
            app.state.health_service = HealthService(portal, configuration)
            yield

    app = FastAPI(
        title="Portal Console",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        return response

    @app.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception):
        logging.getLogger("portal_console").error("Unhandled Console error: %s", type(exc).__name__)
        return JSONResponse(
            status_code=500,
            content={
                "detail": "The Console could not complete this request. Try again or inspect the server logs."
            },
            headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        )

    app.include_router(router)
    return app


app = create_app()
