"""Configured Server information probes use native client/admission boundaries."""

import asyncio
import ssl
from contextlib import asynccontextmanager

import httpx
import pytest

from app.auth.errors import ConsoleAuthError
from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.monitoring.sources import MonitoringSourceResolver
from app.operations.catalog import ErrorClass
from app.operations.policy import OperationsError
from app.performance.probe_models import SERVER_PROBE_LIMITATIONS
from app.performance.server_probes import ServerInformationProbeService
from tests.test_inventory_client import PORTAL, PORTAL_TOKEN, PUBLIC, REFERER, Session
from tests.test_monitoring_sources import CONFIGURED, REGISTRATION
from tests.test_performance_probes import INFO, PREFIXES, PRIVATE, Peer, Recorder, Reply, event


@asynccontextmanager
async def harness(*, reply=None, registered=None, organization=None, session=None, observer=None, gate=None):
    session = session or Session()
    recorder = observer or Recorder()
    gate = gate or asyncio.Semaphore(1)
    factories = []
    written = []

    async def respond(request):
        if request.url.host == "portal.example":
            assert request.headers["X-Esri-Authorization"] == f"Bearer {PORTAL_TOKEN}"
            assert request.extensions.get("trace") is None
            if request.url.path.endswith("/self"):
                body = organization if organization is not None else {"id": "fixture-org"}
            else:
                assert request.url.path.endswith("/servers") and request.method == "GET"
                body = registered if registered is not None else {"servers": [REGISTRATION]}
            if callable(body):
                body = body(request)
            if asyncio.iscoroutine(body):
                body = await body
            return body if isinstance(body, httpx.Response) else Reply(body)
        assert request.url.host == "gateway.example"
        assert request.url.path == "/arcgis/rest/info" and dict(request.url.params) == {"f": "json"}
        assert request.method == "GET" and not request.content
        assert "X-Esri-Authorization" not in request.headers and request.headers["Cookie"] == ""
        response = reply(request) if callable(reply) else reply
        if asyncio.iscoroutine(response):
            response = await response
        return Reply(INFO) if response is None else response

    peer = Peer(respond)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(peer), trust_env=False, follow_redirects=False
    ) as http:

        def resolver(observed):
            client = InventoryClient(http, PORTAL, session.lease, REFERER, gate, observed)
            return MonitoringSourceResolver(client, TargetRegistry([CONFIGURED]))

        def client(network, observed):
            factories.append((network, observed))
            return InventoryClient(
                http,
                PORTAL,
                session.lease,
                REFERER,
                gate,
                observed,
                transport_trace=network.trace,
            )

        async def save(result):
            written.append(result)

        service = ServerInformationProbeService(resolver, client, session.lease.confirm, recorder, save)
        yield service, peer, recorder, factories, written, session, gate


def assert_safe(result):
    payload = result.model_dump_json()
    assert result.kind == "server-information" and result.source_key == "hosting"
    assert result.label == "Configured Server information"
    assert result.limitations == list(SERVER_PROBE_LIMITATIONS)
    for hidden in (
        PRIVATE,
        PORTAL_TOKEN,
        "portal.example",
        "gateway.example",
        "gis.example",
        "currentVersion",
    ):
        assert hidden not in payload


def test_registration_is_current_but_native_events_and_http_facts_cover_only_final_anonymous_read():
    async def run():
        async with harness() as (service, peer, recorder, factories, written, session, _):
            result = await service.run("hosting")
            assert len(peer.requests) == len(recorder.steps) == 3 and len(factories) == len(written) == 1
            assert [step.span.endpoint for step in recorder.steps] == [
                "sharing/rest/portals/self",
                "sharing/rest/portals/{portalId}/servers",
                "server/rest/info",
            ]
            assert all(step.span.exchange_started for step in recorder.steps)
            assert all(step.classification is None for step in recorder.steps)
            assert factories[0][1].span is recorder.steps[-1].span
            assert result.status == "completed" and result.http_status == 200 and result.error_class is None
            assert result.network_phases.status == "complete" and len(result.network_phases.phases) == 7
            assert result.network_phases.native_event_names == [
                f"{prefix}.{state}"
                for prefix in (*PREFIXES, "http11.receive_response_body", "http11.response_closed")
                for state in ("started", "complete")
            ]
            assert written == [result] and session.live
            assert all("generateToken" not in request.url.path for request in peer.requests)
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize("source", [None, False, 1, {}, [], "", "Portal", "../hosting", PUBLIC.base_url])
def test_invalid_selection_refuses_before_any_admission_or_target_contact(source):
    async def run():
        async with harness() as (service, peer, _, factories, written, _, _):
            with pytest.raises(ConsoleAuthError) as caught:
                await service.run(source)
            assert caught.value.status == 422
            assert peer.requests == [] and factories == [] and written == []

    asyncio.run(run())


