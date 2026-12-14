"""Isolated, explicitly labeled synthetic backend for local browser verification.

It uses the production composition (sessions, read services, trace engine, operation storage,
worker, and public health collector). Portal replies are mocked; fixed performance probes use
an owned local HTTPS peer with real transport callbacks and synthetic response bodies.
"""

import asyncio
import json
import os
import ssl
import time
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
from pydantic import SecretStr

from app.auth.connections import ConnectionFactory
from app.auth.limiter import LoginRateLimiter
from app.auth.service import AuthService
from app.auth.store import SessionStore
from app.clients.portal import PortalClient
from app.clients.portal_auth import PortalAuthClient
from app.clients.sharing import SharingClient
from app.content.extractor import ReferenceExtractor
from app.content.service import BROWSE_QUERY
from app.core.config import RUNTIME_DIRECTORY, Settings
from app.health.service import HealthService
from app.inventory.registry import TargetRegistry
from app.main import create_app
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.logs.tail import LogTail, TailAdmission
from app.operations.policy import OperationsError
from app.operations.runtime import operations_runtime
from app.storage.location import DatabaseLocation
from tests.directory_fixture import GROUPS, PLANNING, PRIVATE, PUBLIC, directory_response, member_type
from tests.fixture_database_metrics import DatabaseMetricsFixture
from tests.fixture_host_metrics import fixture_host_runtime
from tests.fixture_log_context import (
    LOG_CONTEXT_FIXTURE_LABEL,
    log_context_enabled,
    log_context_response,
)
from tests.fixture_log_debug import LOG_DEBUG_FIXTURE_LABEL, FixtureLogDebug
from tests.fixture_log_settings import LOG_SETTINGS_FIXTURE_LABEL, log_settings_response
from tests.fixture_metric_history import METRIC_HISTORY_FIXTURE_LABEL, seed_metric_history
from tests.fixture_performance_probes import PERFORMANCE_FIXTURE_LABEL, FixturePerformanceProbes
from tests.fixture_service_probes import SERVICE_FIXTURE_LABEL, FixtureServiceProbes
from tests.fixture_usage_associations import (
    USAGE_ASSOCIATIONS_FIXTURE_LABEL,
    usage_association_configuration,
)
from tests.fixture_usage_comparison import (
    COMPARISON_FIXTURE_LABEL,
    COMPARISON_REPORT_REF,
    FixtureUsageComparison,
)
from tests.inventory_fixture import SERVER, inventory_response
from tests.monitoring_fixture import monitoring_response

A, B, C, D, E, F = (value * 32 for value in "abcdef")
# Membership-aware investigation path: group-shared, org-shared, and restricted-group items.
REVIEW, OPERATIONS, RESTRICTED_REVIEW = (value * 32 for value in "456")
PORTAL = "https://fixture.test/portal"
ITEMS = {
    A: {"title": "Fixture application", "type": "Web Experience", "access": "public"},
    B: {"title": "Fixture planning map", "type": "Web Map", "access": "public"},
    D: {"title": "Fixture restricted map", "type": "Web Map", "access": "private"},
    E: {
        "title": "Fixture parcels service",
        "type": "Feature Service",
        "access": "public",
        "url": "https://services.fixture.test/arcgis/rest/services/Parcels/FeatureServer",
    },
    F: {"title": "Fixture review application", "type": "Web Experience", "access": "public"},
    REVIEW: {"title": "Fixture planning review map", "type": "Web Map", "access": "shared"},
    OPERATIONS: {"title": "Fixture organization operations map", "type": "Web Map", "access": "org"},
    RESTRICTED_REVIEW: {"title": "Fixture restricted review map", "type": "Web Map", "access": "shared"},
}
DATA = {
    A: {"dataSources": {"map": {"itemId": B}, "restricted": {"itemId": D}}},
    B: {"operationalLayers": [{"itemId": E}, {"itemId": C}], "webmap": A},
    D: {},
    F: {
        "dataSources": {
            "review": {"itemId": REVIEW},
            "operations": {"itemId": OPERATIONS},
            "restricted": {"itemId": RESTRICTED_REVIEW},
            "archive": {"itemId": D},
        }
    },
}
SHARED_WITH = {REVIEW: [PLANNING, PUBLIC], RESTRICTED_REVIEW: [PRIVATE]}


