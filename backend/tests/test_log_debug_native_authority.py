"""Current native administrator evidence against synthetic HTTP with real session fences."""

import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import timedelta

import httpx
import pytest

from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_debug_native_authority import NativeLogDebugAuthorityService
from app.monitoring.logs.log_settings import NativeLogSettingsService
from app.operations.policy import OperationsError
from app.operations.records import Actor
from tests.test_inventory_client import NOW, PORTAL, PORTAL_TOKEN, REFERER, SERVER_TOKEN, Session
from tests.test_log_debug_storage import TestClock
from tests.test_monitoring_log_settings import PRIVATE, SettingsPeer
from tests.test_monitoring_sources import CONFIGURED

ALICE = Actor(PORTAL.base_url, "alice")


class AuthorityPeer(SettingsPeer):
    def __init__(self):
        super().__init__()
        self.body["settings"]["logDir"] = "D:\\ArcGIS\\" + PRIVATE
        self.principal = {
            "username": "alice",
            "disabled": False,
            "role": "org_admin",
            "orgId": self.organization,
        }
        self.owner = PORTAL.base_url
        self.principal_reads = 0
        self.on_principal = lambda: None
        self.on_owner = lambda: None
        self.on_exchange = lambda: None

    async def __call__(self, request):
        if request.url.path == "/portal/sharing/rest/community/self":
            self.contacts.append(request)
            self.principal_reads += 1
            self.on_principal()
            return httpx.Response(200, json=self.principal.copy())
        if request.url.path.endswith("/rest/info"):
            self.contacts.append(request)
            self.on_owner()
            return httpx.Response(200, json={"owningSystemUrl": self.owner})
        response = await super().__call__(request)
        if request.url.path.endswith("generateToken"):
            self.on_exchange()
        return response


@asynccontextmanager
async def runtime(*, peer=None, gate=None, monotonic_clock=None):
    peer, session, clock = peer or AuthorityPeer(), Session(), TestClock()
    current = [TargetRegistry([CONFIGURED])]
    async with httpx.AsyncClient(transport=httpx.MockTransport(peer), cookies={"private": PRIVATE}) as http:
        client = InventoryClient(
            http, PORTAL, session.lease, REFERER, gate or asyncio.Semaphore(1), wall_clock=lambda: NOW
        )
        service = NativeLogDebugAuthorityService(
            client,
            current[0],
            lambda: current[0],
            session.lease.confirm,
            clock=clock.now,
            **({"monotonic_clock": monotonic_clock} if monotonic_clock is not None else {}),
        )
        baseline = NativeLogSettingsService(
            client, current[0], lambda: current[0], session.lease.confirm, clock=clock.now
        )
        yield peer, session, clock, current, service, baseline


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_current_default_administrator_is_bound_to_fresh_baseline_and_separate_native_target(source):
    async def run():
        async with runtime() as (peer, session, _, _, service, baseline):
            capture = await baseline.read_baseline(source)
            admission = await service.admit(ALICE, source)
            admission.confirm(capture)
            assert admission.actor == ALICE
            assert (
                admission.identity == capture.identity
                and peer.principal_reads == (2 if source == "Portal" else 3)
                and session.live
            )
            assert (
                PRIVATE not in repr(admission)
                and PORTAL_TOKEN not in repr(admission)
                and SERVER_TOKEN not in repr(admission)
            )
            if source == "Portal":
                assert admission.server_admin is None and admission.server_token is None
            else:
                assert (
                    admission.server_admin == CONFIGURED.admin
                    and admission.server_token.get_secret_value() == SERVER_TOKEN
                )
            assert all(not request.url.path.endswith("/edit") for request in peer.contacts)
            for request in peer.contacts:
                assert not request.headers.get("cookie")
                if request.url.path.endswith("/rest/info"):
                    assert "x-esri-authorization" not in request.headers and dict(request.url.params) == {
                        "f": "json"
                    }
            wrong = replace(
                capture, identity=capture.identity.model_copy(update={"identity_digest": "a" * 64})
            )
            with pytest.raises(OperationsError):
                admission.confirm(wrong)

    asyncio.run(run())


