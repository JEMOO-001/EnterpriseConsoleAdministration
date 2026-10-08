"""InventoryClient against synthetic HTTP peers only, with real SessionStore leases and the
operation-trace failure classification its observer steps feed."""

import asyncio
import json
import logging
from contextlib import asynccontextmanager
from dataclasses import dataclass
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr

from app.auth.store import SessionStore
from app.clients.observer import RequestSpan
from app.clients.portal_auth import PortalIdentity
from app.clients.sharing import PortalAuthenticationError, SharingError
from app.inventory.client import InventoryClient, InventoryRequestError
from app.inventory.targets import TrustedTarget
from app.operations.catalog import ErrorClass, classify_span

PORTAL = TrustedTarget("https://portal.example/portal")
SERVER = TrustedTarget("https://gis.example/server")
PUBLIC = TrustedTarget("https://gateway.example/arcgis")
REFERER = "http://127.0.0.1:5173"
NOW = 1_900_000_000.0
PORTAL_TOKEN = "portal-token-sentinel-6f1d"
SERVER_TOKEN = "server-token-sentinel-93ac"
UPSTREAM = "upstream-text-sentinel-52be"
HOSTS = ("portal.example", "gis.example", "gateway.example", "attacker.test")
SENTINELS = (PORTAL_TOKEN, SERVER_TOKEN, UPSTREAM, *HOSTS)

SERVERS = ("sharing", "rest", "portals", "0123456789abcdef0123456789abcdef", "servers")
SERVERS_TEMPLATE = "sharing/rest/portals/{portalId}/servers"
SERVICES = ("admin", "services")
SERVICES_TEMPLATE = "server/admin/services"
HEALTH = ("rest", "info", "healthCheck")
HEALTH_TEMPLATE = "server/rest/info/healthCheck"

OPERATIONS = {
    "portal read": lambda client, validate=None: client.portal_read(
        SERVERS, SERVERS_TEMPLATE, validate=validate
    ),
    "server read": lambda client, validate=None: client.read(
        SERVER, SERVICES, SERVICES_TEMPLATE, token=SecretStr(SERVER_TOKEN), validate=validate
    ),
    "public read": lambda client, validate=None: client.read(
        PUBLIC, HEALTH, HEALTH_TEMPLATE, validate=validate
    ),
    "exchange": lambda client, validate=None: client.exchange(SERVER),
}


def issued(**changes) -> dict:
    """A generateToken response; a change of None removes that field."""
    body = {"token": SERVER_TOKEN, "expires": int((NOW + 3600) * 1000), "ssl": True, **changes}
    return {key: value for key, value in body.items() if value is not None}


class Session:
    """A real signed-in SessionStore record and the lease the client receives."""

    def __init__(self):
        self.store = SessionStore(lambda: 100.0, lambda: NOW)
        _, pending = self.store.issue()
        _, self.record = self.store.establish(
            pending, PortalIdentity("alice", "", "org_admin", None), SecretStr(PORTAL_TOKEN), NOW + 3600
        )
        self.lease = self.store.lease(self.record)

    def sign_out(self) -> None:
        self.store.replace(self.record)

    def expire(self) -> None:
        self.store.expire(self.record.key)

    @property
    def live(self) -> bool:
        try:
            self.lease.confirm()
        except PortalAuthenticationError:
            return False
        return True


class Upstream:
    """A synthetic HTTP peer that records every request it receives."""

    def __init__(self, respond):
        self.requests: list[httpx.Request] = []
        self._respond = respond

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        response = self._respond(request)
        return await response if asyncio.iscoroutine(response) else response


@dataclass
class Step:
    span: RequestSpan
    gate_locked: bool
    error: BaseException | None = None

    @property
    def classified(self) -> ErrorClass | None:
        return classify_span(self.span, self.error)


class Recorder:
    """Observer keeping each span, whether the shared gate was taken when the step opened, and
    the exception raised inside the step."""

    def __init__(self, gate: asyncio.Semaphore):
        self.steps: list[Step] = []
        self._gate = gate

    @asynccontextmanager
    async def request(self, method: str, endpoint: str, target: str | None = None):
        step = Step(RequestSpan(method, endpoint, target), self._gate.locked())
        self.steps.append(step)
        try:
            yield step.span
        except BaseException as error:
            step.error = error
            raise