def visible(item_id: str, caller: str) -> bool:
    access = ITEMS[item_id]["access"]
    if access == "public" or caller == "fixture-owner":
        return True
    if access == "org":
        return caller != "anonymous"
    return access == "shared" and any(member_type(caller, group) for group in SHARED_WITH.get(item_id, []))


def item_groups(item_id: str, caller: str) -> dict:
    """Groups visible to the caller, bucketed by the caller's own membership as Portal documents."""
    buckets = {"admin": [], "member": [], "other": []}
    for group_id in SHARED_WITH.get(item_id, []):
        if group_id == PRIVATE and caller != "fixture-owner":
            continue
        kind = member_type(caller, group_id)
        bucket = "admin" if kind in ("owner", "admin") else "member" if kind == "member" else "other"
        buckets[bucket].append(
            {**GROUPS[group_id], "userMembership": {"username": caller, "memberType": kind or "none"}}
        )
    return buckets


def _inner(request: httpx.Request) -> httpx.Response:
    path = request.url.path
    bearer = request.headers.get("X-Esri-Authorization", "")
    username = bearer.removeprefix("Bearer synthetic-") if bearer else "anonymous"
    if bearer == "Bearer backend-fixture-owner":
        username = "fixture-owner"
    if request.method == "POST" and any(
        path.endswith(tail)
        for tail in (
            "/createUser",
            "/updateUserRole",
            "/updateUserLicenseType",
            "/removeUsers",
            "/updateUsers",
            "/createGroup",
            "/createRole",
            "/setPrivileges",
            "/addUsers",
            "/reassign",
            "/disable",
            "/enable",
            "/update",
            "/delete",
        )
    ):
        # Synthetic member administration: acknowledged, never stored anywhere real.
        form = parse_qs(request.content.decode())
        parts = path.split("/")
        if path.endswith(("/disable", "/enable")):
            STATE.setdefault(parts[-2], {})["disabled"] = path.endswith("/disable")
        elif path.endswith("/updateUserRole"):
            STATE.setdefault(form.get("user", [""])[0], {})["roleId"] = form.get("role", [""])[0]
        elif path.endswith("/updateUserLicenseType"):
            STATE.setdefault(form.get("users", [""])[0], {})["userLicenseTypeId"] = form.get(
                "userLicenseType", [""]
            )[0]
        if path.endswith("/createRole"):
            rid = f"fixtureNewRole{len(RSTATE['added'])}"
            RSTATE["added"].append(
                {
                    "id": rid,
                    "name": form.get("name", [""])[0],
                    "description": form.get("description", [""])[0],
                    "privileges": [],
                }
            )
            return httpx.Response(200, json={"success": True, "id": rid})
        if "/portals/" in path and "/roles/" in path:
            rid = path.split("/roles/")[1].split("/")[0]
            rec = RSTATE["upd"].setdefault(rid, {})
            if path.endswith("/update"):
                rec["name"] = form.get("name", [""])[0]
                rec["description"] = form.get("description", [""])[0]
            elif path.endswith("/setPrivileges"):
                rec["privileges"] = json.loads(form.get("privileges", ['{"privileges": []}'])[0])[
                    "privileges"
                ]
            elif path.endswith("/delete"):
                RSTATE["deleted"].add(rid)
            return httpx.Response(200, json={"success": True, "roleId": rid})
        gparts = path.split("/")
        if "groups" in gparts and path.endswith(
            ("/update", "/removeUsers", "/updateUsers", "/reassign", "/delete")
        ):
            gid = gparts[gparts.index("groups") + 1]
            st = GSTATE.setdefault(gid, {"set": {}, "removed": set(), "admins": set(), "demoted": set()})
            if path.endswith("/update"):
                for key in ("title", "description", "snippet", "access"):
                    if key in form:
                        st["set"][key] = form[key][0]
                for key in ("isInvitationOnly", "isViewOnly"):
                    if key in form:
                        st["set"][key] = form[key][0] == "true"
            elif path.endswith("/removeUsers"):
                st["removed"] |= {u.strip() for u in form.get("users", [""])[0].split(",") if u.strip()}
            elif path.endswith("/updateUsers"):
                if "admins" in form:
                    st["admins"] |= {u.strip() for u in form["admins"][0].split(",")}
                if "users" in form:
                    st["demoted"] |= {u.strip() for u in form["users"][0].split(",")}
                    st["admins"] -= st["demoted"]
            elif path.endswith("/reassign"):
                st["set"]["owner"] = form.get("targetUsername", [""])[0]
            elif path.endswith("/delete"):
                st["deleted"] = True
            return httpx.Response(200, json={"success": True, "notRemoved": [], "notUpdated": []})
        if path.endswith("/updateUserLicenseType"):
            return httpx.Response(
                200, json={"results": [{"username": form.get("users", [""])[0], "status": True}]}
            )
        return httpx.Response(200, json={"success": True, "status": "success", "notAdded": []})
    monitoring = (
        log_settings_response(request)
        or log_context_response(request)
        or monitoring_response(request, username)
    )
    if monitoring is not None:
        return monitoring
    inventory = inventory_response(request, username)
    if inventory is not None:
        return inventory
    if path.endswith("/generateToken"):
        form = parse_qs(request.content.decode())
        username = form.get("username", [""])[0]
        if username not in ("fixture-owner", "fixture-reader") or form.get("password") != [
            "fixture-password"
        ]:
            return httpx.Response(200, json={"error": {"code": 400}})
        return httpx.Response(
            200, json={"token": f"synthetic-{username}", "expires": (time.time() + 3600) * 1000, "ssl": True}
        )
    if path.endswith("/community/self"):
        return httpx.Response(
            200,
            json={
                "username": username,
                "fullName": "Synthetic fixture account",
                # Both fixture accounts are administrators: these tests check that one operator's records stay private from another.
                "role": "org_admin",
                "orgId": "fixture-org",
                "disabled": False,
            },
        )
    if "/content/users/" in path and request.method == "GET":
        owner = path.rsplit("/", 1)[-1]
        items = [{"id": "e" * 32, "title": "Sample map"}, {"id": "f" * 32, "title": "Sample layer"}]
        return httpx.Response(
            200, json={"items": items if owner == "fixture-user-01" else [], "folders": [], "nextStart": -1}
        )
    directory = directory_response(request, username)
    if directory is not None:
        return directory
    if path.endswith("healthCheck"):
        return httpx.Response(200, json={"status": "success"})
    if path.endswith("/info"):
        return httpx.Response(200, json={"authInfo": {"isTokenBasedSecurity": True}})
    if path == "/portal/sharing/rest":
        return httpx.Response(200, json={"currentVersion": "11.4"})
    if path.endswith("/search"):
        query = request.url.params.get("q", "")
        rows = [
            {"id": key, "owner": "fixture-owner", "modified": 1791380000000, "tags": ["synthetic"], **value}
            for key, value in ITEMS.items()
            if visible(key, username)
            and (
                query == BROWSE_QUERY
                or (query not in ("", "*") and query.strip("()").lower() in value["title"].lower())
            )
        ]
        start, num = int(request.url.params.get("start", 1)), int(request.url.params.get("num", 20))
        selected = rows[start - 1 : start - 1 + num]
        return httpx.Response(
            200,
            json={
                "results": selected,
                "total": len(rows),
                "start": start,
                "num": len(selected),
                "nextStart": start + num if start - 1 + num < len(rows) else -1,
            },
        )
    nested = path.endswith(("/data", "/groups"))
    item_id = path.rsplit("/", 2)[-2] if nested else path.rsplit("/", 1)[-1]
    if item_id not in ITEMS:
        return httpx.Response(200, json={"error": {"code": 400}})
    if not visible(item_id, username):
        return httpx.Response(200, json={"error": {"code": 403}})
    if path.endswith("/data"):
        return httpx.Response(200, json=DATA.get(item_id, {}))
    if path.endswith("/groups"):
        return httpx.Response(200, json=item_groups(item_id, username))
    return httpx.Response(
        200, json={"id": item_id, "owner": "fixture-owner", "tags": ["synthetic"], **ITEMS[item_id]}
    )


