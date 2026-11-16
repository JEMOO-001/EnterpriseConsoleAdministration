"""Separate restore-only identity against synthetic configuration/native peers, never real secrets."""

import asyncio
from datetime import timedelta
from urllib.parse import parse_qs

import httpx
import pytest
from pydantic import SecretStr

from app.clients.sharing import PortalAuthenticationError
from app.inventory.client import InventoryClient
from app.inventory.registry import TargetRegistry
from app.monitoring.logs.log_debug_native_authority import NativeLogDebugAuthorityService
from app.monitoring.logs.log_debug_recovery_identity import BackendLogDebugRecoveryIdentity
from app.monitoring.logs.log_settings import NativeLogSettingsService
from app.operations.policy import OperationsError
from tests.test_inventory_client import NOW, PORTAL, PORTAL_TOKEN, REFERER, Session, issued
from tests.test_log_debug_native_authority import AuthorityPeer
from tests.test_log_debug_recovery_models import CONFIGURATION, RECOVERY_TOKEN, settings
from tests.test_log_debug_storage import TestClock
from tests.test_monitoring_log_settings import PRIVATE
from tests.test_monitoring_sources import CONFIGURED


class RecoveryPeer(AuthorityPeer):
    async def __call__(self, request):
        if request.url.path.endswith("generateToken"):
            self.contacts.append(request)
            assert request.method == "POST" and not request.url.params
            assert parse_qs(request.content.decode()) == {
                "f": ["json"],
                "token": [RECOVERY_TOKEN],
                "serverUrl": [CONFIGURED.public_url],
            }
            return httpx.Response(200, json=issued())
        return await super().__call__(request)


def identity(*, configuration=None):
    clock, ticks = TestClock(), [100.0]
    current = [configuration or settings()]
    policy = BackendLogDebugRecoveryIdentity(
        current[0], lambda: current[0], clock=clock, monotonic_clock=lambda: ticks[0]
    )
    return policy, current, clock, ticks


def test_unconfigured_recovery_refuses_even_when_new_actions_and_collector_are_enabled():
    configuration = settings(
        log_debug_recovery=None,
        log_debug_enabled=True,
        log_debug_grants=[{"portal_url": PORTAL.base_url, "username": "alice", "source": "Portal"}],
        collector_username="alice",
        collector_token=PORTAL_TOKEN,
        collector_token_expires_at=CONFIGURATION["expires_at"],
    )
    policy, _, clock, _ = identity(configuration=configuration)
    with pytest.raises(OperationsError) as error:
        policy.credential("Portal", clock.now())
    assert error.value.code == "LOG_DEBUG_RECOVERY_UNAVAILABLE"


@pytest.mark.parametrize("source", ["unknown", "Console", "IIS:private", "https://other.example/portal"])
def test_unknown_or_unconfigured_sources_supply_no_recovery_credential(source):
    policy, _, clock, _ = identity()
    with pytest.raises(OperationsError):
        policy.credential(source, clock.now())


def test_interactive_credential_overlap_and_insufficient_window_are_refused_without_echo():
    policy, _, clock, _ = identity()
    for deadline, token in (
        (clock.now(), SecretStr(RECOVERY_TOKEN)),
        (CONFIGURATION["expires_at"] - timedelta(seconds=120), SecretStr(PORTAL_TOKEN)),
        (clock.now().replace(tzinfo=None), None),
        (None, None),
    ):
        with pytest.raises(OperationsError) as error:
            policy.credential("Portal", deadline, interactive_token=token)
        assert RECOVERY_TOKEN not in str(error.value) and PORTAL_TOKEN not in str(error.value)


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_new_action_disable_or_grant_removal_keeps_separately_authorized_recovery(source):
    configuration = settings(
        log_debug_enabled=True,
        log_debug_grants=[{"portal_url": PORTAL.base_url, "username": "alice", "source": source}],
    )
    policy, current, clock, _ = identity(configuration=configuration)
    actor, credential = policy.credential(
        source, clock.now() + timedelta(minutes=15), interactive_token=SecretStr(PORTAL_TOKEN)
    )
    current[0] = settings(log_debug_enabled=False, log_debug_grants=[])
    credential.confirm()
    assert actor.username == CONFIGURATION["username"] and actor.username != "alice"
    assert credential.token().get_secret_value() == RECOVERY_TOKEN
    assert RECOVERY_TOKEN not in repr(credential)