class EndingBody(httpx.AsyncByteStream):
    """A complete JSON body during which the session ends between chunks."""

    def __init__(self, body: dict, end):
        self._content = json.dumps(body).encode()
        self._end = end

    async def __aiter__(self):
        yield self._content[:5]
        self._end()
        yield self._content[5:]


class ClosingRecorder(Recorder):
    """Ends the session while the trace step closes, after the exchange itself succeeded."""

    def __init__(self, gate: asyncio.Semaphore, end):
        super().__init__(gate)
        self._end = end

    @asynccontextmanager
    async def request(self, method: str, endpoint: str, target: str | None = None):
        async with super().request(method, endpoint, target) as span:
            yield span
        await asyncio.sleep(0)
        self._end()


class StalledBody(httpx.AsyncByteStream):
    async def __aiter__(self):
        yield b'{"folders": ['
        await asyncio.Event().wait()


@asynccontextmanager
async def inventory(upstream: Upstream, session: Session, gate: asyncio.Semaphore | None = None, **http):
    gate = gate or asyncio.Semaphore(4)
    recorder = Recorder(gate)
    async with httpx.AsyncClient(transport=httpx.MockTransport(upstream), **http) as client:
        yield (
            InventoryClient(client, PORTAL, session.lease, REFERER, gate, recorder, wall_clock=lambda: NOW),
            recorder,
        )


def fail(operation: str, respond, session: Session, **http) -> tuple[BaseException, Recorder, Upstream]:
    """Run one operation expected to raise; return the error, the observer, and the peer."""
    upstream = Upstream(respond)

    async def scenario():
        async with inventory(upstream, session, **http) as (client, recorder):
            with pytest.raises((InventoryRequestError, PortalAuthenticationError)) as caught:
                await OPERATIONS[operation](client)
            return caught.value, recorder

    error, recorder = asyncio.run(scenario())
    return error, recorder, upstream


def facts(error: InventoryRequestError) -> tuple:
    return error.code, error.status, error.http_status, error.arcgis_code


def wire(request: httpx.Request) -> str:
    return f"{request.method} {request.url} {list(request.headers.items())} {request.content!r}"


def assert_safe(error: BaseException) -> None:
    text = f"{error} {error!r} {error.args!r} {vars(error)!r}"
    assert not any(sentinel in text for sentinel in SENTINELS)
    assert error.__cause__ is None and error.__suppress_context__


def test_portal_read_sends_the_live_session_credential_only_to_the_configured_portal():
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json={"servers": [], "total": 0}))

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            return await client.portal_read(SERVERS, SERVERS_TEMPLATE, params={"num": 100}), recorder

    result, recorder = asyncio.run(scenario())
    assert (result.body, result.http_status) == ({"servers": [], "total": 0}, 200)
    assert type(result.duration_ms) is int and result.duration_ms >= 0
    (request,) = upstream.requests
    assert (request.method, request.url.host, request.url.path) == (
        "GET",
        "portal.example",
        "/portal/sharing/rest/portals/0123456789abcdef0123456789abcdef/servers",
    )
    assert dict(request.url.params) == {"f": "json", "num": "100"}
    assert request.headers["X-Esri-Authorization"] == f"Bearer {PORTAL_TOKEN}"
    assert (request.headers["Referer"], request.headers["Accept"]) == (REFERER, "application/json")
    assert PORTAL_TOKEN not in str(request.url)
    (step,) = recorder.steps
    span = step.span
    assert (span.method, span.endpoint, span.target, span.http_status, span.arcgis_code) == (
        "GET",
        SERVERS_TEMPLATE,
        None,
        200,
        None,
    )
    assert step.error is None and step.classified is None and session.live


