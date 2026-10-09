"""Fixed probe behavior through the real Sharing client and synthetic HTTP peers."""

import asyncio
import json
import ssl
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC

import httpx
import pytest
from pydantic import SecretStr

import app.performance.probes as probes
from app.auth.store import SessionStore
from app.clients.observer import RequestSpan
from app.clients.portal_auth import PortalIdentity
from app.clients.sharing import PortalAuthenticationError, SharingClient, SharingError
from app.operations.catalog import ErrorClass, classify_span
from app.performance.network_phases import NetworkPhaseCode
from app.performance.probes import PROBE_LABELS, PROBE_LIMITATIONS, PerformanceProbeService

PRIVATE = "synthetic-private-body-account-header-credential"
PORTAL = "https://synthetic-portal.example/portal"
INFO = {"currentVersion": "11.4", "privateConfiguration": PRIVATE}
SEARCH = {
    "total": 2,
    "start": 1,
    "num": 1,
    "nextStart": 2,
    "results": [{"id": PRIVATE, "owner": PRIVATE, "configuration": PRIVATE}],
    "query": PRIVATE,
}
PREFIXES = (
    "connection.connect_tcp",
    "connection.start_tls",
    "http11.send_request_headers",
    "http11.send_request_body",
    "http11.receive_response_headers",
)


class OpaqueInfo(dict):
    def get(self, key, default=None):
        raise AssertionError("Transport information must not be inspected.")

    def items(self):
        raise AssertionError("Transport information must not be copied.")

    def __repr__(self):
        raise AssertionError("Transport information must not be represented.")


async def event(trace, name):
    if trace is not None:
        await trace(name, OpaqueInfo(request=PRIVATE, exception=PRIVATE, headers=PRIVATE))


class TracedBody(httpx.AsyncByteStream):
    def __init__(self, content: bytes, trace):
        self._content = content
        self._trace = trace
        self._closed = False

    async def __aiter__(self):
        await event(self._trace, "http11.receive_response_body.started")
        yield self._content
        await event(self._trace, "http11.receive_response_body.complete")

    async def aclose(self):
        if not self._closed:
            self._closed = True
            await event(self._trace, "http11.response_closed.started")
            await event(self._trace, "http11.response_closed.complete")


@dataclass
class Reply:
    body: object = None
    status: int = 200
    raw: bytes | None = None


class Peer:
    def __init__(self, respond, *, emit_events=True):
        self.requests: list[httpx.Request] = []
        self._respond = respond
        self._emit_events = emit_events

    async def __call__(self, request: httpx.Request):
        self.requests.append(request)
        reply = self._respond(request)
        if asyncio.iscoroutine(reply):
            reply = await reply
        if isinstance(reply, httpx.Response):
            return reply
        trace = request.extensions.get("trace") if self._emit_events else None
        for prefix in PREFIXES:
            await event(trace, f"{prefix}.started")
            await event(trace, f"{prefix}.complete")
        content = json.dumps(reply.body).encode() if reply.raw is None else reply.raw
        return httpx.Response(
            reply.status,
            stream=TracedBody(content, trace),
            headers={"X-Private-Header": PRIVATE, "Set-Cookie": f"private={PRIVATE}"},
        )


@dataclass
class Recorded:
    span: RequestSpan
    error: BaseException | None = None

    @property
    def classification(self):
        return classify_span(self.span, self.error)


class Recorder:
    def __init__(self):
        self.steps: list[Recorded] = []
        self.opened = asyncio.Event()

    @asynccontextmanager
    async def request(self, method, endpoint, target=None):
        step = Recorded(RequestSpan(method, endpoint, target))
        self.steps.append(step)
        self.opened.set()
        try:
            yield step.span
        except BaseException as error:
            step.error = error
            raise


class Session:
    def __init__(self):
        self.store = SessionStore(lambda: 100.0, lambda: 1_900_000_000.0)
        _, pending = self.store.issue()
        _, self.record = self.store.establish(
            pending,
            PortalIdentity("synthetic-private-account", "", "org_admin", None),
            SecretStr(PRIVATE),
            1_900_003_600.0,
        )
        self.lease = self.store.lease(self.record)

    def end(self):
        self.store.replace(self.record)


