"""Private baseline capture against synthetic peers with real client/session fences."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from urllib.parse import parse_qs

import httpx
import pytest

from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_identity import LogDebugSourceSnapshot
from app.monitoring.logs.log_settings import NativeLogSettingsService
from app.monitoring.sources import ServerAdmissionWitness
from app.operations.policy import OperationsError
from tests.test_inventory_client import NOW, PORTAL, PORTAL_TOKEN, REFERER, SERVER_TOKEN, Recorder, Session
from tests.test_monitoring_log_settings import PRIVATE, STAMP, SettingsPeer
from tests.test_monitoring_sources import CONFIGURED

DIRECTORY = "D:\\ArcGIS\\" + PRIVATE


@asynccontextmanager
async def runtime(*, peer=None, gate=None, recorder_type=Recorder):
    peer, session = peer or SettingsPeer(), Session()
    peer.body["settings"]["logDir"] = DIRECTORY
    gate = gate or asyncio.Semaphore(1)
    recorder = recorder_type(gate)
    current = [TargetRegistry([CONFIGURED])]
    async with httpx.AsyncClient(transport=httpx.MockTransport(peer), cookies={"upstream": PRIVATE}) as http:
        client = InventoryClient(http, PORTAL, session.lease, REFERER, gate, recorder, wall_clock=lambda: NOW)
        service = NativeLogSettingsService(
            client, current[0], lambda: current[0], session.lease.confirm, clock=lambda: STAMP
        )
        yield peer, session, service, current, recorder, gate


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_complete_private_capture_retains_native_settings_but_only_safe_snapshots_serialize(source):
    async def run():
        async with runtime() as (peer, session, service, _, recorder, _):
            peer.body["settings"]["logLevel"] = "OFF"
            inspection = await service.read_baseline(source)
            assert inspection.checked_at == STAMP and inspection.baseline.level == "OFF" and session.live
            assert inspection.baseline.source == inspection.identity.source == source
            assert inspection.baseline.log_dir == DIRECTORY
            assert inspection.baseline.max_log_file_age_days == 0
            assert inspection.baseline.max_error_reports_count == (None if source == "Portal" else 0)
            safe = inspection.baseline.snapshot().model_dump_json() + inspection.identity.model_dump_json()
            assert all(
                value not in safe + repr(inspection)
                for value in (
                    PRIVATE,
                    DIRECTORY,
                    PORTAL_TOKEN,
                    SERVER_TOKEN,
                    CONFIGURED.admin_url,
                    CONFIGURED.public_url,
                )
            )
            assert len(recorder.steps) == len(peer.contacts) == (3 if source == "Portal" else 6)
            assert peer.contacts[-1].url.path.endswith("/self" if source == "Portal" else "/servers")
            assert len([r for r in peer.contacts if r.method == "POST"]) == (0 if source == "Portal" else 1)
            for request in peer.contacts:
                assert not request.headers.get("Cookie")
                if request.method == "GET":
                    expected = PORTAL_TOKEN if request.url.host == "portal.example" else SERVER_TOKEN
                    assert request.headers["X-Esri-Authorization"] == "Bearer " + expected
                    assert dict(request.url.params) == {"f": "json"}
                else:
                    assert request.url.path.endswith("generateToken")
                    assert parse_qs(request.content.decode())["token"] == [PORTAL_TOKEN]
            # Existing public read remains permissive about unreported private directory.
            del peer.body["settings"]["logDir"]
            public = await service.read(source)
            assert public.outcome == "read" and public.log_level.value == "OFF"
            assert PRIVATE not in public.model_dump_json()

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize(
    "changes", [{"logDir": None}, {"logDir": PRIVATE}, {"maxLogFileAge": True}, {"logLevel": PRIVATE}]
)
def test_incomplete_or_invalid_baseline_is_refused_with_fixed_safe_text(source, changes):
    async def run():
        async with runtime() as (peer, session, service, _, _, _):
            peer.body["settings"].update(changes)
            with pytest.raises(OperationsError) as error:
                await service.read_baseline(source)
            assert error.value.code == "LOG_DEBUG_BASELINE_UNAVAILABLE" and session.live
            assert PRIVATE not in error.value.message
            assert all(not request.url.path.endswith("/edit") for request in peer.contacts)

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(403, json={"private": PRIVATE}),
        httpx.Response(200, json={"settings": []}),
        httpx.Response(200, json={"error": {"code": 403, "message": PRIVATE}}),
        httpx.Response(302, headers={"Location": "https://attacker.test/" + PRIVATE}),
    ],
)
def test_unavailable_native_read_never_becomes_a_baseline_or_write_permission(source, response):
    async def run():
        async with runtime() as (peer, session, service, _, _, _):
            peer.settings_response = response
            with pytest.raises(OperationsError) as error:
                await service.read_baseline(source)
            assert error.value.code == "LOG_DEBUG_BASELINE_UNAVAILABLE" and session.live
            assert PRIVATE not in error.value.message
            assert peer.contacts[-1].url.path.endswith("/self" if source == "Portal" else "/servers")
            assert all(request.url.host != "attacker.test" for request in peer.contacts)

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_own_portal_rejection_expires_session_but_server_rejection_only_refuses_baseline(source):
    async def run():
        async with runtime() as (peer, session, service, _, _, _):
            peer.settings_response = httpx.Response(200, json={"error": {"code": 498, "message": PRIVATE}})
            if source == "Portal":
                with pytest.raises(PortalAuthenticationError):
                    await service.read_baseline(source)
                assert not session.live
            else:
                with pytest.raises(OperationsError) as error:
                    await service.read_baseline(source)
                assert error.value.code == "LOG_DEBUG_BASELINE_UNAVAILABLE" and session.live

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_changed_organization_refuses_captured_private_settings_before_return(source):
    async def run():
        async with runtime() as (peer, session, service, _, _, _):
            peer.on_settings = lambda: setattr(peer, "organization", PRIVATE + "-changed")
            with pytest.raises(OperationsError) as error:
                await service.read_baseline(source)
            assert error.value.code == "LOG_SETTINGS_SOURCE_NOT_VERIFIED" and session.live
            assert PRIVATE not in error.value.message

    asyncio.run(run())


def test_changed_registration_refuses_baseline_without_another_token_exchange():
    async def run():
        async with runtime() as (peer, session, service, _, _, _):
            peer.on_settings = lambda: setattr(peer, "registration", PRIVATE + "-changed")
            with pytest.raises(OperationsError) as error:
                await service.read_baseline("hosting")
            assert error.value.code == "LOG_SETTINGS_SOURCE_NOT_VERIFIED" and session.live
            assert len([r for r in peer.contacts if r.method == "POST"]) == 1

    asyncio.run(run())


@pytest.mark.parametrize("ending", ["sign_out", "expire"])
@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_capture_outliving_original_session_is_withheld(source, ending):
    async def run():
        async with runtime() as (peer, session, service, _, _, _):
            peer.on_settings = getattr(session, ending)
            with pytest.raises(PortalAuthenticationError):
                await service.read_baseline(source)
            assert not session.live

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Console", "unconfigured", "", "https://attacker.test"])
def test_unknown_sources_refuse_before_credentials_or_contact(source):
    async def run():
        async with runtime() as (peer, _, service, _, _, _):

            def forbidden():
                raise AssertionError("Unknown source accessed current session/configuration.")

            service._confirm = service._current_registry = forbidden
            with pytest.raises(ValueError):
                await service.read_baseline(source)
            assert peer.contacts == []

    asyncio.run(run())


def test_configuration_removal_after_settings_withholds_private_capture():
    async def run():
        async with runtime() as (peer, session, service, current, _, _):
            peer.on_settings = lambda: current.__setitem__(0, TargetRegistry([]))
            with pytest.raises(OperationsError) as error:
                await service.read_baseline("hosting")
            assert error.value.code == "LOG_SETTINGS_SOURCE_NOT_VERIFIED" and session.live
            assert len(peer.contacts) == 4

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_shared_admission_deadline_returns_no_private_capture_or_native_contact(source, monkeypatch):
    monkeypatch.setattr(NativeLogSettingsService, "DEADLINE_SECONDS", 0.01)

    async def run():
        gate = asyncio.Semaphore(1)
        await gate.acquire()
        async with runtime(gate=gate) as (peer, session, service, _, _, _):
            try:
                with pytest.raises(OperationsError) as error:
                    await service.read_baseline(source)
                assert error.value.code == "LOG_SETTINGS_TIMEOUT" and peer.contacts == [] and session.live
            finally:
                gate.release()

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_deadline_and_cancellation_during_final_identity_do_not_return_captured_settings(source, monkeypatch):
    async def run(cancel):
        reached = asyncio.Event()

        class FinalIdentityPeer(SettingsPeer):
            organizations = 0

            async def __call__(self, request):
                if request.url.path.endswith("/self"):
                    self.organizations += 1
                    if self.organizations == 2:
                        reached.set()
                        await asyncio.Event().wait()
                return await super().__call__(request)

        async with runtime(peer=FinalIdentityPeer()) as (peer, session, service, _, recorder, _):
            service.DEADLINE_SECONDS = 5 if cancel else 0.1
            task = asyncio.create_task(service.read_baseline(source))
            try:
                async with asyncio.timeout(5):
                    await reached.wait()
                assert any(request.url.path.endswith("/logs/settings") for request in peer.contacts)
                if cancel:
                    task.cancel()
                    with pytest.raises(asyncio.CancelledError):
                        await task
                else:
                    with pytest.raises(OperationsError) as error:
                        await task
                    assert error.value.code == "LOG_SETTINGS_TIMEOUT"
                assert session.live and recorder.steps[-1].error is not None
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run(False))
    asyncio.run(run(True))


def test_concurrent_captures_on_one_service_do_not_share_request_private_state():
    async def run():
        second = asyncio.Event()

        class ConcurrentPeer(SettingsPeer):
            captures = 0

            async def __call__(self, request):
                if request.url.path.endswith("/logs/settings"):
                    self.contacts.append(request)
                    ordinal = self.captures
                    self.captures += 1
                    if ordinal == 0:
                        await second.wait()
                    else:
                        second.set()
                    return httpx.Response(
                        200,
                        json={"settings": {**self.body["settings"], "logLevel": ["OFF", "FINE"][ordinal]}},
                    )
                return await super().__call__(request)

        async with runtime(peer=ConcurrentPeer(), gate=asyncio.Semaphore(2)) as (
            _,
            session,
            service,
            _,
            _,
            _,
        ):
            async with asyncio.timeout(5):
                captures = await asyncio.gather(
                    service.read_baseline("Portal"), service.read_baseline("Portal")
                )
            assert {capture.baseline.level for capture in captures} == {"OFF", "FINE"}
            assert captures[0].identity == captures[1].identity and session.live

    asyncio.run(run())


def test_physical_target_key_is_shared_across_aliases_but_identity_tracks_registration_and_public_base():
    witness = ServerAdmissionWitness(
        "hosting", PRIVATE + "-org", PRIVATE + "-registration", CONFIGURED.public_url, CONFIGURED.admin_url
    )
    original = LogDebugSourceSnapshot.for_server(PORTAL, witness)
    alias = LogDebugSourceSnapshot.for_server(
        PORTAL, replace(witness, source="another", public_url="https://gateway.example/another")
    )
    assert original.physical_key == alias.physical_key and original.identity_digest != alias.identity_digest
    canonical = LogDebugSourceSnapshot.for_server(
        TrustedTarget("https://PORTAL.example:443/portal/"), witness
    )
    assert canonical == original
    for changes in (
        {"organization_id": "another-org"},
        {"registration_id": "another-registration"},
        {"public_url": "https://gateway.example/changed"},
    ):
        changed = LogDebugSourceSnapshot.for_server(PORTAL, replace(witness, **changes))
        assert (
            changed.physical_key == original.physical_key
            and changed.identity_digest != original.identity_digest
        )
    for changed in (
        LogDebugSourceSnapshot.for_server(
            PORTAL, replace(witness, admin_url="https://gis.example/other/admin")
        ),
        LogDebugSourceSnapshot.for_server(TrustedTarget("https://another.example/portal"), witness),
        LogDebugSourceSnapshot.for_portal(PORTAL, witness.organization_id),
    ):
        assert (
            changed.physical_key != original.physical_key
            and changed.identity_digest != original.identity_digest
        )
    assert PRIVATE not in original.model_dump_json() + alias.model_dump_json()


def test_portal_physical_key_stays_occupied_if_organization_changes():
    original = LogDebugSourceSnapshot.for_portal(PORTAL, "original-org")
    changed = LogDebugSourceSnapshot.for_portal(PORTAL, "changed-org")
    assert (
        original.physical_key == changed.physical_key and original.identity_digest != changed.identity_digest
    )