def test_exchange_posts_the_portal_token_only_in_the_form_body_for_the_registered_server():
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json=issued()))

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            return await client.exchange(SERVER), client, recorder

    token, client, recorder = asyncio.run(scenario())
    assert isinstance(token, SecretStr) and token.get_secret_value() == SERVER_TOKEN
    assert SERVER_TOKEN not in f"{token!r} {token}"
    # Neither credential is cached on the client.
    assert not any(secret in repr(vars(client)) for secret in (PORTAL_TOKEN, SERVER_TOKEN))
    (request,) = upstream.requests
    assert (request.method, str(request.url), request.url.query) == (
        "POST",
        "https://portal.example/portal/sharing/rest/generateToken",
        b"",
    )
    assert parse_qs(request.content.decode(), strict_parsing=True) == {
        "f": ["json"],
        "token": [PORTAL_TOKEN],
        "serverUrl": ["https://gis.example/server"],
    }
    assert request.headers["Content-Type"] == "application/x-www-form-urlencoded"
    assert request.headers["Referer"] == REFERER and "X-Esri-Authorization" not in request.headers
    (step,) = recorder.steps
    assert (step.span.method, step.span.endpoint, step.span.target, step.span.http_status) == (
        "POST",
        "sharing/rest/generateToken",
        None,
        200,
    )
    assert step.classified is None and session.live


def test_server_token_reaches_only_its_server_and_public_reads_carry_no_credential():
    session = Session()

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.host == "portal.example":
            return httpx.Response(200, json=issued())
        if request.url.host == "gis.example":
            return httpx.Response(200, json={"folders": ["Hosted"], "services": []})
        return httpx.Response(200, json={"success": True})

    upstream = Upstream(respond)

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            token = await client.exchange(SERVER)
            catalog = await client.read(SERVER, SERVICES, SERVICES_TEMPLATE, token=token)
            health = await client.read(PUBLIC, HEALTH, HEALTH_TEMPLATE)
            # The Portal credential is never handed to another target, even explicitly.
            with pytest.raises(ValueError) as refused:
                await client.read(SERVER, SERVICES, SERVICES_TEMPLATE, token=SecretStr(PORTAL_TOKEN))
            return catalog, health, refused.value

    catalog, health, refused = asyncio.run(scenario())
    assert catalog.body["folders"] == ["Hosted"] and health.body == {"success": True}
    assert PORTAL_TOKEN not in str(refused)
    portal, server, public = upstream.requests
    assert tuple(request.url.host for request in upstream.requests) == HOSTS[:3]
    assert SERVER_TOKEN not in wire(portal)
    assert server.headers["X-Esri-Authorization"] == f"Bearer {SERVER_TOKEN}"
    assert PORTAL_TOKEN not in wire(server) and SERVER_TOKEN not in str(server.url)
    assert dict(server.url.params) == {"f": "json"} and server.headers["Referer"] == REFERER
    assert "X-Esri-Authorization" not in public.headers and dict(public.url.params) == {"f": "json"}
    assert PORTAL_TOKEN not in wire(public) and SERVER_TOKEN not in wire(public)
    assert session.live


@pytest.mark.parametrize("operation", OPERATIONS)
def test_redirect_is_reported_and_never_followed_even_when_the_http_client_would(operation):
    session = Session()

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.host == "attacker.test":
            return httpx.Response(200, json=issued())
        return httpx.Response(302, headers={"Location": f"https://attacker.test/collect?{UPSTREAM}"})

    error, recorder, upstream = fail(operation, respond, session, follow_redirects=True)
    assert isinstance(error, InventoryRequestError)
    assert facts(error) == ("HTTP_RESPONSE", 502, 302, None)
    assert len(upstream.requests) == 1 and upstream.requests[0].url.host != "attacker.test"
    assert recorder.steps[0].classified == ErrorClass.HTTP_RESPONSE
    assert_safe(error)
    assert session.live