@pytest.mark.parametrize(
    "change",
    [
        {"username": "bob"},
        {"username": "Alice"},
        {"disabled": True},
        {"disabled": None},
        {"role": "org_publisher"},
        {"role": "custom-admin"},
        {"orgId": "different-org"},
        {"role": None},
        # Esri reports custom administrative roles as role=org_admin plus their roleId.
        {"roleId": "custom-admin-role"},
        {"roleId": "org_admin"},
        {"roleId": " "},
        {"roleId": 7},
        {"roleId": False},
        {"roleId": ["custom-admin-role"]},
    ],
)
def test_cached_signin_administrator_or_settings_read_does_not_replace_current_native_authority(change):
    async def run():
        async with runtime() as (peer, session, _, _, service, baseline):
            assert session.record.identity.role == "org_admin"
            assert (await baseline.read_baseline("Portal")).baseline.level == "WARNING"
            peer.principal.update(change)
            with pytest.raises(OperationsError) as error:
                await service.admit(ALICE, "Portal")
            assert error.value.code == "LOG_DEBUG_NATIVE_AUTHORITY_UNVERIFIED" and PRIVATE not in str(
                error.value
            )
            assert session.live and all(not request.url.path.endswith("/edit") for request in peer.contacts)

    asyncio.run(run())


@pytest.mark.parametrize("role_id", [None, ""])
@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_null_or_empty_role_id_remains_the_default_administrator_role(source, role_id):
    async def run():
        async with runtime() as (peer, session, _, _, service, baseline):
            peer.principal["roleId"] = role_id
            capture = await baseline.read_baseline(source)
            (await service.admit(ALICE, source)).confirm(capture)
            assert session.live

    asyncio.run(run())


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_role_revoked_at_final_read_withholds_authority_and_server_exchange(source):
    async def run():
        async with runtime() as (peer, _, _, _, service, _):

            def revoked():
                if peer.principal_reads == 2:
                    peer.principal["role"] = "org_user"

            peer.on_principal = revoked
            with pytest.raises(OperationsError):
                await service.admit(ALICE, source)
            assert all(not request.url.path.endswith("generateToken") for request in peer.contacts)

    asyncio.run(run())


@pytest.mark.parametrize(
    "owner",
    [
        None,
        "",
        PRIVATE,
        "http://portal.example/portal",
        "https://other.example/portal",
        "https://portal.example/other",
        "https://portal.example/portal?token=private",
    ],
)
def test_registration_alone_does_not_authorize_a_server_reporting_other_or_unknown_owner(owner):
    async def run():
        async with runtime() as (peer, session, _, _, service, _):
            peer.owner = owner
            with pytest.raises(OperationsError) as error:
                await service.admit(ALICE, "hosting")
            assert PRIVATE not in str(error.value) and session.live
            assert all(not request.url.path.endswith("generateToken") for request in peer.contacts)

    asyncio.run(run())


@pytest.mark.parametrize("drift", ["registration", "configuration", "organization"])
def test_late_source_drift_withholds_native_authority(drift):
    async def run():
        async with runtime() as (peer, _, _, current, service, _):

            def changed():
                if drift == "registration":
                    peer.registration += "-changed"
                elif drift == "configuration":
                    current[0] = TargetRegistry([])
                else:
                    peer.organization += "-changed"

            peer.on_owner = changed
            with pytest.raises(OperationsError):
                await service.admit(ALICE, "hosting")
            assert all(not request.url.path.endswith("generateToken") for request in peer.contacts)

    asyncio.run(run())