@asynccontextmanager
async def harness(respond, *, observer=None, confirm=None, gate=None, session=None, emit_events=True):
    peer = Peer(respond, emit_events=emit_events)
    factories = []
    gate = gate or asyncio.Semaphore(1)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(peer), trust_env=False, follow_redirects=False
    ) as http:

        def factory(network, observed):
            factories.append((network, observed))
            return SharingClient(
                http,
                PORTAL,
                SecretStr(PRIVATE) if session is None else None,
                session=None if session is None else session.lease,
                gate=gate,
                observer=observed,
                transport_trace=network.trace,
            )

        confirm = confirm or (session.lease.confirm if session is not None else lambda: None)
        yield PerformanceProbeService(factory, confirm, observer), peer, factories, gate


def assert_private(result):
    encoded = result.model_dump_json()
    for value in (PRIVATE, "synthetic-portal.example", "synthetic-private-account"):
        assert value not in encoded
    for key in ("results", "currentVersion", "query", "configuration", "headers", "token"):
        assert key not in result.model_dump()
    assert result.limitations == list(PROBE_LIMITATIONS)


@pytest.mark.parametrize(
    "kind, body, path, params",
    [
        ("portal-information", INFO, "/portal/sharing/rest", {"f": "json"}),
        (
            "portal-search",
            SEARCH,
            "/portal/sharing/rest/search",
            {"f": "json", "q": "*", "num": "1", "start": "1"},
        ),
    ],
)
def test_only_fixed_reads_are_sent_and_native_body_is_discarded(kind, body, path, params):
    async def run():
        recorder = Recorder()
        async with harness(lambda request: Reply(body), observer=recorder) as (service, peer, factories, _):
            result = await service.run(kind)
            assert len(peer.requests) == len(factories) == len(recorder.steps) == 1
            request = peer.requests[0]
            assert request.method == "GET" and request.url.path == path
            assert dict(request.url.params) == params
            assert request.headers["X-Esri-Authorization"] == f"Bearer {PRIVATE}"
            assert result.status == "completed" and result.error_class is None
            assert result.http_status == 200 and result.arcgis_code is None
            assert result.kind == kind and result.label == PROBE_LABELS[kind]
            assert result.checked_at.tzinfo is UTC
            assert result.duration_ms is not None and int(result.duration_ms) >= 0
            assert result.network_phases.status == "complete"
            assert len(result.network_phases.phases) == 7
            # The same span the recorder receives is the one the actual client updates.
            assert factories[0][1].span is recorder.steps[0].span
            assert recorder.steps[0].classification is None
            assert recorder.steps[0].span.http_status == 200
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize("kind", [None, False, 1, [], {}, "", "portal-health", "PORTAL-SEARCH", PORTAL])
def test_invalid_kind_is_refused_before_factory_or_contact(kind):
    async def run():
        confirmations = []
        async with harness(lambda request: Reply(INFO), confirm=lambda: confirmations.append(True)) as (
            service,
            peer,
            factories,
            _,
        ):
            with pytest.raises(ValueError, match="fixed Portal probe kind"):
                await service.run(kind)
            assert confirmations == [True]
            assert factories == [] and peer.requests == []

    asyncio.run(run())


@pytest.mark.parametrize("version", [11.4, 11, "11.4", "0.0001"])
def test_information_accepts_only_native_positive_finite_version_scalars(version):
    async def run():
        async with harness(lambda request: Reply({"currentVersion": version})) as (service, _, _, _):
            assert (await service.run("portal-information")).status == "completed"

    asyncio.run(run())