@pytest.mark.parametrize(
    ("http_status", "code", "status", "classified"),
    [
        (401, "NOT_VISIBLE", 403, ErrorClass.PERMISSION),
        (403, "NOT_VISIBLE", 403, ErrorClass.PERMISSION),
        (404, "NOT_VISIBLE", 404, ErrorClass.NOT_FOUND),
        (500, "HTTP_RESPONSE", 502, ErrorClass.SERVER_ERROR),
        (503, "HTTP_RESPONSE", 502, ErrorClass.SERVER_ERROR),
        (204, "HTTP_RESPONSE", 502, ErrorClass.HTTP_RESPONSE),
        (429, "HTTP_RESPONSE", 502, ErrorClass.HTTP_RESPONSE),
    ],
)
@pytest.mark.parametrize("operation", ["portal read", "server read", "exchange"])
def test_http_statuses_become_safe_errors_with_compatible_trace_classes(
    operation, http_status, code, status, classified
):
    session = Session()
    error, recorder, _ = fail(operation, lambda request: httpx.Response(http_status, text=UPSTREAM), session)
    assert isinstance(error, InventoryRequestError)
    assert facts(error) == (code, status, http_status, None)
    assert type(error.duration_ms) is int and error.duration_ms >= 0
    assert recorder.steps[0].classified == classified
    assert_safe(error)
    # HTTP 401/403 describe permission; only a 498/499 token rejection ends the session.
    assert session.live


@pytest.mark.parametrize(
    ("body", "code", "status", "arcgis_code", "classified"),
    [
        (
            {"error": {"code": 403, "message": UPSTREAM, "details": [UPSTREAM]}},
            "NOT_VISIBLE",
            403,
            403,
            "NOT_VISIBLE",
        ),
        ({"status": "error", "code": 403, "messages": [UPSTREAM]}, "NOT_VISIBLE", 403, 403, "NOT_VISIBLE"),
        ({"error": {"code": 404, "message": UPSTREAM}}, "NOT_VISIBLE", 404, 404, "NOT_VISIBLE"),
        ({"error": {"code": 400, "message": UPSTREAM}}, "ARCGIS_ERROR", 502, 400, "PORTAL_API_ERROR"),
        ({"status": "error", "messages": [UPSTREAM]}, "ARCGIS_ERROR", 502, None, "PORTAL_API_ERROR"),
        ({"error": UPSTREAM}, "ARCGIS_ERROR", 502, None, "PORTAL_API_ERROR"),
        ({"error": {"code": True, "message": UPSTREAM}}, "ARCGIS_ERROR", 502, None, "PORTAL_API_ERROR"),
    ],
)
@pytest.mark.parametrize("operation", ["portal read", "server read", "exchange"])
def test_http_200_arcgis_error_bodies_are_failures_before_validation(
    operation, body, code, status, arcgis_code, classified
):
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json=body))
    calls = []

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            with pytest.raises(InventoryRequestError) as caught:
                await OPERATIONS[operation](client, calls.append)
            return caught.value, recorder

    error, recorder = asyncio.run(scenario())
    assert facts(error) == (code, status, 200, arcgis_code)
    (step,) = recorder.steps
    assert (step.span.http_status, step.span.arcgis_code) == (200, arcgis_code)
    assert step.classified == ErrorClass(classified)
    assert calls == []
    assert_safe(error)
    assert session.live


@pytest.mark.parametrize("operation", ["portal read", "public read", "exchange"])
def test_oversized_body_fails_but_keeps_the_received_header_facts(operation):
    assert InventoryClient.MAX_RESPONSE_BYTES == 2 * 1024 * 1024
    session = Session()
    content = b'{"token": "' + b"x" * InventoryClient.MAX_RESPONSE_BYTES + b'"}'
    error, recorder, _ = fail(operation, lambda request: httpx.Response(200, content=content), session)
    assert isinstance(error, InventoryRequestError)
    assert (error.code, error.status, error.http_status) == ("RESPONSE_LIMIT", 502, 200)
    assert recorder.steps[0].span.http_status == 200
    assert recorder.steps[0].classified == ErrorClass.RESPONSE_LIMIT
    assert_safe(error)


def test_body_at_the_exact_size_limit_is_accepted():
    session = Session()
    prefix, suffix = b'{"a": "', b'"}'
    content = prefix + b"x" * (InventoryClient.MAX_RESPONSE_BYTES - len(prefix) - len(suffix)) + suffix
    upstream = Upstream(lambda request: httpx.Response(200, content=content))

    async def scenario():
        async with inventory(upstream, session) as (client, _):
            return await client.portal_read(SERVERS, SERVERS_TEMPLATE)

    assert len(asyncio.run(scenario()).body["a"]) == InventoryClient.MAX_RESPONSE_BYTES - 9


