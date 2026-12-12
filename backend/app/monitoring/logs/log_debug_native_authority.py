"""Fresh default-administrator admission, separate from Console grants and settings reads."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from time import monotonic

from pydantic import SecretStr

from app.clients.sharing import SharingError
from app.inventory.client import InventoryClient
from app.inventory.projection import segment
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.inventory.targets import TrustedTarget
from app.monitoring.logs.log_debug_identity import LogDebugInspection, LogDebugSourceSnapshot
from app.monitoring.sources import MonitoringSourceResolver, RegisteredServer
from app.operations.policy import OperationsError
from app.operations.records import Actor


def unverified() -> OperationsError:
    return OperationsError(
        403,
        "LOG_DEBUG_NATIVE_AUTHORITY_UNVERIFIED",
        "This workflow requires a currently verified default Portal administrator on the selected native source.",
    )


@dataclass(frozen=True, repr=False)
class NativeLogDebugAdmission:
    """Private request-local native authority; never serialize it or persist credentials."""

    actor: Actor
    identity: LogDebugSourceSnapshot
    checked_at: datetime
    server_admin: TrustedTarget | None
    server_token: SecretStr | None
    _confirm: Callable[[], None]
    _client: InventoryClient

    def confirm(self, inspection: LogDebugInspection, *, client: InventoryClient | None = None) -> None:
        self._confirm()
        if (
            (client is not None and not self._client.shares_credential(client))
            or inspection.identity != self.identity
            or inspection.baseline.source != self.identity.source
        ):
            raise unverified()


class NativeLogDebugAuthorityService:
    """Initial supported native authority is the current built-in org_admin role.

    A role cached at sign-in, custom role, successful settings read or Console grant
    cannot satisfy this service. Each call rereads current self identity and source
    ownership. The native API still enforces permissions at POST time. Caller confirm
    must retain original session/current Console configuration; recovery needs its own
    separately configured credential and policy. This service enables no write API.
    """

    DEADLINE_SECONDS = 90.0
    ADMISSION_SECONDS = 15

    def __init__(
        self,
        client: InventoryClient,
        registry: TargetRegistry,
        current_registry: Callable[[], TargetRegistry],
        confirm: Callable[[], None],
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        monotonic_clock: Callable[[], float] = monotonic,
    ):
        self._client, self._registry, self._current_registry = client, registry, current_registry
        self._confirm, self._clock = confirm, clock
        self._monotonic = monotonic_clock

    def _guard(self, configured: InventoryTarget | None) -> None:
        self._confirm()
        if configured is not None:
            current = next(
                (item for item in self._current_registry().servers if item.key == configured.key), None
            )
            if current is None or (current.public_url, current.admin_url) != (
                configured.public_url,
                configured.admin_url,
            ):
                raise unverified()
        self._confirm()

    async def admit(self, actor: Actor, source: str) -> NativeLogDebugAdmission:
        self._confirm()
        configured = next((item for item in self._registry.servers if item.key == source), None)
        if actor.portal != self._client.portal_target.base_url or (source != "Portal" and configured is None):
            raise unverified()

        def guard() -> None:
            self._guard(configured)

        client = self._client.with_confirmation(guard)
        admin, token, token_started = None, None, None
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                guard()
                organization = await self._organization(client)
                await self._principal(client, actor, organization)
                if source == "Portal":
                    identity = LogDebugSourceSnapshot.for_portal(client.portal_target, organization)
                else:
                    resolver = MonitoringSourceResolver(client, self._registry)
                    registered = await self._server(client, resolver, source, organization)
                    identity = LogDebugSourceSnapshot.for_server(client.portal_target, registered.witness)
                    admin = registered.target.admin
                await self._principal(client, actor, organization)
                if await self._organization(client) != organization:
                    raise unverified()
                if configured is not None:
                    token_started = self._monotonic()
                    token = await client.exchange(configured.public)
                    final = await self._server(client, resolver, source, organization)
                    if final.witness != registered.witness:
                        raise unverified()
                    await self._principal(client, actor, organization)
                    if await self._organization(client) != organization:
                        raise unverified()
                guard()
                checked = self._clock()
                checked_monotonic = self._monotonic()
        except SharingError:
            raise unverified() from None
        except TimeoutError:
            self._confirm()
            raise OperationsError(
                504,
                "LOG_DEBUG_NATIVE_AUTHORITY_TIMEOUT",
                "Current native authority could not be verified within its time limit.",
            ) from None

        deadline = checked_monotonic + self.ADMISSION_SECONDS
        if token_started is not None:
            # Exchange requires at least 30 seconds of native token lifetime. Count
            # exchange and final validation time within our shorter use window.
            deadline = min(deadline, token_started + self.ADMISSION_SECONDS)
        valid = True

        def current() -> None:
            nonlocal valid
            guard()
            elapsed = (self._clock() - checked).total_seconds()
            now = self._monotonic()
            if (
                not valid
                or elapsed < 0
                or elapsed >= self.ADMISSION_SECONDS
                or now < checked_monotonic
                or now >= deadline
            ):
                valid = False
                raise unverified()

        current()
        return NativeLogDebugAdmission(actor, identity, checked, admin, token, current, self._client)

    async def _server(
        self,
        client: InventoryClient,
        resolver: MonitoringSourceResolver,
        source: str,
        organization: str,
    ) -> RegisteredServer:
        registered = await resolver.resolve_registration(source, [])
        if registered is None or registered.witness.organization_id != organization:
            raise unverified()
        await self._owner(client, registered.target.public)
        final = await resolver.resolve_registration(source, [])
        if final is None or final.witness != registered.witness:
            raise unverified()
        return final

    @staticmethod
    async def _organization(client: InventoryClient) -> str:
        def validate(body: dict) -> None:
            identifier = segment(body.get("id"))
            if identifier is None or not identifier.isprintable():
                raise unverified()

        result = await client.portal_read(
            ("sharing", "rest", "portals", "self"), "sharing/rest/portals/self", validate=validate
        )
        return result.body["id"]

    @staticmethod
    async def _principal(client: InventoryClient, actor: Actor, organization: str) -> None:
        def validate(body: dict) -> None:
            # role org_admin also covers custom administrative roles; Esri identifies those only
            # through roleId, so any present non-empty or malformed roleId is refused.
            if (
                body.get("username") != actor.username
                or body.get("disabled") is not False
                or body.get("role") != "org_admin"
                or body.get("roleId") not in (None, "")
                or body.get("orgId") != organization
            ):
                raise unverified()

        await client.portal_read(
            ("sharing", "rest", "community", "self"), "sharing/rest/community/self", validate=validate
        )

    @staticmethod
    async def _owner(client: InventoryClient, public: TrustedTarget) -> None:
        def validate(body: dict) -> None:
            try:
                owner = TrustedTarget(body.get("owningSystemUrl")).base_url
            except (ValueError, TypeError):
                raise unverified() from None
            if owner != client.portal_target.base_url:
                raise unverified()

        # Ownership metadata takes no Portal credential or Server cookie.
        await client.read(public, ("rest", "info"), "server/rest/info", validate=validate)
