import asyncio
import logging
import ssl
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from functools import partial
from pathlib import Path
from traceback import extract_tb
from urllib.parse import urlsplit

import httpx
from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.gzip import GZipMiddleware

from app.api import ADMIN_ONLY, ROUTERS
from app.api.auth import register_auth_errors
from app.api.errors import register_input_errors
from app.api.operations import admin_only, register_operations_errors
from app.audit.log import AuditLog
from app.auth.browser import BrowserBoundary
from app.auth.connections import ConnectionFactory
from app.auth.limiter import LoginRateLimiter, PreviewRateLimiter
from app.auth.service import AuthService
from app.auth.store import SessionStore
from app.clients.portal import PortalClient
from app.clients.portal_auth import PortalAuthClient
from app.clients.sharing import SharingError
from app.content.extractor import ReferenceExtractor
from app.content.sharing_previews import GroupSharingPreviewFactory
from app.core.config import Settings, is_local_network_host, is_loopback_host
from app.health.service import HealthService
from app.inventory.registry import MAX_INVENTORY_TARGETS, InventoryTarget, TargetRegistry
from app.monitoring.hosts.database_runtime import DatabaseMetricRuntime
from app.monitoring.hosts.host_runtime import HostMetricRuntime
from app.monitoring.logs.tail import LogTail, TailAdmission, serve_tail
from app.operations.runtime import operations_runtime
from app.performance.service_probe_config import ServiceProbeRegistry
from app.static_site import mount_frontend


async def omit_portal_cookies(request: httpx.Request) -> None:
    # The shared transport belongs to several identities; only explicit token auth is allowed.
    request.headers.pop("cookie", None)


def _quiet_noisy_loggers() -> None:
    # httpx logs each outbound URL at INFO; Portal paths and queries carry usernames and search text.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # Database drivers log statements and bound values (operators) at INFO/DEBUG; the scheduler
    # logs every tick.
    for name in ("sqlalchemy", "aiosqlite", "apscheduler"):
        logging.getLogger(name).setLevel(logging.WARNING)


def _current_service_configuration_factory(
    configuration: Settings,
) -> Callable[[], tuple[TargetRegistry, ServiceProbeRegistry]]:
    service_portal_url = configuration.portal_url

    def current_service_configuration() -> tuple[TargetRegistry, ServiceProbeRegistry]:
        if configuration.portal_url != service_portal_url:
            raise ValueError("Current service inspection requires the original configured Portal.")
        targets = configuration.inventory_targets
        if type(targets) is not list or len(targets) > MAX_INVENTORY_TARGETS:
            raise ValueError("Current service inspection requires bounded configured targets.")
        registry = TargetRegistry(
            [
                InventoryTarget.model_validate(target.model_dump(warnings=False), strict=True)
                for target in targets
            ]
        )
        return registry, ServiceProbeRegistry(configuration.service_probes, registry)

    return current_service_configuration


def _build_connections(
    client: httpx.AsyncClient,
    configuration: Settings,
    request_gate: asyncio.Semaphore,
    tls_context: ssl.SSLContext,
    current_service_configuration: Callable[[], tuple[TargetRegistry, ServiceProbeRegistry]],
) -> ConnectionFactory:
    return ConnectionFactory(
        client,
        configuration.portal_url,
        configuration.console_origin,
        ReferenceExtractor(configuration.portal_url),
        request_gate,
        inventory_registry=TargetRegistry(configuration.inventory_targets),
        tls_context=tls_context,
        service_probe_registry=ServiceProbeRegistry(
            configuration.service_probes, TargetRegistry(configuration.inventory_targets)
        ),
        current_service_configuration=current_service_configuration,
    )


def _wire_state(
    app: FastAPI,
    configuration: Settings,
    client: httpx.AsyncClient,
    request_gate: asyncio.Semaphore,
    tls_context: ssl.SSLContext,
    portal: PortalClient,
    connections: ConnectionFactory,
) -> None:
    app.state.health_service = HealthService(portal, configuration)
    # Browser reads default to anonymous; CONSOLE_PORTAL_TOKEN is reserved for CLI reads.
    app.state.connections = connections
    anonymous = connections.anonymous()
    app.state.content_service = anonymous.content
    app.state.dependency_service = anonymous.dependencies
    app.state.access_service = anonymous.access
    app.state.auth_service = AuthService(
        PortalAuthClient(client, configuration.portal_url, configuration.console_origin),
        SessionStore(),
        LoginRateLimiter(),
        configuration.portal_url,
    )
    app.state.auth_service.configure_session(
        configuration.session_idle_minutes, configuration.session_max_hours
    )
    app.state.preview_limiter = PreviewRateLimiter()
    app.state.database_metrics = DatabaseMetricRuntime(configuration, gate=request_gate)
    app.state.host_metrics = HostMetricRuntime(
        configuration.host_metric_sources,
        configuration.host_metric_read_grants,
        client,
        request_gate,
        tls_context=tls_context,
    )
    app.state.tail_admission = TailAdmission()
    app.state.log_tail = LogTail()