class FixtureSharingClient(SharingClient):
    @property
    def scope(self) -> str:
        return f"{LABEL} · {super().scope}"


class FixtureConnections(ConnectionFactory):
    def __init__(
        self,
        http: httpx.AsyncClient,
        portal_url: str,
        referer: str,
        extractor: ReferenceExtractor,
        request_gate: asyncio.Semaphore,
        *,
        inventory_registry: TargetRegistry,
        tls_context: ssl.SSLContext,
        performance_probes: FixturePerformanceProbes,
        service_probes: FixtureServiceProbes | None = None,
    ):
        super().__init__(http, portal_url, referer, extractor, request_gate, inventory_registry, tls_context)
        self._performance_probes = performance_probes
        self._service_probes = service_probes

    def monitoring_sources(self):
        sources = [
            source.model_copy(update={"label": "Synthetic Portal"}) if source.key == "Portal" else source
            for source in super().monitoring_sources()
        ]
        return [*sources, self._service_probes.source()] if self._service_probes is not None else sources

    def service_probe_options(self):
        options = super().service_probe_options()
        return [*options, *self._service_probes.options()] if self._service_probes is not None else options

    def anonymous(self):
        return self._build(FixtureSharingClient(self._http, self._portal_url, gate=self._request_gate))

    def for_session(self, lease, observer=None, probe_writer=None, **options):
        services = self._build(
            FixtureSharingClient(
                self._http,
                self._portal_url,
                session=lease,
                referer=self._referer,
                scope_name=f"Signed-in Portal user {lease.username}",
                gate=self._request_gate,
                observer=observer,
            ),
            signed_in=True,
        )
        native = super().for_session(lease, observer, probe_writer, **options)
        server, service = native.server_performance, native.service_performance
        if self._service_probes is not None:
            server, service = self._service_probes.services(
                lease, self._referer, self._request_gate, observer, probe_writer
            )
        return replace(
            services,
            inventory=native.inventory,
            monitoring=FixtureMonitoring(native.monitoring),
            performance=self._performance_probes.service(
                lease, self._referer, self._request_gate, observer, probe_writer
            ),
            server_performance=server,
            service_performance=service,
        )