def test_unconfigured_alias_refuses_even_portal_contact_and_produces_no_probe_payload():
    async def run():
        async with harness() as (service, peer, _, factories, written, _, _):
            with pytest.raises(ConsoleAuthError) as caught:
                await service.run("unconfigured")
            assert caught.value.status == 422
            assert peer.requests == [] and factories == [] and written == []

    asyncio.run(run())


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [REGISTRATION, REGISTRATION],
        [REGISTRATION] * 101,
        "not-a-catalog",
        [{**REGISTRATION, "url": PUBLIC.base_url + "/suffix"}],
        [{**REGISTRATION, "adminUrl": "https://foreign.invalid/admin"}],
        [{**REGISTRATION, "id": "../invalid"}],
    ],
)
def test_missing_malformed_ambiguous_or_mismatched_registration_contacts_no_server(rows):
    async def run():
        async with harness(registered={"servers": rows}) as (
            service,
            peer,
            recorder,
            factories,
            written,
            _,
            _,
        ):
            with pytest.raises(OperationsError) as caught:
                await service.run("hosting")
            assert (caught.value.status, caught.value.code) == (503, "SERVER_SOURCE_NOT_VERIFIED")
            assert len(peer.requests) == len(recorder.steps) == 2
            assert all(request.url.host == "portal.example" for request in peer.requests)
            assert factories == [] and written == []
            assert PRIVATE not in str(caught.value)

    asyncio.run(run())


def test_registration_denial_records_its_actual_step_but_borrows_no_server_http_facts():
    async def run():
        denial = {"error": {"code": 403, "message": PRIVATE}}
        async with harness(registered=denial) as (service, peer, recorder, factories, written, session, _):
            with pytest.raises(OperationsError, match="current Server registration"):
                await service.run("hosting")
            assert len(peer.requests) == 2 and factories == [] and written == [] and session.live
            assert (recorder.steps[-1].span.http_status, recorder.steps[-1].span.arcgis_code) == (200, 403)

    asyncio.run(run())


@pytest.mark.parametrize("status", [401, 403, 404, 498, 499, 302, 503])
def test_server_http_refusal_never_exchanges_credentials_follows_redirects_or_expires_portal(status):
    async def run():
        async with harness(reply=Reply({"private": PRIVATE}, status)) as (
            service,
            peer,
            recorder,
            _,
            written,
            session,
            _,
        ):
            result = await service.run("hosting")
            assert (
                result.status == "failed" and result.http_status == status and result.error_class is not None
            )
            assert result.error_class != ErrorClass.AUTH_TOKEN and result.arcgis_code is None
            assert len(peer.requests) == 3 and len(written) == 1 and session.live
            assert recorder.steps[-1].classification == result.error_class
            assert result.network_phases.error_class is None
            assert "transport_failed" not in result.network_phases.issues
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize("code", [403, 498, 499, 500])
def test_arcgis_error_inside_http_200_is_safe_failure_without_rejecting_portal_session(code):
    async def run():
        body = {"error": {"code": code, "message": PRIVATE, "details": [PRIVATE]}}
        async with harness(reply=Reply(body)) as (service, peer, recorder, _, _, session, _):
            result = await service.run("hosting")
            assert result.status == "failed" and (result.http_status, result.arcgis_code) == (200, code)
            assert result.error_class == recorder.steps[-1].classification
            assert result.error_class != ErrorClass.AUTH_TOKEN and session.live and len(peer.requests) == 3
            assert "transport_failed" not in result.network_phases.issues
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize("body", [{}, {"currentVersion": False}, [], None, {"currentVersion": "NaN"}])
def test_invalid_native_information_fails_inside_the_real_recorded_request(body):
    async def run():
        async with harness(reply=Reply(body)) as (service, _, recorder, _, _, _, _):
            result = await service.run("hosting")
            assert result.status == "failed" and result.error_class == ErrorClass.INVALID_RESPONSE
            assert recorder.steps[-1].classification == ErrorClass.INVALID_RESPONSE
            assert result.http_status == 200 and result.network_phases.status == "complete"
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize(
    "stage", ["registration-queue", "registration-headers", "target-headers", "target-body"]
)
def test_one_deadline_includes_registration_and_target_and_retains_only_actual_native_facts(
    monkeypatch, stage
):
    monkeypatch.setattr(ServerInformationProbeService, "PROBE_TIMEOUT_SECONDS", 0.03)

    async def stall(_):
        await asyncio.Event().wait()

    class StalledBody(httpx.AsyncByteStream):
        def __init__(self, trace):
            self.trace = trace

        async def __aiter__(self):
            await event(self.trace, "http11.receive_response_body.started")
            yield b'{"currentVersion":'
            await asyncio.Event().wait()

        async def aclose(self):
            await event(self.trace, "http11.response_closed.started")
            await event(self.trace, "http11.response_closed.complete")

    async def run():
        gate = asyncio.Semaphore(1)
        if stage == "registration-queue":
            await gate.acquire()
        registered = stall if stage == "registration-headers" else None
        reply = stall if stage == "target-headers" else None
        if stage == "target-body":

            def reply(request):
                return httpx.Response(200, stream=StalledBody(request.extensions.get("trace")))

        async with harness(registered=registered, reply=reply, gate=gate) as (
            service,
            peer,
            recorder,
            factories,
            written,
            _,
            _,
        ):
            if stage.startswith("registration"):
                with pytest.raises(OperationsError) as caught:
                    await service.run("hosting")
                assert (caught.value.status, caught.value.code) == (503, "SERVER_PROBE_ADMISSION_TIMEOUT")
                assert factories == [] and written == []
                assert all(request.url.host == "portal.example" for request in peer.requests)
                expected = ErrorClass.TIMEOUT if stage.endswith("queue") else ErrorClass.NETWORK
                assert recorder.steps[-1].classification == expected
            else:
                result = await service.run("hosting")
                assert result.status == "failed" and result.error_class == ErrorClass.NETWORK
                assert result.http_status == (200 if stage == "target-body" else None)
                assert recorder.steps[-1].classification == result.error_class
                assert result.network_phases.error_class == ErrorClass.NETWORK
                assert "transport_failed" in result.network_phases.issues
                assert len(written) == 1
            assert gate.locked() == (stage == "registration-queue")
        if stage == "registration-queue":
            gate.release()

    asyncio.run(run())