@asynccontextmanager
async def _lifespan(
    app: FastAPI,
    configuration: Settings,
    current_service_configuration: Callable[[], tuple[TargetRegistry, ServiceProbeRegistry]],
) -> AsyncIterator[None]:
    tls_context = ssl.create_default_context(cafile=configuration.ca_bundle or None)
    async with httpx.AsyncClient(
        timeout=configuration.probe_timeout_seconds,
        verify=tls_context,
        follow_redirects=False,
        # Token clients must not forward a cookie learned from another identity's response.
        headers={"Cookie": ""},
        event_hooks={"request": [omit_portal_cookies]},
        limits=httpx.Limits(max_connections=8, max_keepalive_connections=8),
    ) as client:
        # One outbound request gate for public health, signed-in reads, and collector jobs.
        # Public health never touches operation storage, so it stays observable when storage fails.
        request_gate = asyncio.Semaphore(8)
        portal = PortalClient(
            client, configuration.portal_url, configuration.slow_threshold_ms, gate=request_gate
        )
        connections = _build_connections(
            client, configuration, request_gate, tls_context, current_service_configuration
        )
        _wire_state(app, configuration, client, request_gate, tls_context, portal, connections)
        async with operations_runtime(
            configuration,
            client,
            request_gate,
            database_metrics=app.state.database_metrics,
            host_metrics=app.state.host_metrics,
            latest_health=app.state.health_service.latest,
        ) as runtime:
            app.state.operations = runtime
            app.state.audit_log = connections.audit_log = AuditLog(runtime.database)
            app.state.group_sharing_previews = GroupSharingPreviewFactory(
                runtime.database, connections, lambda: configuration
            )
            yield


class _LocalHostMiddleware:
    """Reject Host headers that are neither loopback nor a local-network address.

    The Console may be reached on localhost and, when listening on the local network is
    switched on, by whatever LAN IP the machine currently has, so the Host header cannot
    be listed in advance. A public or documentation host is rejected. In production run
    mode (CONSOLE_PUBLIC_ORIGIN) the one configured public host is accepted instead of
    the local-network range, plus loopback.
    """

    def __init__(self, app, public_host: str = ""):
        self.app = app
        self._public_host = public_host

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            host = dict(scope.get("headers", [])).get(b"host")
            if host is not None:
                hostname = urlsplit("//" + host.decode("latin-1")).hostname
                if hostname is None or not (
                    hostname == self._public_host
                    or (is_loopback_host(hostname) if self._public_host else is_local_network_host(hostname))
                ):
                    response = JSONResponse(status_code=400, content={"detail": "Invalid host."})
                    await response(scope, receive, send)
                    return
        await self.app(scope, receive, send)


def _add_middleware(app: FastAPI, public_origin: str = "") -> None:
    app.add_middleware(_LocalHostMiddleware, public_host=urlsplit(public_origin).hostname or "")
    # API JSON only: the backend does not serve frontend/dist, so this compresses
    # API responses (health, history, traces) and nothing else. Added last so it
    # wraps the whole stack, including the security-headers middleware below.
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        # API answers are never cached; the static pages set their own policy.
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        # The Console loads only its own scripts, styles, fonts and images and
        # talks only to its own origin (including the same-origin log-tail
        # WebSocket). No inline script or style, object, frame or form target
        # outside this origin is allowed.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "img-src 'self'; font-src 'self'; connect-src 'self'; "
            "object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
        )
        # Recorded operations name their trace, on success and on failure.
        trace_id = getattr(request.state, "console_trace_id", None)
        if trace_id:
            response.headers["X-Console-Trace-ID"] = trace_id
        return response


def _register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(Exception)
    async def unhandled_error(request: Request, exc: Exception):
        trace_id = getattr(request.state, "console_trace_id", None)
        route = getattr(request.scope.get("route"), "name", "unknown")
        locations = [
            f"{Path(frame.filename).name}:{frame.lineno} {frame.name}"
            for frame in extract_tb(exc.__traceback__)[-6:]
        ]
        logging.getLogger("enterprise_console").error(
            "Unhandled Console error in %s [reference=%s]: %s; %s",
            route,
            trace_id or "untraced",
            type(exc).__name__,
            " > ".join(locations),
        )
        headers = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}
        if trace_id:
            headers["X-Console-Trace-ID"] = trace_id
        return JSONResponse(
            status_code=500,
            content={
                "detail": "The Console could not complete this request. Try again or inspect the server logs.",
                "code": "CONSOLE_INTERNAL",
            },
            headers=headers,
        )

    @app.exception_handler(SharingError)
    async def sharing_error(request: Request, exc: SharingError):
        return JSONResponse(status_code=exc.status, content={"detail": exc.message, "code": exc.code})

    register_auth_errors(app)
    register_operations_errors(app)


def _register_routers(app: FastAPI) -> None:
    # One table drives both registrations (see app/api/__init__.py): adding a
    # router needs no further edit here.
    register_input_errors(app, *(pair for pair in ROUTERS if pair[1] is not None))
    for router, _message in ROUTERS:
        app.include_router(router, dependencies=[Depends(admin_only)] if router in ADMIN_ONLY else None)
    app.add_api_websocket_route("/api/logs/tail", serve_tail)


def create_app(settings: Settings | None = None) -> FastAPI:
    configuration = settings or Settings()
    _quiet_noisy_loggers()
    current_service_configuration = _current_service_configuration_factory(configuration)
    app = FastAPI(
        title="Enterprise Console",
        version="0.5.0",
        lifespan=partial(
            _lifespan,
            configuration=configuration,
            current_service_configuration=current_service_configuration,
        ),
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.browser = BrowserBoundary(configuration.console_origin, configuration.public_origin)
    # Backend-only current settings reference; never serialized into a response.
    app.state.usage_association_settings = configuration
    _add_middleware(app, configuration.public_origin)
    _register_error_handlers(app)
    _register_routers(app)
    if configuration.serve_frontend:
        mount_frontend(app)
    return app


app = create_app()