@pytest.mark.parametrize(
    "drift",
    ["role", "role_id", "disabled", "username", "registration", "configuration", "organization", "owner"],
)
def test_native_drift_during_token_exchange_withholds_server_admission(drift):
    async def run():
        async with runtime() as (peer, _, _, current, service, _):

            def changed():
                if drift == "role":
                    peer.principal["role"] = "org_user"
                elif drift == "role_id":
                    peer.principal["roleId"] = "custom-admin-role"
                elif drift == "disabled":
                    peer.principal["disabled"] = True
                elif drift == "username":
                    peer.principal["username"] = "bob"
                elif drift == "registration":
                    peer.registration += "-changed"
                elif drift == "configuration":
                    current[0] = TargetRegistry([])
                elif drift == "organization":
                    peer.organization += "-changed"
                else:
                    peer.owner = "https://other.example/portal"

            peer.on_exchange = changed
            with pytest.raises(OperationsError) as error:
                await service.admit(ALICE, "hosting")
            assert error.value.code == "LOG_DEBUG_NATIVE_AUTHORITY_UNVERIFIED"
            assert any(request.url.path.endswith("generateToken") for request in peer.contacts)
            assert all(not request.url.path.endswith("/edit") for request in peer.contacts)

    asyncio.run(run())


def test_slow_post_exchange_checks_cannot_return_a_stale_server_token_admission():
    async def run():
        ticks = [100.0]
        async with runtime(monotonic_clock=lambda: ticks[0]) as (peer, _, _, _, service, _):

            def delayed():
                ticks[0] += service.ADMISSION_SECONDS

            peer.on_exchange = delayed
            with pytest.raises(OperationsError):
                await service.admit(ALICE, "hosting")
            assert peer.principal_reads == 3
            assert all(not request.url.path.endswith("/edit") for request in peer.contacts)

    asyncio.run(run())


def test_backward_wall_adjustment_does_not_extend_or_revive_monotonic_admission():
    async def run():
        ticks = [100.0]
        async with runtime(monotonic_clock=lambda: ticks[0]) as (_, _, clock, _, service, baseline):
            capture = await baseline.read_baseline("Portal")
            admission = await service.admit(ALICE, "Portal")
            ticks[0] += 14
            clock.at = admission.checked_at + timedelta(seconds=10)
            admission.confirm(capture)
            ticks[0] += 1
            clock.at = admission.checked_at + timedelta(seconds=9)
            with pytest.raises(OperationsError):
                admission.confirm(capture)
            clock.at = admission.checked_at
            with pytest.raises(OperationsError):
                admission.confirm(capture)

    asyncio.run(run())


def test_admission_observed_expired_by_wall_clock_cannot_be_revived_by_adjusting_it_back():
    async def run():
        ticks = [100.0]
        async with runtime(monotonic_clock=lambda: ticks[0]) as (_, _, clock, _, service, baseline):
            capture = await baseline.read_baseline("Portal")
            admission = await service.admit(ALICE, "Portal")
            ticks[0] += 10
            clock.at = admission.checked_at + timedelta(seconds=15)
            with pytest.raises(OperationsError):
                admission.confirm(capture)
            clock.at = admission.checked_at + timedelta(seconds=10)
            with pytest.raises(OperationsError):
                admission.confirm(capture)

    asyncio.run(run())


def test_admission_expires_refuses_backward_clock_and_retains_original_session():
    async def run():
        async with runtime() as (_, session, clock, _, service, baseline):
            capture = await baseline.read_baseline("Portal")
            admission = await service.admit(ALICE, "Portal")
            clock.at += timedelta(seconds=14)
            admission.confirm(capture)
            clock.at += timedelta(seconds=1)
            with pytest.raises(OperationsError):
                admission.confirm(capture)
            clock.at = admission.checked_at - timedelta(seconds=1)
            with pytest.raises(OperationsError):
                admission.confirm(capture)
            clock.at = admission.checked_at
            session.sign_out()
            with pytest.raises(PortalAuthenticationError):
                admission.confirm(capture)

    asyncio.run(run())


def test_signout_while_waiting_for_http_admission_contacts_no_native_endpoint():
    async def run():
        gate = asyncio.Semaphore(0)
        async with runtime(gate=gate) as (peer, session, _, _, service, _):
            started = asyncio.Event()
            original = service._confirm

            def announced():
                started.set()
                original()

            service._confirm = announced
            task = asyncio.create_task(service.admit(ALICE, "Portal"))
            try:
                async with asyncio.timeout(5):
                    await started.wait()
                session.sign_out()
                gate.release()
                with pytest.raises(PortalAuthenticationError):
                    await task
                assert peer.contacts == []
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
