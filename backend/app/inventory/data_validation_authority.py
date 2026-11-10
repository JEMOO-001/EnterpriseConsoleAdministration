"""Console grants plus fresh native default-administrator admission for Data Store validation.

Composed from the shared client reads and token exchange; logging admission is not reused and
no recovery credential is involved. Each admission rereads Portal organization and principal,
scans the whole bounded federation listing for one unambiguous registration of the configured
Server, checks ownership, exchanges a Server-scoped token and, for machine validation, verifies
one current managed registration at the configured path. The witness is current evidence, not an
atomic forever guarantee. Raw items, info and connection strings never leave the validators.
"""

import asyncio
import json
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256

from pydantic import SecretStr

from app.clients.sharing import SharingError
from app.core.clock import Clock
from app.inventory.client import InventoryClient
from app.inventory.data_validation_models import (
    KIND_LABELS,
    ConfiguredDataStoreMachine,
    ConfiguredDataValidationGrant,
    DataValidationMachineOption,
    DataValidationOptions,
    DataValidationServerOption,
)
from app.inventory.projection import segment
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError
from app.operations.records import Actor

MAX_REGISTRATIONS = 100
MAX_ITEMS = 256


def digest(value: dict) -> str:
    """Unambiguous canonical JSON digest; never string concatenation."""
    text = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return sha256(text.encode("utf-8")).hexdigest()


def physical_ref(portal: TrustedTarget, configured: InventoryTarget) -> str:
    """Configured endpoint identity for exclusion and spacing. Aliases or re-registrations of one
    administrative site collide. It does not prove that distinct DNS names reach distinct hosts."""
    site = configured.admin_site or configured.admin
    return digest({"v": 1, "portal": portal.base_url, "admin": site.base_url})


def disabled() -> OperationsError:
    return OperationsError(403, "DATA_VALIDATION_DISABLED", "Data Store validation is disabled.")


def not_authorized() -> OperationsError:
    return OperationsError(
        403,
        "DATA_VALIDATION_NOT_AUTHORIZED",
        "The verified operator has no Console grant for this Data Store validation.",
    )


def configuration_changed() -> OperationsError:
    return OperationsError(
        409, "DATA_VALIDATION_CONFIGURATION_CHANGED", "The configured Data Store validation scope changed."
    )


def unverified() -> OperationsError:
    return OperationsError(
        403,
        "DATA_VALIDATION_NATIVE_AUTHORITY_UNVERIFIED",
        "This validation requires a currently verified default Portal administrator and one "
        "unambiguous current registration of the configured Server.",
    )


def selection_unverified() -> OperationsError:
    return OperationsError(
        409,
        "DATA_VALIDATION_SELECTION_UNVERIFIED",
        "The configured Data Store path is not one unambiguous current managed registration on this Server.",
    )


def admission_expired() -> OperationsError:
    return OperationsError(
        409, "DATA_VALIDATION_ADMISSION_EXPIRED", "Current native authority expired before dispatch."
    )


class DataValidationAuthority:
    """Fail-closed Console permission captured from current backend configuration."""

    def __init__(
        self,
        enabled: bool,
        portal_url: str,
        registry: TargetRegistry,
        grants: list[ConfiguredDataValidationGrant],
        machines: list[ConfiguredDataStoreMachine],
    ):
        self._enabled = enabled
        self._portal = TrustedTarget(portal_url).base_url
        self._servers = {target.key: target for target in registry.servers}
        self._grants = frozenset(
            (grant.portal_url, grant.username, grant.source, grant.operation) for grant in grants
        )
        self._machines = {machine.key: machine for machine in machines}

    def _granted(self, actor: Actor, source: str, operation: str) -> bool:
        try:
            portal = TrustedTarget(actor.portal).base_url
        except ValueError:
            return False
        return portal == self._portal and (portal, actor.username, source, operation) in self._grants

    def require(
        self, actor: Actor, operation: str, source: str, selector: str | None
    ) -> tuple[InventoryTarget, ConfiguredDataStoreMachine | None]:
        if not self._enabled:
            raise disabled()
        configured = self._servers.get(source)
        machine = self._machines.get(selector) if selector is not None else None
        if (
            configured is None
            or not self._granted(actor, source, operation)
            or (operation == "machine") != (selector is not None)
            or (selector is not None and (machine is None or machine.source != source))
        ):
            # One refusal for an unknown source, selector, tenant or missing exact grant.
            raise not_authorized()
        return configured, machine

    def options(self, actor: Actor) -> DataValidationOptions:
        if not self._enabled:
            return DataValidationOptions(enabled=False, servers=[], machines=[])
        servers = []
        for key, target in self._servers.items():
            operations = [
                operation for operation in ("validate_all", "machine") if self._granted(actor, key, operation)
            ]
            if operations:
                servers.append(DataValidationServerOption(key=key, label=target.label, operations=operations))
        machines = [
            DataValidationMachineOption(
                key=machine.key,
                label=machine.label,
                source=machine.source,
                source_label=self._servers[machine.source].label,
                kind=machine.kind,
                kind_label=KIND_LABELS[machine.kind],
            )
            for machine in self._machines.values()
            if machine.source in self._servers and self._granted(actor, machine.source, "machine")
        ]
        return DataValidationOptions(enabled=True, servers=servers, machines=machines)