@pytest.mark.parametrize(
    "drift", ["remove", "token", "username", "expiry", "scope", "portal", "public", "admin", "source_removed"]
)
def test_configuration_or_selected_target_drift_irreversibly_invalidates_admitted_recovery(drift):
    policy, current, clock, _ = identity()
    _, credential = policy.credential("hosting", clock.now())
    changed = {**CONFIGURATION}
    if drift in ("token", "username"):
        changed[drift] += "-changed"
    elif drift == "expiry":
        changed["expires_at"] += timedelta(hours=1)
    elif drift == "scope":
        changed["sources"] = ["hosting"]
    if drift == "remove":
        current[0] = settings(log_debug_recovery=None)
    elif drift == "portal":
        current[0] = settings(portal_url="https://other.example/portal")
    elif drift in ("public", "admin"):
        target = CONFIGURED.model_copy(update={f"{drift}_url": f"https://other.example/{drift}"})
        current[0] = settings(inventory_targets=[target])
    elif drift == "source_removed":
        current[0] = settings(
            log_debug_recovery={**CONFIGURATION, "sources": ["Portal"]}, inventory_targets=[]
        )
    else:
        current[0] = settings(log_debug_recovery=changed)
    with pytest.raises(OperationsError):
        credential.confirm()
    current[0] = settings()
    with pytest.raises(PortalAuthenticationError):
        credential.token()


def test_expiry_is_monotonic_and_cannot_be_revived_after_a_wall_clock_change():
    policy, _, clock, ticks = identity()
    _, credential = policy.credential("Portal", clock.now())
    remaining = (CONFIGURATION["expires_at"] - clock.now()).total_seconds() - 30
    ticks[0] += remaining - 1
    credential.confirm()
    ticks[0] += 1
    with pytest.raises(PortalAuthenticationError):
        credential.confirm()
    clock.at -= timedelta(minutes=1)
    with pytest.raises(PortalAuthenticationError):
        credential.token()


@pytest.mark.parametrize("field", ["portal_token", "collector_token"])
def test_current_credential_overlap_revokes_an_already_admitted_recovery(field):
    policy, current, clock, _ = identity()
    _, credential = policy.credential("Portal", clock.now())
    # A current configuration fence must also hold if an in-process configuration
    # reference is changed without re-running initial Settings validation.
    current[0] = current[0].model_copy(update={field: SecretStr(RECOVERY_TOKEN)})
    with pytest.raises(OperationsError):
        credential.confirm()
    current[0] = settings()
    with pytest.raises(PortalAuthenticationError):
        credential.token()


def test_unrelated_unicode_interactive_and_current_cli_values_have_safe_separation_checks():
    policy, current, clock, _ = identity()
    _, credential = policy.credential(
        "Portal", clock.now(), interactive_token=SecretStr("unrelated-اختبار-synthetic")
    )
    current[0] = current[0].model_copy(update={"portal_token": SecretStr("another-اختبار-synthetic")})
    assert credential.token().get_secret_value() == RECOVERY_TOKEN


@pytest.mark.parametrize("ending", ["wall_expired", "wall_backwards", "monotonic_backwards", "reject"])
def test_rejected_expired_or_changed_clock_credential_stays_inactive(ending):
    policy, _, clock, ticks = identity()
    _, credential = policy.credential("Portal", clock.now())
    if ending == "wall_expired":
        clock.at = CONFIGURATION["expires_at"] - timedelta(seconds=30)
    elif ending == "wall_backwards":
        clock.at -= timedelta(seconds=1)
    elif ending == "monotonic_backwards":
        ticks[0] -= 1
    else:
        credential.reject()
    with pytest.raises(PortalAuthenticationError):
        credential.confirm()
    clock.at, ticks[0] = TestClock().now(), 100.0
    with pytest.raises(PortalAuthenticationError):
        credential.confirm()


