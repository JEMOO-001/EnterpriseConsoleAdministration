"""Strict native field projection and original-client source/session admission fences."""

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from urllib.parse import parse_qs

import httpx
import pytest

from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.monitoring.logs.log_settings import NativeLogSettingsService, project_settings
from app.monitoring.logs.log_settings_models import LogSettingsSnapshot
from app.monitoring.service import MonitoringService
from app.operations.catalog import ErrorClass, classify_operation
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

PRIVATE = "PRIVATE_LOG_SETTINGS_PATH_ID_PAYLOAD_SENTINEL"
STAMP = datetime(2026, 10, 10, tzinfo=UTC)


class SettingsPeer:
    def __init__(self):
        self.contacts = []
        self.organization, self.registration = PRIVATE + "-org", PRIVATE + "-registration"
        self.body = {
            "settings": {
                "logLevel": "WARNING",
                "maxLogFileAge": 0,
                "maxErrorReportsCount": 0,
                "logDir": PRIVATE,
            }
        }
        self.settings_response = None
        self.on_settings = lambda: None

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
            assert request.url.path.endswith("/logs/settings")
            self.on_settings()
            if self.settings_response is not None:
                return self.settings_response
            body = self.body
        return httpx.Response(200, json=body)


@asynccontextmanager
async def runtime(*, gate=None, recorder_type=Recorder):
    peer, session = SettingsPeer(), Session()
    gate = gate or asyncio.Semaphore(1)
    recorder = recorder_type(gate)
    current = [TargetRegistry([CONFIGURED])]

    async def native_trace(*args):
        return None

    async with httpx.AsyncClient(transport=httpx.MockTransport(peer), cookies={"upstream": PRIVATE}) as http:
        client = InventoryClient(
            http,
            PORTAL,
            session.lease,
            REFERER,
            gate,
            recorder,
            wall_clock=lambda: NOW,
            transport_trace=native_trace,
        )
        service = MonitoringService(
            client, current[0], session.lease.confirm, "alice", current_registry=lambda: current[0]
        )
        yield peer, session, service, current, recorder, gate, native_trace


@pytest.mark.parametrize("level", ["OFF", "SEVERE", "WARNING", "INFO", "FINE", "VERBOSE", "DEBUG"])
def test_recognized_native_levels_and_zero_are_reported_without_defaults_or_private_fields(level):
    result = LogSettingsSnapshot(source="hosting", checked_at=STAMP)
    project_settings(
        {"logLevel": level, "maxLogFileAge": 0, "maxErrorReportsCount": 0, "logDir": PRIVATE}, result
    )
    assert result.outcome == "read" and result.log_level.value == level
    assert result.max_log_file_age_days.value == result.max_error_reports_count.value == 0
    assert result.max_log_file_age_days.state == result.max_error_reports_count.state == "reported"
    assert PRIVATE not in result.model_dump_json()


@pytest.mark.parametrize("value", [None, True, False, -1, 2_147_483_648, 1.0, "0", "999", {}, [], PRIVATE])
@pytest.mark.parametrize(
    "key,field",
    [("maxLogFileAge", "max_log_file_age_days"), ("maxErrorReportsCount", "max_error_reports_count")],
)
def test_present_invalid_native_integer_fields_remain_unknown(value, key, field):
    result = LogSettingsSnapshot(source="hosting", checked_at=STAMP)
    project_settings({key: value}, result)
    assert getattr(result, field).state == "invalid" and getattr(result, field).value is None
    assert result.log_level.state == "missing"
    assert PRIVATE not in result.model_dump_json()


