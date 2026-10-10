"""Resolve one configured, currently registered Server; discovery never grants trust."""

from dataclasses import dataclass
from datetime import UTC, datetime

from pydantic import SecretStr

from app.clients.sharing import SharingError
from app.inventory.client import Exchange, InventoryClient
from app.inventory.models import Observation
from app.inventory.projection import segment
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError


def context_source_refusal() -> OperationsError:
    return OperationsError(
        503,
        "LOG_CONTEXT_SOURCE_NOT_VERIFIED",
        "Current Server registration and source context could not be verified; the combined result was withheld.",
    )


@dataclass(frozen=True, repr=False)
class ServerAdmissionWitness:
    """Request-local admission facts, never a public or retained identity."""

    source: str
    organization_id: str
    registration_id: str
    public_url: str
    admin_url: str


@dataclass(frozen=True, repr=False)
class RegisteredServer:
    target: InventoryTarget
    witness: ServerAdmissionWitness


@dataclass(frozen=True)
class ResolvedServer:
    target: TrustedTarget
    token: SecretStr
    witness: ServerAdmissionWitness | None = None


class MonitoringSourceResolver:
    MAX_REGISTRATIONS = 100

    def __init__(self, client: InventoryClient, registry: TargetRegistry):
        self._client, self._registry = client, registry

    async def resolve(
        self,
        key: str,
        observations: list[Observation],
        *,
        expected_witness: ServerAdmissionWitness | None = None,
    ) -> ResolvedServer | None:
        registered = await self.resolve_registration(key, observations)
        if registered is None:
            return None
        if expected_witness is not None and registered.witness != expected_witness:
            raise context_source_refusal()
        configured = registered.target
        template = "sharing/rest/generateToken"
        try:
            token = await self._client.exchange(configured.public)
            observations.append(
                Observation(
                    source=template,
                    checked_at=datetime.now(UTC),
                    message="A distinct Server-scoped credential was obtained for the matched configured registration.",
                )
            )
            return ResolvedServer(configured.admin, token, registered.witness)
        except SharingError as error:
            self._failed(observations, template, error)
            return None

    async def resolve_target(self, key: str, observations: list[Observation]) -> InventoryTarget | None:
        """Verify current registration without requesting or sending a Server credential."""
        registered = await self.resolve_registration(key, observations)
        return registered.target if registered is not None else None

    async def resolve_registration(
        self, key: str, observations: list[Observation]
    ) -> RegisteredServer | None:
        """Keep the exact private cohort witness of this successful admission."""
        configured = next((target for target in self._registry.servers if target.key == key), None)
        if configured is None:
            self._unknown(
                observations,
                "TARGET_UNCONFIGURED",
                "The selected Server has no backend connection configuration. No address was contacted.",
            )
            return None
        template = "sharing/rest/portals/self"
        try:

            def organization(body: dict) -> None:
                identifier = segment(body.get("id"))
                if identifier is None or not identifier.isprintable():
                    raise ValueError("Organization identity unavailable.")

            response = await self._client.portal_read(
                ("sharing", "rest", "portals", "self"), template, validate=organization
            )
            self._observed(observations, template, response)
            organization_id = response.body["id"]
            template = "sharing/rest/portals/{portalId}/servers"

            def registrations(body: dict) -> None:
                rows = body.get("servers")
                if not isinstance(rows, list) or len(rows) > self.MAX_REGISTRATIONS:
                    raise ValueError("Registration inspection bound exceeded or malformed catalog.")

            response = await self._client.portal_read(
                ("sharing", "rest", "portals", organization_id, "servers"),
                template,
                validate=registrations,
            )
            self._observed(observations, template, response)
            matches = [
                row
                for row in response.body["servers"]
                if isinstance(row, dict)
                and self._registry.server(row.get("url"), row.get("adminUrl", row.get("adminURL")))
                == configured
            ]
            identifier = segment(matches[0].get("id")) if len(matches) == 1 else None
            if identifier is None or not identifier.isprintable():
                self._unknown(
                    observations,
                    "REGISTRATION_UNVERIFIED",
                    "The configured public/admin bases did not match exactly one current registration. No Server was contacted.",
                )
                return None
            return RegisteredServer(
                configured,
                ServerAdmissionWitness(
                    source=key,
                    organization_id=organization_id,
                    registration_id=identifier,
                    public_url=configured.public_url,
                    admin_url=configured.admin_url,
                ),
            )
        except SharingError as error:
            self._failed(observations, template, error)
            return None

    @staticmethod
    def _failed(observations: list[Observation], template: str, error: SharingError) -> None:
        observations.append(
            Observation(
                source=template,
                checked_at=datetime.now(UTC),
                availability="unavailable",
                failure=error.code,
                http_status=getattr(error, "http_status", None),
                arcgis_code=getattr(error, "arcgis_code", None),
                duration_ms=getattr(error, "duration_ms", 0),
                message="The selected Server's registration or scoped credential could not be verified.",
            )
        )

    @staticmethod
    def _unknown(observations: list[Observation], failure: str, message: str) -> None:
        observations.append(
            Observation(
                source="monitoring/source-trust",
                checked_at=datetime.now(UTC),
                availability="not_configured" if failure == "TARGET_UNCONFIGURED" else "unavailable",
                failure=failure,
                message=message,
            )
        )

    @staticmethod
    def _observed(observations: list[Observation], template: str, response: Exchange) -> None:
        observations.append(
            Observation(
                source=template,
                checked_at=datetime.now(UTC),
                http_status=response.http_status,
                duration_ms=response.duration_ms,
                message="Current Portal registration facts were read through the signed-in session.",
            )
        )