@pytest.mark.parametrize("tls", [False, True])
def test_actual_target_transport_exception_preserves_native_tls_or_network_classification(tls):
    async def reply(request):
        error = httpx.ConnectError(PRIVATE, request=request)
        if tls:
            raise error from ssl.SSLError(PRIVATE)
        raise error

    async def run():
        async with harness(reply=reply) as (service, _, recorder, _, _, _, _):
            result = await service.run("hosting")
            expected = ErrorClass.TLS if tls else ErrorClass.NETWORK
            assert result.error_class == recorder.steps[-1].classification == expected
            assert result.http_status is None and result.network_phases.error_class == expected
            assert "transport_failed" in result.network_phases.issues
            assert_safe(result)

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["registration", "target"])
def test_caller_cancellation_propagates_and_releases_shared_admission_without_saving(stage):
    async def run():
        started = asyncio.Event()

        async def stall(_):
            started.set()
            await asyncio.Event().wait()

        async with harness(
            registered=stall if stage == "registration" else None,
            reply=stall if stage == "target" else None,
        ) as (service, _, recorder, _, written, _, gate):
            pending = asyncio.create_task(service.run("hosting"))
            await started.wait()
            pending.cancel()
            with pytest.raises(asyncio.CancelledError):
                await pending
            assert recorder.steps[-1].classification == ErrorClass.CANCELLED
            assert written == [] and not gate.locked()

    asyncio.run(run())


@pytest.mark.parametrize("stage", ["registration", "target"])
def test_real_session_ending_during_exchange_withholds_result_and_storage(stage):
    async def run():
        session = Session()

        def end(_):
            session.sign_out()
            return Reply(INFO) if stage == "target" else {"servers": [REGISTRATION]}

        async with harness(
            session=session,
            registered=end if stage == "registration" else None,
            reply=end if stage == "target" else None,
        ) as (service, peer, _, _, written, _, gate):
            with pytest.raises(PortalAuthenticationError):
                await service.run("hosting")
            assert len(peer.requests) == (2 if stage == "registration" else 3)
            assert written == [] and not gate.locked()

    asyncio.run(run())


def test_registration_only_resolution_preserves_native_observations_without_a_token_exchange():
    async def run():
        async with harness() as (service, peer, recorder, factories, _, _, _):
            observations = []
            target = await service._resolver_factory(recorder).resolve_target("hosting", observations)
            assert target == CONFIGURED and len(peer.requests) == len(observations) == 2
            assert all(item.health == "unknown" and item.failure is None for item in observations)
            assert [item.source for item in observations] == [step.span.endpoint for step in recorder.steps]
            assert factories == []

    asyncio.run(run())