@pytest.mark.parametrize("value", [None, "warning", " WARNING ", PRIVATE, 1, True, [], {}])
def test_invalid_level_cannot_echo_or_normalize_unverified_native_text(value):
    result = LogSettingsSnapshot(source="hosting", checked_at=STAMP)
    project_settings({"logLevel": value}, result)
    assert result.log_level.state == "invalid" and result.log_level.value is None
    assert result.max_log_file_age_days.state == result.max_error_reports_count.state == "missing"
    assert PRIVATE not in result.model_dump_json()


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_original_client_fixed_native_paths_credentials_observers_cookie_suppression_and_final_reads(source):
    async def run():
        async with runtime() as (peer, session, service, _, recorder, _, native_trace):
            result = await service.log_settings(source)
            assert result.source == source and result.outcome == "read" and session.live
            assert result.max_log_file_age_days.value == 0 and result.log_level.value == "WARNING"
            assert all(item.health == "unknown" for item in result.observations)
            if source == "Portal":
                assert result.max_error_reports_count.state == "not_applicable"
                assert [request.url.path for request in peer.contacts] == [
                    "/portal/sharing/rest/portals/self",
                    "/portal/portaladmin/logs/settings",
                    "/portal/sharing/rest/portals/self",
                ]
            else:
                assert result.max_error_reports_count.value == 0
                assert len(peer.contacts) == 6 and len([r for r in peer.contacts if r.method == "POST"]) == 1
                assert peer.contacts[-1].url.path.endswith("/servers")
            assert len(recorder.steps) == len(peer.contacts)
            for request in peer.contacts:
                assert not request.headers.get("Cookie")
                assert request.extensions["trace"] is native_trace
                if request.method == "GET":
                    assert dict(request.url.params) == {"f": "json"}
                    expected = PORTAL_TOKEN if request.url.host == "portal.example" else SERVER_TOKEN
                    assert request.headers["X-Esri-Authorization"] == "Bearer " + expected
            public = result.model_dump_json()
            assert all(
                secret not in public
                for secret in (
                    PRIVATE,
                    PORTAL_TOKEN,
                    SERVER_TOKEN,
                    CONFIGURED.public_url,
                    CONFIGURED.admin_url,
                )
            )

    asyncio.run(run())


@pytest.mark.parametrize(
    "source", ["Console", "IIS:" + "a" * 40, "unconfigured", "https://attacker.test", ""]
)
def test_unsupported_source_is_rejected_before_even_session_or_registry_access(source):
    async def run():
        def forbidden():
            raise AssertionError("Unsupported sources must not access credentials or current configuration.")

        async with runtime() as (peer, _, service, _, _, _, _):
            service._confirm = service._current_registry = forbidden
            with pytest.raises(ValueError):
                await service.log_settings(source)
            assert peer.contacts == []

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize("body", [{}, {"settings": None}, {"settings": []}, {"settings": PRIVATE}])
def test_malformed_native_settings_are_safe_unavailable_observations_after_final_identity_read(source, body):
    async def run():
        async with runtime() as (peer, session, service, _, recorder, _, _):
            peer.body = body
            result = await service.log_settings(source)
            assert result.outcome == "unavailable" and result.log_level.value is None and session.live
            assert any(row.failure == "INVALID_RESPONSE" for row in result.observations)
            assert recorder.steps[-1].span.endpoint.endswith("/self" if source == "Portal" else "/servers")
            assert PRIVATE not in result.model_dump_json()

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_changed_private_organization_withholds_all_settings_even_at_same_configured_urls(source):
    async def run():
        async with runtime() as (peer, session, service, _, _, _, _):
            peer.on_settings = lambda: setattr(peer, "organization", PRIVATE + "-changed")
            with pytest.raises(OperationsError) as error:
                await service.log_settings(source)
            assert error.value.code == "LOG_SETTINGS_SOURCE_NOT_VERIFIED" and session.live
            assert PRIVATE not in error.value.message
            assert classify_operation(error.value) == ErrorClass.SOURCE_UNVERIFIED

    asyncio.run(run())


def test_changed_private_server_registration_withholds_settings_and_final_recheck_does_not_exchange():
    async def run():
        async with runtime() as (peer, session, service, _, _, _, _):
            peer.on_settings = lambda: setattr(peer, "registration", PRIVATE + "-changed")
            with pytest.raises(OperationsError) as error:
                await service.log_settings("hosting")
            assert error.value.code == "LOG_SETTINGS_SOURCE_NOT_VERIFIED" and session.live
            assert len([request for request in peer.contacts if request.method == "POST"]) == 1

    asyncio.run(run())