@pytest.mark.parametrize("source", ["Portal", "hosting"])
def test_native_admission_uses_separate_recovery_principal_after_browser_signout(source):
    async def run():
        policy, current, clock, ticks = identity()
        actor, credential = policy.credential(
            source, clock.now() + timedelta(minutes=15), interactive_token=SecretStr(PORTAL_TOKEN)
        )
        browser = Session()
        browser.sign_out()
        peer = RecoveryPeer()
        peer.principal["username"] = actor.username
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(peer), cookies={"private": PRIVATE}
        ) as http:
            client = InventoryClient(
                http, PORTAL, credential, REFERER, asyncio.Semaphore(1), wall_clock=lambda: NOW
            )
            registry = TargetRegistry(current[0].inventory_targets)
            capture = await NativeLogSettingsService(
                client,
                registry,
                lambda: TargetRegistry(current[0].inventory_targets),
                credential.confirm,
                clock=clock.now,
            ).read_baseline(source)
            native = NativeLogDebugAuthorityService(
                client,
                registry,
                lambda: TargetRegistry(current[0].inventory_targets),
                credential.confirm,
                clock=clock.now,
                monotonic_clock=lambda: ticks[0],
            )
            admission = await native.admit(actor, source)
            admission.confirm(capture)
            assert not browser.live and actor.username != browser.record.identity.username
            assert all(
                PORTAL_TOKEN not in str(request.url) and PORTAL_TOKEN not in request.content.decode()
                for request in peer.contacts
            )
            assert all(not request.headers.get("cookie") for request in peer.contacts)
            assert all(not request.url.path.endswith("/edit") for request in peer.contacts)
            assert all(
                request.headers.get("x-esri-authorization") == f"Bearer {RECOVERY_TOKEN}"
                for request in peer.contacts
                if request.url.path.endswith("community/self")
            )
            current[0] = settings(log_debug_recovery=None)
            with pytest.raises(OperationsError):
                admission.confirm(capture)

    asyncio.run(run())


def test_native_principal_mismatch_refuses_despite_valid_recovery_setup():
    async def run():
        policy, current, clock, ticks = identity()
        actor, credential = policy.credential("Portal", clock.now())
        peer = AuthorityPeer()  # Reports interactive alice, not configured RecoveryOwner.
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            client = InventoryClient(
                http, PORTAL, credential, REFERER, asyncio.Semaphore(1), wall_clock=lambda: NOW
            )
            service = NativeLogDebugAuthorityService(
                client,
                TargetRegistry(current[0].inventory_targets),
                lambda: TargetRegistry(current[0].inventory_targets),
                credential.confirm,
                clock=clock.now,
                monotonic_clock=lambda: ticks[0],
            )
            with pytest.raises(OperationsError):
                await service.admit(actor, "Portal")
            assert all(not request.url.path.endswith("/edit") for request in peer.contacts)

    asyncio.run(run())


def test_recovery_revocation_while_waiting_for_shared_http_admission_makes_no_native_contact():
    async def run():
        policy, current, clock, _ = identity()
        actor, credential = policy.credential("Portal", clock.now())
        peer, gate, waiting = RecoveryPeer(), asyncio.Semaphore(0), asyncio.Event()
        original = credential.confirm

        def announced():
            original()
            waiting.set()

        async with httpx.AsyncClient(transport=httpx.MockTransport(peer)) as http:
            client = InventoryClient(http, PORTAL, credential, REFERER, gate)
            service = NativeLogDebugAuthorityService(
                client,
                TargetRegistry(current[0].inventory_targets),
                lambda: TargetRegistry(current[0].inventory_targets),
                announced,
                clock=clock.now,
            )
            task = asyncio.create_task(service.admit(actor, "Portal"))
            try:
                async with asyncio.timeout(5):
                    await waiting.wait()
                current[0] = settings(log_debug_recovery=None)
                gate.release()
                with pytest.raises(OperationsError):
                    await task
                assert peer.contacts == []
            finally:
                if not task.done():
                    task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    asyncio.run(run())