class FixtureMonitoring:
    """Label fixture evidence while exercising the production reader unchanged."""

    def __init__(self, native):
        self.native = native

    async def logs(self, query):
        result = await self.native.logs(query)
        result.scope = f"{LABEL} · {result.scope}"
        return result

    async def catalog(self, source):
        return await self.native.catalog(source)

    async def log_settings(self, source):
        result = await self.native.log_settings(source)
        result.limitations.insert(0, LOG_SETTINGS_FIXTURE_LABEL)
        return result

    async def report(self, query):
        result = await self.native.report(query)
        return self._label_report(result, query)

    @staticmethod
    def _label_report(result, query):
        result.interpretation.insert(0, LABEL)
        if query.report_ref == COMPARISON_REPORT_REF:
            result.interpretation.insert(1, COMPARISON_FIXTURE_LABEL)
        return result

    async def report_with_witness(self, query, *, expected_witness=None):
        result, witness = await self.native.report_with_witness(query, expected_witness=expected_witness)
        return self._label_report(result, query), witness

    async def logs_with_witness(self, query, *, expected_witness):
        result, witness = await self.native.logs_with_witness(query, expected_witness=expected_witness)
        result.scope = f"{LABEL} · {result.scope}"
        if log_context_enabled():
            result.scope = f"{LOG_CONTEXT_FIXTURE_LABEL} · {result.scope}"
        return result, witness

    def confirm_source_configuration(self, source, witness=None):
        return self.native.confirm_source_configuration(source, witness)

    async def revalidate_source(self, witness):
        return await self.native.revalidate_source(witness)