def test_shared_admission_retarget_refuses_stale_contact_and_classifies_original_native_span():
    async def run():
        gate, reached = asyncio.Semaphore(1), asyncio.Event()

        class WaitingRecorder(Recorder):
            @asynccontextmanager
            async def request(self, method, endpoint, target=None):
                async with super().request(method, endpoint, target) as span:
                    reached.set()
                    yield span

        await gate.acquire()
        async with runtime(gate=gate, recorder_type=WaitingRecorder) as (
            peer,
            session,
            service,
            current,
            recorder,
            _,
            _,
        ):
            task = asyncio.create_task(service.log_settings("hosting"))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                current[0] = TargetRegistry(
                    [
                        InventoryTarget(
                            **{**CONFIGURED.model_dump(), "admin_url": "https://gis.example/replaced/admin"}
                        )
                    ]
                )
                gate.release()
                with pytest.raises(OperationsError) as error:
                    await task
                assert error.value.code == "LOG_SETTINGS_SOURCE_NOT_VERIFIED" and session.live
                assert peer.contacts == [] and len(recorder.steps) == 1
                assert recorder.steps[0].classified == ErrorClass.SOURCE_UNVERIFIED
                assert not recorder.steps[0].span.exchange_started
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


def test_server_settings_admission_retarget_after_scoped_exchange_sends_no_stale_server_credential():
    async def run():
        reached = asyncio.Event()

        class SettingsAdmissionRecorder(Recorder):
            @asynccontextmanager
            async def request(self, method, endpoint, target=None):
                async with super().request(method, endpoint, target) as span:
                    if endpoint == "serveradmin/logs/settings":
                        await self._gate.acquire()
                        reached.set()
                    yield span

        async with runtime(recorder_type=SettingsAdmissionRecorder) as (
            peer,
            session,
            service,
            current,
            recorder,
            gate,
            _,
        ):
            task = asyncio.create_task(service.log_settings("hosting"))
            released = False
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                assert len(peer.contacts) == 3
                assert peer.contacts[-1].method == "POST"
                current[0] = TargetRegistry([])
                gate.release()
                released = True
                with pytest.raises(OperationsError) as error:
                    await task
                assert error.value.code == "LOG_SETTINGS_SOURCE_NOT_VERIFIED" and session.live
                assert len(peer.contacts) == 3 and all(r.url.host == "portal.example" for r in peer.contacts)
                step = recorder.steps[-1]
                assert step.span.endpoint == "serveradmin/logs/settings"
                assert not step.span.exchange_started and step.classified == ErrorClass.SOURCE_UNVERIFIED
            finally:
                if not released and reached.is_set():
                    gate.release()
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize("ending", ["sign_out", "expire"])
def test_settings_read_result_outliving_original_session_is_withheld(source, ending):
    async def run():
        async with runtime() as (peer, session, service, _, _, _, _):
            peer.on_settings = getattr(session, ending)
            with pytest.raises(PortalAuthenticationError):
                await service.log_settings(source)
            assert not session.live

    asyncio.run(run())


def test_total_deadline_includes_initial_shared_admission(monkeypatch):
    monkeypatch.setattr(NativeLogSettingsService, "DEADLINE_SECONDS", 0.01)

    async def run():
        gate = asyncio.Semaphore(1)
        await gate.acquire()
        async with runtime(gate=gate) as (peer, session, service, _, _, _, _):
            try:
                with pytest.raises(OperationsError) as error:
                    await service.log_settings("hosting")
                assert error.value.code == "LOG_SETTINGS_TIMEOUT" and peer.contacts == [] and session.live
                assert classify_operation(error.value) == ErrorClass.TIMEOUT
            finally:
                gate.release()

    asyncio.run(run())
