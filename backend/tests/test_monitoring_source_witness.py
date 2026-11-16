"""Real client/readers bind context admission and fence shared-gate retargeting."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs

import httpx
import pytest

from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_projection import opaque_reference
from app.monitoring.models import LogRequest, UsageRequest
from app.monitoring.service import MonitoringService
from app.operations.policy import OperationsError
from tests.test_inventory_client import (
    NOW,
    PORTAL,
    PORTAL_TOKEN,
    REFERER,
    SERVER_TOKEN,
    Recorder,
    Session,
    issued,
)
from tests.test_monitoring_sources import CONFIGURED, REGISTRATION

REPORT_NAME = "synthetic-private-context-report"
RESOURCE = "services/Synthetic/Context.MapServer"


class ContextPeer:
    def __init__(self):
        self.organization, self.registration = "synthetic-private-org", "synthetic-private-registration"
        self.contacts = []

    async def __call__(self, request):
        self.contacts.append(request)
        if request.url.path.endswith("/self"):
            body = {"id": self.organization}
        elif request.url.path.endswith("/servers"):
            body = {"servers": [{**REGISTRATION, "id": self.registration}]}
        elif request.url.path.endswith("generateToken"):
            form = parse_qs(request.content.decode())
            assert form["token"] == [PORTAL_TOKEN] and form["serverUrl"] == [CONFIGURED.public_url]
            body = issued()
        else:
            assert request.url.host == "gis.example"
            assert request.headers["X-Esri-Authorization"] == "Bearer " + SERVER_TOKEN
            definition = {
                "reportname": REPORT_NAME,
                "since": "LAST_DAY",
                "aggregationInterval": 30,
                "queries": [{"resourceURIs": [RESOURCE], "metrics": ["RequestAvgResponseTime"]}],
            }
            if request.url.path.endswith("/usagereports"):
                body = {"metrics": [definition]}
            elif request.url.path.endswith("/data"):
                body = {
                    "report": {
                        "reportname": REPORT_NAME,
                        "time-slices": [int(datetime.now(UTC).timestamp() * 1000)],
                        "report-data": [
                            [
                                {
                                    "resourceURI": RESOURCE,
                                    "metric-type": "RequestAvgResponseTime",
                                    "data": [0.25],
                                }
                            ]
                        ],
                    }
                }
            elif request.url.path.endswith("/logs/query"):
                body = {"logMessages": [], "hasMore": False}
            else:
                assert request.url.path.endswith("/" + REPORT_NAME)
                body = definition
        return httpx.Response(200, json=body)


@asynccontextmanager
async def runtime(*, gate=None, recorder_type=Recorder):
    peer, session = ContextPeer(), Session()
    gate = gate or asyncio.Semaphore(1)
    recorder = recorder_type(gate)
    current = [TargetRegistry([CONFIGURED])]
    async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
        client = InventoryClient(http, PORTAL, session.lease, REFERER, gate, recorder, wall_clock=lambda: NOW)
        service = MonitoringService(
            client, current[0], session.lease.confirm, "alice", current_registry=lambda: current[0]
        )
        yield peer, session, service, current, recorder, gate, client


def selected():
    return UsageRequest(source="hosting", report_ref=opaque_reference(REPORT_NAME, "hosting", "report"))


def log_query():
    now = datetime.now(UTC)
    return LogRequest(source="hosting", from_time=now - timedelta(minutes=2), to_time=now, level="WARNING")


def test_actual_usage_and_log_readers_carry_matching_private_registration_witnesses():
    async def run():
        async with runtime() as (peer, session, service, _, recorder, _, _):
            report, witness = await service.report_with_witness(selected())
            logs, log_witness = await service.logs_with_witness(log_query(), expected_witness=witness)
            await service.revalidate_source(witness)
            assert witness == log_witness and witness.organization_id == peer.organization
            assert witness.registration_id == peer.registration
            assert (witness.public_url, witness.admin_url) == (CONFIGURED.public_url, CONFIGURED.admin_url)
            assert report.series and report.history_source_ref is not None
            assert logs.result.complete and not logs.result.logs and session.live
            assert len(peer.contacts) == len(recorder.steps) == 12
            assert [step.span.endpoint for step in recorder.steps][-2:] == [
                "sharing/rest/portals/self",
                "sharing/rest/portals/{portalId}/servers",
            ]
            public = report.model_dump_json() + logs.model_dump_json() + repr(witness)
            for private in (
                peer.organization,
                peer.registration,
                CONFIGURED.public_url,
                CONFIGURED.admin_url,
                REPORT_NAME,
                RESOURCE,
                PORTAL_TOKEN,
                SERVER_TOKEN,
            ):
                assert private not in public

    asyncio.run(run())


@pytest.mark.parametrize("changed", ["organization", "registration"])
def test_same_endpoint_cohort_replacement_refuses_before_exchange_or_server_log_contact(changed):
    async def run():
        async with runtime() as (peer, session, service, _, _, _, _):
            _, witness = await service.report_with_witness(selected())
            before = len(peer.contacts)
            setattr(peer, changed, "synthetic-replaced-private-cohort")
            with pytest.raises(OperationsError) as refusal:
                await service.logs_with_witness(log_query(), expected_witness=witness)
            assert refusal.value.code == "LOG_CONTEXT_SOURCE_NOT_VERIFIED" and session.live
            assert len(peer.contacts) == before + 2
            assert all(
                item.url.host == "portal.example" and item.method == "GET" for item in peer.contacts[before:]
            )
            assert "synthetic-replaced-private-cohort" not in refusal.value.message

    asyncio.run(run())


def test_registration_only_final_revalidation_refuses_changed_cohort_without_token_exchange():
    async def run():
        async with runtime() as (peer, _, service, _, _, _, _):
            _, witness = await service.report_with_witness(selected())
            peer.registration = "synthetic-final-replacement"
            before = len(peer.contacts)
            with pytest.raises(OperationsError, match="combined result"):
                await service.revalidate_source(witness)
            assert len(peer.contacts) == before + 2
            assert all(item.method == "GET" for item in peer.contacts[before:])

    asyncio.run(run())


def test_registry_retarget_during_shared_admission_withholds_before_any_stale_contact():
    async def run():
        entered = asyncio.Event()

        class WaitingRecorder(Recorder):
            @asynccontextmanager
            async def request(self, *args):
                async with super().request(*args) as span:
                    if self._gate.locked():
                        entered.set()
                    yield span

        async with runtime(recorder_type=WaitingRecorder) as (
            peer,
            session,
            service,
            current,
            recorder,
            gate,
            _,
        ):
            _, witness = await service.report_with_witness(selected())
            before = len(peer.contacts)
            await gate.acquire()
            task = asyncio.create_task(service.logs_with_witness(log_query(), expected_witness=witness))
            await asyncio.wait_for(entered.wait(), 2)
            current[0] = TargetRegistry(
                [
                    CONFIGURED.model_copy(
                        update={
                            "public_url": "https://replacement.test/arcgis",
                            "admin_url": "https://replacement.test/admin",
                        }
                    )
                ]
            )
            gate.release()
            with pytest.raises(OperationsError) as refusal:
                await asyncio.wait_for(task, 2)
            assert refusal.value.code == "LOG_CONTEXT_SOURCE_NOT_VERIFIED" and session.live
            assert len(peer.contacts) == before
            assert (
                recorder.steps[-1].span.http_status is None and not recorder.steps[-1].span.exchange_started
            )

    asyncio.run(run())


def test_guarded_client_preserves_options_actual_observer_and_original_portal_rejection():
    async def run():
        session, calls = Session(), []
        gate = asyncio.Semaphore(1)
        recorder = Recorder(gate)

        async def trace(_name, _info):
            pass

        async def peer(request):
            calls.append(request)
            assert request.extensions["trace"] is trace
            assert request.headers["referer"] == REFERER and not request.headers.get("cookie")
            return httpx.Response(200, json={"error": {"code": 498, "message": "private-refusal"}})

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(peer), cookies={"private": "inherited-cookie"}
        ) as http:
            original = InventoryClient(
                http,
                PORTAL,
                session.lease,
                REFERER,
                gate,
                recorder,
                wall_clock=lambda: NOW,
                transport_trace=trace,
            )
            confirmations = []
            guarded = original.with_confirmation(lambda: confirmations.append(True))
            with pytest.raises(PortalAuthenticationError):
                await guarded.portal_read(("sharing", "rest", "portals", "self"), "sharing/rest/portals/self")
            assert len(calls) == len(recorder.steps) == 1 and confirmations
            assert not session.live and recorder.steps[0].span.arcgis_code == 498

    asyncio.run(run())