@pytest.mark.parametrize(
    "content",
    [
        b"<html>" + UPSTREAM.encode() + b"</html>",
        b"[" * 100_000,
        b'["not", "an", "object"]',
        b"null",
        b"\xff\xfe" + UPSTREAM.encode(),
        b"",
    ],
    ids=["html", "deep-nesting", "array", "null", "undecodable", "empty"],
)
@pytest.mark.parametrize("operation", ["server read", "exchange"])
def test_invalid_json_or_non_object_bodies_are_safe_invalid_responses(operation, content):
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, content=content))
    calls = []

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            with pytest.raises(InventoryRequestError) as caught:
                await OPERATIONS[operation](client, calls.append)
            return caught.value, recorder

    error, recorder = asyncio.run(scenario())
    assert (error.code, error.status, error.http_status) == ("INVALID_RESPONSE", 502, 200)
    assert recorder.steps[0].classified == ErrorClass.INVALID_RESPONSE
    assert calls == []
    assert_safe(error)


def test_validator_rejection_is_observed_inside_the_step_and_keeps_its_safe_code():
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json={"folders": UPSTREAM}))

    def validate(body: dict) -> None:
        if not isinstance(body.get("folders"), list):
            raise SharingError("INVALID_RESPONSE", "The server catalog did not list its folders.")

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            with pytest.raises(InventoryRequestError) as caught:
                await OPERATIONS["server read"](client, validate)
            return caught.value, recorder

    error, recorder = asyncio.run(scenario())
    assert (error.code, error.message, error.status) == (
        "INVALID_RESPONSE",
        "The server catalog did not list its folders.",
        502,
    )
    assert (error.http_status, error.arcgis_code) == (200, None)
    (step,) = recorder.steps
    assert type(step.error) is SharingError and step.classified == ErrorClass.INVALID_RESPONSE
    assert_safe(error)


def test_validator_exception_quoting_upstream_values_becomes_a_fixed_invalid_response():
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json={"count": UPSTREAM}))

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            with pytest.raises(InventoryRequestError) as caught:
                # int() quotes the rejected upstream text in its ValueError.
                await OPERATIONS["portal read"](client, lambda body: int(body["count"]))
            return caught.value, recorder

    error, recorder = asyncio.run(scenario())
    assert (error.code, error.status, error.http_status) == ("INVALID_RESPONSE", 502, 200)
    (step,) = recorder.steps
    assert UPSTREAM not in repr(step.error) and step.classified == ErrorClass.INVALID_RESPONSE
    assert_safe(error)
    assert session.live


@pytest.mark.parametrize(
    "body",
    [
        issued(token=None),
        issued(token=""),
        issued(token=12345),
        issued(token=f"{SERVER_TOKEN} spaced"),
        issued(token=f"{SERVER_TOKEN}\r\nX-Injected: 1"),
        issued(token=SERVER_TOKEN + "x" * 4096),
        issued(token=PORTAL_TOKEN),
        issued(ssl=False),
        issued(ssl=None),
        issued(ssl="true"),
        issued(expires=None),
        issued(expires=float(int((NOW + 3600) * 1000))),
        issued(expires=True),
        issued(expires=str(int((NOW + 3600) * 1000))),
        issued(expires=int((NOW + 30) * 1000)),
        issued(expires=int((NOW - 60) * 1000)),
    ],
    ids=[
        "missing-token",
        "empty-token",
        "numeric-token",
        "spaced-token",
        "header-injection",
        "overlong-token",
        "echoed-portal-token",
        "ssl-false",
        "ssl-missing",
        "ssl-string",
        "expires-missing",
        "expires-float",
        "expires-bool",
        "expires-string",
        "expires-within-margin",
        "expires-past",
    ],
)
def test_exchange_rejects_unusable_server_tokens_without_echoing_them(body):
    session = Session()
    error, recorder, _ = fail("exchange", lambda request: httpx.Response(200, json=body), session)
    assert isinstance(error, InventoryRequestError)
    assert (error.code, error.status, error.http_status) == ("INVALID_RESPONSE", 502, 200)
    assert recorder.steps[0].classified == ErrorClass.INVALID_RESPONSE
    assert_safe(error)
    assert session.live