@dataclass(frozen=True, repr=False)
class NativeDataValidationAdmission:
    """Request-local native authority; never serialize it or persist its credential."""

    physical_ref: str
    admission_ref: str
    admin: TrustedTarget
    token: SecretStr
    checked_at: datetime
    send_fence: Callable[[], None]


class NativeDataValidationAuthority:
    """Fresh built-in org_admin, organization, registration, ownership and selection admission.

    authority_current must re-check the original lease, Console grant and unchanged configuration;
    it guards every request. send_fence adds the 15s wall-clock and monotonic use window and is
    applied only immediately before the native POST, never to the response.
    """

    DEADLINE_SECONDS = 45.0
    USE_SECONDS = 15

    def __init__(
        self,
        client: InventoryClient,
        registry: Callable[[], TargetRegistry],
        authority_current: Callable[[], None],
        *,
        clock: Clock | None = None,
    ):
        self._client, self._registry, self._current = client, registry, authority_current
        self._clock = clock or Clock()

    async def admit(
        self,
        actor: Actor,
        operation: str,
        configured: InventoryTarget,
        selector: ConfiguredDataStoreMachine | None,
    ) -> NativeDataValidationAdmission:
        self._current()
        portal = self._client.portal_target
        if actor.portal != portal.base_url or configured.admin is None:
            raise unverified()
        client = self._client.with_confirmation(self._current)
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS):
                organization = await self._organization(client)
                await self._principal(client, actor, organization)
                registration = await self._registration(client, organization, configured)
                await self._owner(client, configured.public)
                await self._principal(client, actor, organization)
                if await self._organization(client) != organization:
                    raise unverified()
                exchange_started = self._clock.monotonic()
                token = await client.exchange(configured.public)
                if await self._registration(client, organization, configured) != registration:
                    raise unverified()
                await self._principal(client, actor, organization)
                if await self._organization(client) != organization:
                    raise unverified()
                item = None
                if selector is not None:
                    item = await self._selection(client, configured.admin, token, selector)
                self._current()
                checked, checked_mono = self._clock.now(), self._clock.monotonic()
        except SharingError:
            raise unverified() from None
        except TimeoutError:
            self._current()
            raise OperationsError(
                504,
                "DATA_VALIDATION_ADMISSION_TIMEOUT",
                "Current native authority could not be verified within its time limit.",
            ) from None
        reference = digest(
            {
                "v": 1,
                "portal": portal.base_url,
                "organization": organization,
                "registration": registration,
                "public": configured.public_url,
                "admin": configured.admin_url,
                "operation": operation,
                "selector": None
                if selector is None
                else {
                    "key": selector.key,
                    "kind": selector.kind,
                    "root": selector.root,
                    "item": selector.item_name,
                    "machine": selector.machine,
                    "item_id": item,
                },
            }
        )
        deadline = min(checked_mono, exchange_started) + self.USE_SECONDS
        valid = True

        def send_fence() -> None:
            nonlocal valid
            self._current()
            elapsed = (self._clock.now() - checked).total_seconds()
            now = self._clock.monotonic()
            if (
                not valid
                or elapsed < 0
                or elapsed >= self.USE_SECONDS
                or now < checked_mono
                or now >= deadline
            ):
                valid = False
                raise admission_expired()

        send_fence()
        return NativeDataValidationAdmission(
            physical_ref(portal, configured), reference, configured.admin, token, checked, send_fence
        )

    async def _registration(
        self, client: InventoryClient, organization: str, configured: InventoryTarget
    ) -> str:
        def validate(body: dict) -> None:
            rows = body.get("servers")
            if type(rows) is not list or len(rows) > MAX_REGISTRATIONS:
                raise ValueError("Registration listing exceeded its bound or was malformed.")
            identifiers = []
            for row in rows:
                identifier = segment(row.get("id")) if type(row) is dict else None
                if identifier is None or not identifier.isprintable():
                    raise ValueError("A malformed registration row withholds every admission.")
                identifiers.append(identifier)
            if len(set(identifiers)) != len(identifiers):
                raise ValueError("Duplicate registration IDs withhold every admission.")

        result = await client.portal_read(
            ("sharing", "rest", "portals", organization, "servers"),
            "sharing/rest/portals/{portalId}/servers",
            validate=validate,
        )
        registry = self._registry()
        rows = result.body["servers"]
        matched = [
            row
            for row in rows
            if registry.server(row.get("url"), row.get("adminUrl", row.get("adminURL"))) == configured
        ]
        same_site = [
            row for row in rows if configured.reported_admin(row.get("adminUrl", row.get("adminURL")))
        ]
        if len(matched) != 1 or len(same_site) != 1 or same_site[0] is not matched[0]:
            raise unverified()
        return matched[0]["id"]

    @staticmethod
    async def _selection(
        client: InventoryClient, admin: TrustedTarget, token: SecretStr, selector: ConfiguredDataStoreMachine
    ) -> str:
        def validate(body: dict) -> None:
            if type(body.get("items")) is not list:
                raise ValueError("Data item listing is malformed.")

        try:
            result = await client.read(
                admin,
                ("data", "findItems"),
                "serveradmin/data/findItems",
                token=token,
                params={"ancestorPath": "/" + selector.root},
                validate=validate,
            )
        except SharingError:
            raise selection_unverified() from None
        rows = result.body["items"]
        if len(rows) > MAX_ITEMS:
            raise selection_unverified()
        paths, folded, identifiers = [], set(), set()
        for row in rows:
            if type(row) is not dict:
                raise selection_unverified()
            path, identifier = row.get("path"), row.get("id")
            if (
                type(path) is not str
                or not 1 <= len(path) <= 256
                or not path.isprintable()
                or type(identifier) is not str
                or not 1 <= len(identifier) <= 128
                or not identifier.isprintable()
                or path.casefold() in folded
                or identifier in identifiers
            ):
                raise selection_unverified()
            paths.append(path)
            folded.add(path.casefold())
            identifiers.add(identifier)
        matches = [row for row in rows if row["path"] == selector.path]
        if len(matches) != 1:
            raise selection_unverified()
        [row] = matches
        info = row.get("info")
        # A current managed registration only; not proof of ArcGIS Data Store family or membership.
        if type(info) is not dict or info.get("isManaged") is not True:
            raise selection_unverified()
        return sha256(row["id"].encode("utf-8")).hexdigest()

    @staticmethod
    async def _organization(client: InventoryClient) -> str:
        def validate(body: dict) -> None:
            identifier = segment(body.get("id"))
            if identifier is None or not identifier.isprintable():
                raise ValueError("Organization identity unavailable.")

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
                raise ValueError("Current default administrator identity unverified.")

        await client.portal_read(
            ("sharing", "rest", "community", "self"), "sharing/rest/community/self", validate=validate
        )

    @staticmethod
    async def _owner(client: InventoryClient, public: TrustedTarget) -> None:
        def validate(body: dict) -> None:
            if TrustedTarget(body.get("owningSystemUrl")).base_url != client.portal_target.base_url:
                raise ValueError("Server ownership unverified.")

        await client.read(public, ("rest", "info"), "server/rest/info", validate=validate)