@pytest.mark.parametrize(
    "version",
    [
        None,
        False,
        True,
        0,
        -1,
        0.0,
        "0",
        "NaN",
        "Infinity",
        float("nan"),
        float("inf"),
        [],
        {},
        "11.4.0",
        2**1000,
        "9" * 1000,
    ],
)
def test_invalid_information_is_failed_without_projecting_the_value(version):
    async def run():
        recorder = Recorder()
        async with harness(
            lambda request: Reply({"currentVersion": version, "private": PRIVATE}), observer=recorder
        ) as (
            service,
            _,
            _,
            _,
        ):
            result = await service.run("portal-information")
            assert result.status == "failed" and result.error_class == ErrorClass.INVALID_RESPONSE
            assert recorder.steps[0].classification == ErrorClass.INVALID_RESPONSE
            assert isinstance(recorder.steps[0].error, SharingError)
            assert result.http_status == 200
            assert result.network_phases.status == "complete"
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "changes",
    [
        {"total": -1},
        {"total": None},
        {"total": True},
        {"total": 10_001},
        {"total": 2**1000},
        {"total": "2"},
        {"total": 2.0},
        {"start": 0},
        {"start": True},
        {"start": "1"},
        {"num": 2},
        {"num": None},
        {"num": True},
        {"num": 0},
        {"nextStart": 0},
        {"nextStart": 1},
        {"nextStart": 3},
        {"nextStart": None},
        {"results": None},
        {"results": {}},
        {"results": [PRIVATE]},
        {"results": [{}, {}]},
        {"total": 0},
    ],
)
def test_search_requires_the_bounded_native_first_page_contract(changes):
    async def run():
        recorder = Recorder()
        async with harness(lambda request: Reply({**SEARCH, **changes}), observer=recorder) as (
            service,
            _,
            _,
            _,
        ):
            result = await service.run("portal-search")
            assert result.status == "failed" and result.error_class == ErrorClass.INVALID_RESPONSE
            assert recorder.steps[0].classification == ErrorClass.INVALID_RESPONSE
            assert isinstance(recorder.steps[0].error, SharingError)
            assert result.http_status == 200 and result.network_phases.status == "complete"
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize("removed", ["total", "start", "num", "nextStart", "results"])
def test_missing_search_contract_fields_do_not_establish_completion(removed):
    async def run():
        body = {key: value for key, value in SEARCH.items() if key != removed}
        async with harness(lambda request: Reply(body)) as (service, _, _, _):
            assert (await service.run("portal-search")).error_class == ErrorClass.INVALID_RESPONSE

    asyncio.run(run())


def test_empty_native_search_is_completion_without_a_health_or_visibility_claim():
    async def run():
        body = {"total": 0, "start": 1, "num": 0, "nextStart": -1, "results": []}
        async with harness(lambda request: Reply(body)) as (service, _, _, _):
            result = await service.run("portal-search")
            assert result.status == "completed"
            assert "health" not in result.model_dump()
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize("code", [403, 500, 0, None, "403", 2**1000])
def test_http_200_arcgis_error_remains_a_failed_recorded_exchange_with_safe_codes(code):
    async def run():
        recorder = Recorder()
        async with harness(
            lambda request: Reply({"error": {"code": code, "message": PRIVATE, "details": [PRIVATE]}}),
            observer=recorder,
        ) as (service, _, factories, _):
            result = await service.run("portal-search")
            assert result.status == "failed" and result.error_class == ErrorClass.PORTAL_API_ERROR
            assert result.http_status == 200
            assert result.arcgis_code == (code if type(code) is int and 0 <= code <= 99_999 else None)
            assert result.network_phases.status == "complete"
            assert result.network_phases.error_class is None
            assert "transport_failed" not in result.network_phases.issues
            step = recorder.steps[0]
            assert factories[0][1].span is step.span
            assert isinstance(step.error, SharingError) and step.span.failure == "ARCGIS_ERROR"
            assert step.classification == result.error_class
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "status, expected",
    [
        (403, ErrorClass.PERMISSION),
        (404, ErrorClass.NOT_FOUND),
        (302, ErrorClass.HTTP_RESPONSE),
        (503, ErrorClass.SERVER_ERROR),
    ],
)
def test_http_failure_records_native_status_and_does_not_invent_transport_failure(status, expected):
    async def run():
        recorder = Recorder()
        async with harness(lambda request: Reply({"private": PRIVATE}, status), observer=recorder) as (
            service,
            peer,
            _,
            _,
        ):
            result = await service.run("portal-information")
            assert len(peer.requests) == 1
            assert result.status == "failed" and result.http_status == status
            assert result.error_class == expected == recorder.steps[0].classification
            assert result.network_phases.error_class is None
            assert "transport_failed" not in result.network_phases.issues
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "raw, expected",
    [
        (b"<html>synthetic-private-body-account-header-credential</html>", ErrorClass.INVALID_RESPONSE),
        (b"\xff", ErrorClass.INVALID_RESPONSE),
        (b"[]", ErrorClass.INVALID_RESPONSE),
        (b"null", ErrorClass.INVALID_RESPONSE),
        (b'"synthetic-private-body-account-header-credential"', ErrorClass.INVALID_RESPONSE),
        (b"x" * (SharingClient.MAX_RESPONSE_BYTES + 1), ErrorClass.RESPONSE_LIMIT),
    ],
    ids=["html", "utf8", "array", "null", "scalar", "oversized"],
)
def test_invalid_or_oversized_body_is_bounded_and_safe(raw, expected):
    async def run():
        recorder = Recorder()
        async with harness(lambda request: Reply(raw=raw), observer=recorder) as (service, _, _, _):
            result = await service.run("portal-information")
            assert result.http_status == 200 and result.status == "failed"
            assert result.error_class == expected == recorder.steps[0].classification
            assert "transport_failed" not in result.network_phases.issues
            assert_private(result)

    asyncio.run(run())