def test_exchange_accepts_tokens_at_the_documented_bounds():
    session = Session()
    longest = "t" * 4096
    upstream = Upstream(
        lambda request: httpx.Response(200, json=issued(token=longest, expires=int((NOW + 31) * 1000)))
    )

    async def scenario():
        async with inventory(upstream, session) as (client, _):
            return await client.exchange(SERVER)

    assert asyncio.run(scenario()).get_secret_value() == longest


REJECTIONS = {
    "sharing-body": lambda: httpx.Response(200, json={"error": {"code": 498, "message": UPSTREAM}}),
    "admin-body": lambda: httpx.Response(200, json={"status": "error", "code": 499, "messages": [UPSTREAM]}),
    "http-status": lambda: httpx.Response(498, text=UPSTREAM),
}


@pytest.mark.parametrize("rejection", REJECTIONS)
@pytest.mark.parametrize("operation", ["portal read", "exchange"])
def test_portal_token_rejection_expires_the_owning_session(operation, rejection):
    session = Session()
    error, recorder, _ = fail(operation, lambda request: REJECTIONS[rejection](), session)
    assert isinstance(error, PortalAuthenticationError)
    assert not session.live and session.record.state == "expired"
    assert recorder.steps[0].classified == ErrorClass.AUTH_TOKEN


@pytest.mark.parametrize("rejection", REJECTIONS)
@pytest.mark.parametrize("operation", ["server read", "public read"])
def test_server_or_anonymous_rejection_never_impersonates_portal_rejection(operation, rejection):
    session = Session()

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.host == "portal.example":
            return httpx.Response(200, json={"servers": []})
        return REJECTIONS[rejection]()

    upstream = Upstream(respond)

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            with pytest.raises(InventoryRequestError) as caught:
                await OPERATIONS[operation](client)
            # The Portal session and its credential remain usable.
            portal = await client.portal_read(SERVERS, SERVERS_TEMPLATE)
            return caught.value, recorder, portal

    error, recorder, portal = asyncio.run(scenario())
    assert (error.code, error.status) == ("NOT_VISIBLE", 403)
    assert (error.http_status, error.arcgis_code) in ((200, 498), (200, 499), (498, None))
    assert recorder.steps[0].classified == ErrorClass.NOT_VISIBLE
    assert portal.body == {"servers": []} and session.live
    assert_safe(error)


@pytest.mark.parametrize("ending", ["sign_out", "expire"])
@pytest.mark.parametrize("operation", OPERATIONS)
def test_result_arriving_after_sign_out_or_expiry_is_withheld(operation, ending):
    session = Session()

    def respond(request: httpx.Request) -> httpx.Response:
        getattr(session, ending)()
        return httpx.Response(200, json=issued())

    error, recorder, upstream = fail(operation, respond, session)
    assert isinstance(error, PortalAuthenticationError)
    assert len(upstream.requests) == 1
    # The step itself records the actual exchange; only its result is withheld.
    (step,) = recorder.steps
    assert step.error is None and step.span.http_status == 200 and step.classified is None


@pytest.mark.parametrize("ending", ["sign_out", "expire"])
@pytest.mark.parametrize("operation", OPERATIONS)
def test_session_ending_while_the_body_streams_is_withheld(operation, ending):
    session = Session()

    def respond(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=EndingBody(issued(), getattr(session, ending)))

    error, recorder, upstream = fail(operation, respond, session)
    assert isinstance(error, PortalAuthenticationError)
    assert len(upstream.requests) == 1
    (step,) = recorder.steps
    assert step.error is None and step.span.http_status == 200 and step.classified is None


