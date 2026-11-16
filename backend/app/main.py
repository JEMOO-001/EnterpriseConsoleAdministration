import asyncio
import logging
import ssl
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.gzip import GZipMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.api import (
    administration,
    alerts,
    certificate_notices,
    cohort_probes,
    data_validation,
    database_metrics,
    directory,
    group_sharing,
    host_metrics,
    incidents,
    inventory,
    investigations,
    job_notices,
    log_debug,
    log_settings,
    logging_changes,
    metric_history,
    monitoring,
    notice_archives,
    operations,
    performance,
    reverse_references,
    usage_associations,
    usage_history,
)
from app.api.auth import register_auth_errors
from app.api.auth import router as auth_router
from app.api.content import router as content_router
from app.api.errors import register_input_errors
from app.api.health import router as health_router
from app.api.operations import register_operations_errors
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
from app.core.config import Settings
from app.health.service import HealthService
from app.inventory.registry import MAX_INVENTORY_TARGETS, InventoryTarget, TargetRegistry
from app.monitoring.database_runtime import DatabaseMetricRuntime
from app.monitoring.host_runtime import HostMetricRuntime
from app.monitoring.tail import LogTail, TailAdmission, serve_tail
from app.operations.runtime import operations_runtime
from app.performance.service_probe_config import ServiceProbeRegistry


async def omit_portal_cookies(request: httpx.Request) -> None:
    # The shared transport belongs to several identities; only explicit token auth is allowed.
    request.headers.pop("cookie", None)


def create_app(settings: Settings | None = None) -> FastAPI:
    configuration = settings or Settings()
    # httpx logs each outbound URL at INFO; Portal paths and queries carry usernames and search text.
    logging.getLogger("httpx").setLevel(logging.WARNING)
    # Database drivers log statements and bound values (operators) at INFO/DEBUG; the scheduler
    # logs every tick.
    for name in ("sqlalchemy", "aiosqlite", "apscheduler"):
        logging.getLogger(name).setLevel(logging.WARNING)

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

    @asynccontextmanager
    async def lifespan(app: FastAPI):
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
            app.state.health_service = HealthService(portal, configuration)
            # Browser reads default to anonymous; CONSOLE_PORTAL_TOKEN is reserved for CLI reads.
            connections = ConnectionFactory(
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
            async with operations_runtime(
                configuration,
                client,
                request_gate,
                database_metrics=app.state.database_metrics,
                host_metrics=app.state.host_metrics,
                latest_health=app.state.health_service.latest,
            ) as runtime:
                app.state.operations = runtime
                app.state.group_sharing_previews = GroupSharingPreviewFactory(
                    runtime.database, connections, lambda: configuration
                )
                yield

    app = FastAPI(
        title="Portal Console",
        version="0.5.0",
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.browser = BrowserBoundary(configuration.console_origin)
    # Backend-only current settings reference; never serialized into a response.
    app.state.usage_association_settings = configuration
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
    # API JSON only: the backend does not serve frontend/dist, so this compresses
    # API responses (health, history, traces) and nothing else. Added last so it
    # wraps the whole stack, including the security-headers middleware below.
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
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
    register_operations_errors(app)
    register_input_errors(
        app,
        (alerts.router, alerts.INPUT_ERROR),
        (job_notices.router, job_notices.INPUT_ERROR),
        (certificate_notices.router, certificate_notices.INPUT_ERROR),
        (notice_archives.router, notice_archives.INPUT_ERROR),
        (directory.router, directory.INPUT_ERROR),
        (operations.router, operations.INPUT_ERROR),
        (monitoring.router, monitoring.INPUT_ERROR),
        (log_settings.router, log_settings.INPUT_ERROR),
        (log_debug.router, log_debug.INPUT_ERROR),
        (metric_history.router, metric_history.INPUT_ERROR),
        (logging_changes.router, logging_changes.INPUT_ERROR),
        (usage_associations.router, usage_associations.INPUT_ERROR),
        (database_metrics.router, database_metrics.INPUT_ERROR),
        (host_metrics.router, host_metrics.INPUT_ERROR),
        (investigations.router, investigations.INPUT_ERROR),
        (usage_history.router, usage_history.INPUT_ERROR),
        (performance.router, performance.INPUT_ERROR),
        (cohort_probes.router, cohort_probes.INPUT_ERROR),
        (data_validation.router, data_validation.INPUT_ERROR),
        (group_sharing.router, group_sharing.INPUT_ERROR),
        (reverse_references.router, reverse_references.INPUT_ERROR),
        (administration.router, administration.INPUT_ERROR),
    )
    app.include_router(administration.router)
    app.include_router(alerts.router)
    app.include_router(job_notices.router)
    app.include_router(certificate_notices.router)
    app.include_router(notice_archives.router)
    app.include_router(incidents.router)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(content_router)
    app.include_router(reverse_references.router)
    app.include_router(directory.router)
    app.include_router(operations.router)
    app.include_router(performance.router)
    app.include_router(cohort_probes.router)
    app.include_router(data_validation.router)
    app.include_router(group_sharing.router)
    app.include_router(inventory.router)
    app.include_router(monitoring.router)
    app.include_router(log_settings.router)
    app.include_router(log_debug.router)
    app.include_router(metric_history.router)
    app.include_router(logging_changes.router)
    app.include_router(usage_associations.router)
    app.include_router(database_metrics.router)
    app.include_router(host_metrics.router)
    app.include_router(investigations.router)
    app.include_router(usage_history.router)
    app.add_api_websocket_route("/api/logs/tail", serve_tail)
    return app


app = create_app()