class ControlledProbes:
    """Synthetic collector endpoints for browser checks of the real worker; no live Portal.

    Each probe answers after PROBE_SECONDS, so running and cancellation are observable. Runs are
    counted in this process: run 1 is healthy; run 2 fails the Portal health endpoint once with
    HTTP 503 and succeeds on the bounded retry; run 3 returns an HTTP 200 ArcGIS error (403) from
    the Sharing API, which stays Unknown and fails the job. The cycle then repeats.
    """

    PROBE_SECONDS = 2.0

    def __init__(self):
        self.runs = 0
        self._retry_pending = False

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(self.PROBE_SECONDS)
        if request.url.path.endswith("healthCheck"):
            if self._retry_pending:
                self._retry_pending = False
            else:
                self.runs += 1
                if self.runs % 3 == 2:
                    self._retry_pending = True
                    return httpx.Response(503)
            return httpx.Response(200, json={"status": "success"})
        if self.runs % 3 == 0:
            return httpx.Response(200, json={"error": {"code": 403, "message": "Synthetic fixture refusal"}})
        return httpx.Response(
            200, json={"authInfo": {"isTokenBasedSecurity": True}, "currentVersion": "11.4"}
        )


LABEL = f"Local synthetic fixture — no live Portal data · {PERFORMANCE_FIXTURE_LABEL}"
ORIGIN = os.environ.get("CONSOLE_FIXTURE_ORIGIN", "http://127.0.0.1:5174")
# Fixed, ignored, and separate from the Console's own .runtime/console.sqlite3, so browser checks
# and fixture restarts observe persistence. Tests point it at a migrated temporary file instead.
FIXTURE_DATABASE = RUNTIME_DIRECTORY / "fixture-operations.sqlite3"

settings = Settings(_env_file=None, portal_url=PORTAL, console_origin=ORIGIN, usage_resource_associations=[])
app = create_app(settings)


def fixture_database() -> DatabaseLocation:
    configured = os.environ.get("CONSOLE_FIXTURE_DATABASE_URL")
    return (
        DatabaseLocation.parse(configured) if configured else DatabaseLocation.sqlite_file(FIXTURE_DATABASE)
    )