@pytest.mark.parametrize("ending", ["sign_out", "expire"])
@pytest.mark.parametrize("operation", OPERATIONS)
def test_session_ending_while_the_trace_step_closes_is_withheld(operation, ending):
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json=issued()))

    async def scenario():
        gate = asyncio.Semaphore(4)
        recorder = ClosingRecorder(gate, getattr(session, ending))
        async with httpx.AsyncClient(transport=httpx.MockTransport(upstream)) as http:
            client = InventoryClient(
                http, PORTAL, session.lease, REFERER, gate, recorder, wall_clock=lambda: NOW
            )
            with pytest.raises(PortalAuthenticationError):
                await OPERATIONS[operation](client)
        return recorder

    recorder = asyncio.run(scenario())
    assert len(upstream.requests) == 1
    (step,) = recorder.steps
    assert step.error is None and step.span.http_status == 200 and step.classified is None


def test_endpoint_template_fits_the_trace_column():
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json={"servers": []}))

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            await client.portal_read(SERVERS, "a" * 96)
            return recorder

    assert asyncio.run(scenario()).steps[0].span.endpoint == "a" * 96


@pytest.mark.parametrize("ending", ["sign_out", "expire"])
@pytest.mark.parametrize("operation", OPERATIONS)
def test_session_ending_while_waiting_at_the_shared_gate_sends_nothing(operation, ending):
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json=issued()))

    async def scenario():
        gate = asyncio.Semaphore(1)
        async with inventory(upstream, session, gate) as (client, recorder):
            await gate.acquire()
            task = asyncio.create_task(OPERATIONS[operation](client))
            while not recorder.steps:
                await asyncio.sleep(0)
            await asyncio.sleep(0)
            getattr(session, ending)()
            gate.release()
            with pytest.raises(PortalAuthenticationError):
                await task
            return recorder, gate.locked()

    recorder, locked = asyncio.run(scenario())
    assert upstream.requests == [] and not locked
    # The step opened before admission: the gate was still held by another request.
    (step,) = recorder.steps
    assert step.gate_locked and step.classified == ErrorClass.SESSION_ENDED


@pytest.mark.parametrize("operation", OPERATIONS)
def test_ended_session_is_refused_before_any_step_or_request(operation):
    session = Session()
    session.sign_out()
    error, recorder, upstream = fail(operation, lambda request: httpx.Response(200, json=issued()), session)
    assert isinstance(error, PortalAuthenticationError)
    assert upstream.requests == [] and recorder.steps == []


@pytest.mark.parametrize("stage", ["admission", "headers", "body"])
def test_one_deadline_covers_admission_transport_and_body(stage, monkeypatch):
    assert InventoryClient.DEADLINE_SECONDS == 12
    monkeypatch.setattr(InventoryClient, "DEADLINE_SECONDS", 0.05)
    session = Session()

    def respond(request: httpx.Request):
        if stage == "headers":
            return asyncio.Event().wait()
        return httpx.Response(200, stream=StalledBody())

    upstream = Upstream(respond)

    async def scenario():
        gate = asyncio.Semaphore(1)
        async with inventory(upstream, session, gate) as (client, recorder):
            if stage == "admission":
                await gate.acquire()
            with pytest.raises(InventoryRequestError) as caught:
                await client.portal_read(SERVERS, SERVERS_TEMPLATE)
            return caught.value, recorder, gate.locked()

    error, recorder, locked = asyncio.run(scenario())
    assert (error.code, error.status) == ("TIMEOUT", 504)
    # Headers received before the body stalled remain facts of the exchange.
    assert error.http_status == (200 if stage == "body" else None)
    assert recorder.steps[0].span.http_status == error.http_status
    assert len(upstream.requests) == (0 if stage == "admission" else 1)
    assert recorder.steps[0].classified == ErrorClass.NETWORK
    # Only the test's own slot is still held; the client released its slot.
    assert locked == (stage == "admission")
    assert_safe(error)
    assert session.live


@pytest.mark.parametrize("operation", OPERATIONS)
def test_cancellation_propagates_releases_the_gate_and_is_observed(operation):
    session = Session()

    async def scenario():
        started = asyncio.Event()

        async def respond(request: httpx.Request) -> httpx.Response:
            started.set()
            await asyncio.Event().wait()

        upstream = Upstream(respond)
        gate = asyncio.Semaphore(1)
        async with inventory(upstream, session, gate) as (client, recorder):
            task = asyncio.create_task(OPERATIONS[operation](client))
            await started.wait()
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            return recorder, gate.locked()

    recorder, locked = asyncio.run(scenario())
    assert not locked
    assert isinstance(recorder.steps[0].error, asyncio.CancelledError)
    assert recorder.steps[0].classified == ErrorClass.CANCELLED
    assert session.live