def test_missing_transport_callbacks_remain_unknown_and_do_not_become_zero():
    async def run():
        async with harness(lambda request: Reply(INFO), emit_events=False) as (service, _, _, _):
            result = await service.run("portal-information")
            assert result.status == "completed"
            assert result.network_phases.status == "partial"
            assert result.network_phases.phases == []
            assert result.network_phases.native_event_names == []
            assert result.network_phases.unobserved_phase_codes == list(NetworkPhaseCode)
            assert result.network_phases.issues == ["unobserved_phases"]

    asyncio.run(run())


@pytest.mark.parametrize(
    "times, expected",
    [
        ((0, 0), "0"),
        ((1, 5_000_001), "5"),
        ((1, 0), None),
        ((0, 2**63 * 1_000_000), None),
        ((False, 0), None),
    ],
)
def test_console_duration_uses_native_integer_milliseconds_without_turning_unknown_into_zero(
    monkeypatch, times, expected
):
    native = iter(times)
    monkeypatch.setattr(probes, "perf_counter_ns", lambda: next(native))

    async def run():
        async with harness(lambda request: Reply(INFO)) as (service, _, _, _):
            assert (await service.run("portal-information")).duration_ms == expected

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["queue", "headers", "body"])
def test_one_owned_deadline_includes_queue_and_records_failure_before_return(monkeypatch, stage):
    assert PerformanceProbeService.PROBE_TIMEOUT_SECONDS == 10
    monkeypatch.setattr(PerformanceProbeService, "PROBE_TIMEOUT_SECONDS", 0.02)

    class StalledBody(httpx.AsyncByteStream):
        async def __aiter__(self):
            yield b'{"currentVersion":'
            await asyncio.Event().wait()

    async def respond(request):
        if stage == "headers":
            await asyncio.Event().wait()
        return httpx.Response(200, stream=StalledBody())

    async def run():
        recorder = Recorder()
        gate = asyncio.Semaphore(1)
        if stage == "queue":
            await gate.acquire()
        async with harness(respond, observer=recorder, gate=gate) as (service, peer, _, _):
            result = await service.run("portal-information")
            expected = ErrorClass.TIMEOUT if stage == "queue" else ErrorClass.NETWORK
            assert result.status == "failed" and result.error_class == expected
            assert result.http_status == (200 if stage == "body" else None)
            assert len(peer.requests) == (0 if stage == "queue" else 1)
            assert isinstance(recorder.steps[0].error, SharingError)
            assert recorder.steps[0].error.code == (
                "PROBE_ADMISSION_TIMEOUT" if stage == "queue" else "TIMEOUT"
            )
            assert recorder.steps[0].span.exchange_started == (stage != "queue")
            assert recorder.steps[0].classification == result.error_class
            assert gate.locked() == (stage == "queue")
            assert result.network_phases.error_class == (None if stage == "queue" else ErrorClass.NETWORK)
            assert ("transport_failed" in result.network_phases.issues) == (stage != "queue")
            if stage == "queue":
                assert result.network_phases.phases == []
                assert result.network_phases.native_event_names == []
                assert result.network_phases.unobserved_phase_codes == list(NetworkPhaseCode)
            assert_private(result)
        if stage == "queue":
            gate.release()

    asyncio.run(run())