@asynccontextmanager
async def fixture_lifespan(application):
    log_debug_enabled = os.environ.get("CONSOLE_FIXTURE_LOG_DEBUG") == "true"
    metric_history_enabled = os.environ.get("CONSOLE_FIXTURE_METRIC_HISTORY") == "true"
    usage_associations_enabled = os.environ.get("CONSOLE_FIXTURE_USAGE_ASSOCIATIONS") == "true"
    log_debug = FixtureLogDebug(
        log_debug_enabled,
        os.environ.get("CONSOLE_FIXTURE_LOG_DEBUG_OUTCOME", "reported") if log_debug_enabled else "reported",
    )
    application.state.log_debug_fixture = log_debug
    service_fixture_enabled = os.environ.get("CONSOLE_FIXTURE_SERVICE_PROBES") == "true"
    context_fixture_enabled = log_context_enabled()
    comparison_fixture_enabled = (
        os.environ.get("CONSOLE_FIXTURE_USAGE_COMPARISON") == "true"
        or context_fixture_enabled
        or usage_associations_enabled
    )
    # Read at startup: CONSOLE_WORKER_ENABLED=false (as in tests) leaves jobs for an explicit pump.
    runtime_settings = Settings(
        _env_file=None,
        portal_url=PORTAL,
        console_origin=ORIGIN,
        inventory_targets=[SERVER],
        usage_resource_associations=usage_association_configuration(usage_associations_enabled),
        database_metric_sources=[{"key": "synthetic-db-complete", "engine": "postgresql"}],
        database_metric_read_grants=[
            {"source": "synthetic-db-complete", "portal_url": PORTAL, "username": "fixture-owner"},
        ],
        host_metric_sources=[{"key": "fixture-host-complete"}],
        host_metric_read_grants=[
            {"source": "fixture-host-complete", "portal_url": PORTAL, "username": "fixture-owner"},
        ],
        metric_collection_plans=[
            {"kind": "database", "source": "synthetic-db-complete"},
            {"kind": "host", "source": "fixture-host-complete"},
        ],
        collector_username="fixture-owner",
        collector_token=SecretStr("backend-fixture-owner"),
        collector_token_expires_at=datetime.now(UTC) + timedelta(hours=1),
        monitoring_collection_plans=[
            {"kind": "logs", "source": "Portal", "window_seconds": 600},
            {
                "kind": "usage",
                "source": SERVER["key"],
                "report_ref": opaque_reference("synthetic-existing-report", SERVER["key"], "report"),
            },
        ],
        **log_debug.configuration(),
    )
    # The real association route must use this exact synthetic source/grant configuration,
    # rather than create_app's separate minimal startup Settings or inherited environment maps.
    application.state.usage_association_settings = runtime_settings

    def native_handler(request):
        result = log_debug.response(request)
        return handler(request) if result is None else result

    async with (
        httpx.AsyncClient(transport=httpx.MockTransport(native_handler)) as http,
        httpx.AsyncClient(transport=httpx.MockTransport(ControlledProbes())) as probes,
        AsyncExitStack() as fixture_resources,
    ):
        gate = asyncio.Semaphore(4)
        performance_probes = await fixture_resources.enter_async_context(
            FixturePerformanceProbes(service_probes=service_fixture_enabled)
        )
        application.state.performance_probe_fixture = performance_probes
        service_probes = (
            await fixture_resources.enter_async_context(FixtureServiceProbes(performance_probes, PORTAL))
            if service_fixture_enabled
            else None
        )
        application.state.service_probe_fixture = service_probes
        application.state.health_service = HealthService(
            PortalClient(http, PORTAL, 2000, gate=gate), settings
        )
        connections = FixtureConnections(
            http,
            PORTAL,
            ORIGIN,
            ReferenceExtractor(PORTAL),
            gate,
            inventory_registry=TargetRegistry(runtime_settings.inventory_targets),
            tls_context=ssl.create_default_context(),
            performance_probes=performance_probes,
            service_probes=service_probes,
        )
        anonymous = connections.anonymous()
        application.state.connections = connections
        application.state.content_service = anonymous.content
        application.state.dependency_service = anonymous.dependencies
        application.state.access_service = anonymous.access
        application.state.auth_service = AuthService(
            PortalAuthClient(http, PORTAL, ORIGIN),
            SessionStore(),
            LoginRateLimiter(),
            PORTAL,
        )
        application.state.database_metrics = DatabaseMetricsFixture(PORTAL, ORIGIN).runtime
        application.state.host_metrics = await fixture_resources.enter_async_context(
            fixture_host_runtime(PORTAL, ORIGIN, gate)
        )
        application.state.tail_admission = TailAdmission()
        application.state.log_tail = LogTail()
        async with operations_runtime(
            runtime_settings,
            http,
            gate,
            location=fixture_database(),
            label=(f"{LABEL} · {COMPARISON_FIXTURE_LABEL}" if comparison_fixture_enabled else LABEL)
            + (f" · {LOG_CONTEXT_FIXTURE_LABEL}" if context_fixture_enabled else "")
            + (f" · {SERVICE_FIXTURE_LABEL}" if service_fixture_enabled else "")
            + (f" · {LOG_DEBUG_FIXTURE_LABEL}" if log_debug_enabled else "")
            + (f" · {METRIC_HISTORY_FIXTURE_LABEL}" if metric_history_enabled else "")
            + (f" · {USAGE_ASSOCIATIONS_FIXTURE_LABEL}" if usage_associations_enabled else ""),
            collector_http=probes,
            inventory_http=http,
            database_metrics=application.state.database_metrics,
            host_metrics=application.state.host_metrics,
        ) as operations:
            application.state.operations = (
                replace(operations, logs=service_probes.log_catalog(operations.logs))
                if service_probes is not None
                else operations
            )
            if comparison_fixture_enabled:
                await FixtureUsageComparison(PORTAL, ORIGIN).seed(operations.database, connections, http)
            if metric_history_enabled:
                await seed_metric_history(operations)
            if log_debug_enabled:
                async with asyncio.timeout(3):
                    while True:
                        try:
                            operations.log_debug_recovery.require_ready()
                        except OperationsError:
                            await asyncio.sleep(0.01)
                        else:
                            break
            yield