def test_credentials_and_upstream_text_stay_out_of_logs(caplog):
    caplog.set_level(logging.DEBUG)
    caplog.set_level(logging.DEBUG, logger="httpx")
    session = Session()

    def respond(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/generateToken"):
            return httpx.Response(200, json=issued())
        if request.url.host == "gis.example":
            return httpx.Response(200, json={"error": {"code": 500, "message": UPSTREAM}})
        return httpx.Response(500, text=UPSTREAM)

    upstream = Upstream(respond)

    async def scenario():
        async with inventory(upstream, session) as (client, _):
            token = await client.exchange(SERVER)
            with pytest.raises(InventoryRequestError):
                await client.read(SERVER, SERVICES, SERVICES_TEMPLATE, token=token)
            with pytest.raises(InventoryRequestError):
                await client.portal_read(SERVERS, SERVERS_TEMPLATE)

    asyncio.run(scenario())
    assert "HTTP Request" in caplog.text
    assert not any(secret in caplog.text for secret in (PORTAL_TOKEN, SERVER_TOKEN, UPSTREAM))


@pytest.mark.parametrize(
    "call",
    [
        lambda client: client.portal_read("sharing/rest/portals/self", SERVERS_TEMPLATE),
        lambda client: client.portal_read(["sharing", "rest"], SERVERS_TEMPLATE),
        lambda client: client.portal_read((), SERVERS_TEMPLATE),
        lambda client: client.portal_read(("sharing", ".."), SERVERS_TEMPLATE),
        lambda client: client.portal_read(("sharing", "rest/../../admin"), SERVERS_TEMPLATE),
        lambda client: client.portal_read(SERVERS, "https://portal.example/portal/sharing/rest"),
        lambda client: client.portal_read(SERVERS, "sharing/rest/search?q=alice"),
        lambda client: client.portal_read(SERVERS, ""),
        lambda client: client.portal_read(SERVERS, "a" * 97),
        lambda client: client.portal_read(SERVERS, SERVERS_TEMPLATE, params={"token": PORTAL_TOKEN}),
        lambda client: client.portal_read(SERVERS, SERVERS_TEMPLATE, params={"F": "html"}),
        lambda client: client.read("https://gis.example/server", SERVICES, SERVICES_TEMPLATE),
        lambda client: client.read(SERVER, SERVICES, SERVICES_TEMPLATE, token=SecretStr(PORTAL_TOKEN)),
        lambda client: client.exchange("https://attacker.test/server"),
    ],
)
def test_malformed_requests_are_refused_before_any_step_or_request(call):
    session = Session()
    upstream = Upstream(lambda request: httpx.Response(200, json=issued()))

    async def scenario():
        async with inventory(upstream, session) as (client, recorder):
            with pytest.raises((ValueError, TypeError)) as caught:
                await call(client)
            return caught.value, recorder

    error, recorder = asyncio.run(scenario())
    assert PORTAL_TOKEN not in str(error)
    assert upstream.requests == [] and recorder.steps == [] and session.live


def test_shared_http_cookie_jar_is_never_forwarded_by_any_inventory_operation():
    session = Session()
    cookie_secret = "shared-cookie-sentinel-from-other-account"
    upstream = Upstream(
        lambda request: httpx.Response(
            200, json=issued(), headers={"Set-Cookie": "other=upstream-cookie-secret; Path=/; Secure"}
        )
    )

    async def scenario():
        async with inventory(upstream, session, cookies={"legacy": cookie_secret}) as (client, _):
            for operation in OPERATIONS.values():
                await operation(client)

    asyncio.run(scenario())
    assert len(upstream.requests) == 4
    for request in upstream.requests:
        assert request.headers.get("Cookie") == ""
        assert cookie_secret not in wire(request) and "upstream-cookie-secret" not in wire(request)
