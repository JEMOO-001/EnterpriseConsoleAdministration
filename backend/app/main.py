import logging
import ssl
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api.auth import register_auth_errors
from app.api.auth import router as auth_router
from app.api.content import router as content_router
from app.api.directory import register_directory_errors
from app.api.directory import router as directory_router
from app.api.health import router as health_router
from app.auth.browser import BrowserBoundary
from app.auth.connections import ConnectionFactory
from app.auth.limiter import LoginRateLimiter
from app.auth.service import AuthService
from app.auth.store import SessionStore
from app.clients.portal import PortalClient
from app.clients.portal_auth import PortalAuthClient
from app.clients.sharing import SharingError
from app.content.extractor import ReferenceExtractor
from app.core.config import Settings
from app.health.service import HealthService


def create_app(settings: Settings | None = None) -> FastAPI:
    configuration = settings or Settings()
    # httpx logs each outbound URL at INFO; Portal paths and queries carry usernames and search text.
    logging.getLogger("httpx").setLevel(logging.WARNING)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        tls_context = ssl.create_default_context(cafile=configuration.ca_bundle or None)
        async with httpx.AsyncClient(
            timeout=configuration.probe_timeout_seconds,
            verify=tls_context,
            follow_redirects=False,
            limits=httpx.Limits(max_connections=4, max_keepalive_connections=4),
        ) as client:
            portal = PortalClient(client, configuration.portal_url, configuration.slow_threshold_ms)
            app.state.health_service = HealthService(portal, configuration)
            # Browser reads default to anonymous; CONSOLE_PORTAL_TOKEN is reserved for CLI reads.
            connections = ConnectionFactory(
                client,
                configuration.portal_url,
                configuration.console_origin,
                ReferenceExtractor(configuration.portal_url),
            )
            anonymous = connections.anonymous()
            app.state.connections = connections
            app.state.content_service = anonymous.content
            app.state.dependency_service = anonymous.dependencies
            app.state.access_service = anonymous.access
            app.state.auth_service = AuthService(
                PortalAuthClient(client, configuration.portal_url, configuration.console_origin),
                SessionStore(),
                LoginRateLimiter(),
                configuration.portal_url,
            )
            yield

    app = FastAPI(
        title="Portal Console",
        version="0.4.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.browser = BrowserBoundary(configuration.console_origin)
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

    @app.exception_handler(SharingError)
    async def sharing_error(request: Request, exc: SharingError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.message, "code": exc.code})

    register_auth_errors(app)
    register_directory_errors(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(content_router)
    app.include_router(directory_router)
    return app


app = create_app()