app.router.lifespan_context = fixture_lifespan


STATE: dict[str, dict] = {}
GSTATE: dict[str, dict] = {}
RSTATE: dict = {"added": [], "upd": {}, "deleted": set()}


def handler(request: httpx.Request) -> httpx.Response:
    """Synthetic Portal that remembers member changes so the Console's re-read can verify them."""
    response = _inner(request)
    if (
        request.method == "GET"
        and request.url.path.endswith("/portals/self/roles")
        and (RSTATE["added"] or RSTATE["upd"] or RSTATE["deleted"])
    ):
        body = json.loads(response.content)
        rows = [
            dict(r, **RSTATE["upd"].get(r["id"], {}))
            for r in body.get("roles", [])
            if r["id"] not in RSTATE["deleted"]
        ]
        rows += [
            dict(r, **RSTATE["upd"].get(r["id"], {}))
            for r in RSTATE["added"]
            if r["id"] not in RSTATE["deleted"]
        ]
        body["roles"] = rows
        body["total"] = len(rows)
        return httpx.Response(200, json=body)
    if request.method == "GET" and GSTATE and "/community/groups/" in request.url.path:
        gid = request.url.path.split("/community/groups/")[1].split("/")[0]
        st = GSTATE.get(gid)
        if st is not None:
            if st.get("deleted"):
                return httpx.Response(
                    200, json={"error": {"code": 404, "message": "Group does not exist or is inaccessible."}}
                )
            body = json.loads(response.content)
            if request.url.path.endswith("/userList"):
                users = [dict(u) for u in body.get("users", []) if u.get("username") not in st["removed"]]
                for u in users:
                    if u["username"] in st["admins"]:
                        u["memberType"] = "admin"
                    if u["username"] in st["demoted"]:
                        u["memberType"] = "member"
                body["users"] = users
                body["total"] = len(users)
                if "owner" in st["set"]:
                    body["owner"] = {"username": st["set"]["owner"]}
            else:
                body.update(st["set"])
            return httpx.Response(200, json=body)
    if request.method != "GET" or not STATE or response.status_code != 200:
        return response
    try:
        body = json.loads(response.content)
    except ValueError:
        return response
    if isinstance(body, dict) and isinstance(body.get("username"), str) and body["username"] in STATE:
        body.update(STATE[body["username"]])
    if isinstance(body, dict) and isinstance(body.get("users"), list):
        for row in body["users"]:
            if isinstance(row, dict) and row.get("username") in STATE:
                row.update(STATE[row["username"]])
    return httpx.Response(200, json=body)