@pytest.mark.parametrize("tls", [False, True])
def test_actual_client_transport_exception_preserves_its_native_classification(tls):
    async def respond(request):
        error = httpx.ConnectError(PRIVATE, request=request)
        if tls:
            raise error from ssl.SSLError(PRIVATE)
        raise error

    async def run():
        recorder = Recorder()
        async with harness(respond, observer=recorder) as (service, _, _, _):
            result = await service.run("portal-information")
            expected = ErrorClass.TLS if tls else ErrorClass.NETWORK
            assert result.status == "failed" and result.error_class == expected
            assert result.http_status is None and result.arcgis_code is None
            assert recorder.steps[0].classification == expected
            assert result.network_phases.error_class == expected
            assert "transport_failed" in result.network_phases.issues
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["enter", "exit"])
def test_observer_budget_expiry_does_not_invent_a_transport_failure(monkeypatch, stage):
    monkeypatch.setattr(PerformanceProbeService, "PROBE_TIMEOUT_SECONDS", 0.02)

    class SlowRecorder(Recorder):
        @asynccontextmanager
        async def request(self, method, endpoint, target=None):
            if stage == "enter":
                await asyncio.Event().wait()
            async with super().request(method, endpoint, target) as span:
                yield span
            await asyncio.Event().wait()

    async def run():
        recorder = SlowRecorder()
        async with harness(lambda request: Reply(INFO), observer=recorder) as (service, peer, _, _):
            result = await service.run("portal-information")
            assert result.status == "failed" and result.error_class == ErrorClass.TIMEOUT
            assert len(peer.requests) == (0 if stage == "enter" else 1)
            assert result.http_status == (None if stage == "enter" else 200)
            assert result.network_phases.error_class is None
            assert "transport_failed" not in result.network_phases.issues
            if stage == "exit":
                assert result.network_phases.status == "complete"
                assert recorder.steps[0].classification is None
            assert_private(result)

    asyncio.run(run())


@pytest.mark.parametrize("checkpoint", [1, 2, 3, 4, 5, 6])
def test_confirmation_withholds_results_at_admission_read_projection_and_return(checkpoint):
    async def run():
        session = Session()
        recorder = Recorder()
        confirmations = 0

        def confirm():
            nonlocal confirmations
            confirmations += 1
            if confirmations == checkpoint:
                session.end()
            session.lease.confirm()

        async with harness(
            lambda request: Reply(INFO), observer=recorder, session=session, confirm=confirm
        ) as (
            service,
            peer,
            factories,
            _,
        ):
            with pytest.raises(PortalAuthenticationError):
                await service.run("portal-information")
            assert len(peer.requests) == (0 if checkpoint <= 3 else 1)
            assert len(factories) == (0 if checkpoint <= 2 else 1)
            if checkpoint == 3:
                assert recorder.steps[0].classification == ErrorClass.SESSION_ENDED
            if checkpoint >= 4:
                assert recorder.steps[0].classification is None

    asyncio.run(run())


def test_real_session_ending_while_queued_prevents_any_contact():
    async def run():
        session = Session()
        recorder = Recorder()
        gate = asyncio.Semaphore(1)
        await gate.acquire()
        async with harness(lambda request: Reply(INFO), observer=recorder, session=session, gate=gate) as (
            service,
            peer,
            _,
            _,
        ):
            task = asyncio.create_task(service.run("portal-information"))
            await recorder.opened.wait()
            session.end()
            gate.release()
            with pytest.raises(PortalAuthenticationError):
                await task
            assert peer.requests == [] and not gate.locked()
            assert recorder.steps[0].classification == ErrorClass.SESSION_ENDED

    asyncio.run(run())


@pytest.mark.parametrize("body, status", [({"error": {"code": 498, "message": PRIVATE}}, 200), ({}, 498)])
def test_native_session_rejection_propagates_and_never_returns_a_probe_result(body, status):
    async def run():
        session = Session()
        recorder = Recorder()
        async with harness(lambda request: Reply(body, status), observer=recorder, session=session) as (
            service,
            peer,
            _,
            _,
        ):
            with pytest.raises(PortalAuthenticationError):
                await service.run("portal-search")
            assert len(peer.requests) == 1
            assert recorder.steps[0].classification == ErrorClass.AUTH_TOKEN
            with pytest.raises(PortalAuthenticationError):
                session.lease.confirm()

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["queue", "headers"])
def test_caller_cancellation_propagates_and_releases_owned_admission(stage):
    async def run():
        recorder = Recorder()
        started = asyncio.Event()
        gate = asyncio.Semaphore(1)
        if stage == "queue":
            await gate.acquire()

        async def respond(request):
            started.set()
            await asyncio.Event().wait()

        async with harness(respond, observer=recorder, gate=gate) as (service, peer, factories, _):
            task = asyncio.create_task(service.run("portal-information"))
            await (recorder.opened.wait() if stage == "queue" else started.wait())
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            assert len(peer.requests) == (0 if stage == "queue" else 1)
            assert gate.locked() == (stage == "queue")
            assert recorder.steps[0].classification == ErrorClass.CANCELLED
            phases = factories[0][0].finish()
            assert phases.error_class == ErrorClass.CANCELLED
            assert "transport_cancelled" in phases.issues
        if stage == "queue":
            gate.release()

    asyncio.run(run())
