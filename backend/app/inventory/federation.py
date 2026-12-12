"""Reported federation and explicit trust matching, Portal-reported validation of configured
registrations, then independent supported reads."""

from collections import Counter

from app.inventory.data_stores import DataStoreInventory
from app.inventory.federation_validation import (
    LISTING,
    NO_TARGETS,
    SCAN,
    SCAN_LIMIT,
    SCAN_ROWS,
    Candidate,
    FederationValidation,
    Selection,
)
from app.inventory.machines import MachineInventory
from app.inventory.models import InventoryResource
from app.inventory.projection import reported_base, segment, text
from app.inventory.registry import InventoryTarget, TargetRegistry
from app.inventory.run import CollectionRun
from app.inventory.services import ServiceInventory


class FederationInventory:
    def __init__(self, run: CollectionRun, registry: TargetRegistry):
        self._run, self._registry = run, registry
        self._validation = FederationValidation(run)

    def pending(self) -> None:
        self._validation.pending()

    async def collect(self) -> None:
        organization, organization_observation = await self._run.read(
            ("sharing", "rest", "portals", "self"), "sharing/rest/portals/self"
        )
        organization_id = segment(organization.get("id")) if organization else None
        if organization_id is None:
            organization_observation.availability = "unavailable"
            organization_observation.failure = organization_observation.failure or "INVALID_ORGANIZATION"
            organization_observation.message = (
                "A valid organization identifier could not be established for federation discovery."
            )
            self._run.catalog("servers", "Portal", organization_observation, 0, False)
            self._withhold(LISTING)
            return
        body, observed = await self._run.read(
            ("sharing", "rest", "portals", organization_id, "servers"),
            "sharing/rest/portals/{portalId}/servers",
            lists=("servers",),
        )
        entries = body["servers"] if body else []
        catalog = self._run.catalog("servers", "Portal", observed, 0, False)
        complete = body is not None and len(entries) <= 10
        seen: set[str] = set()
        matched: list[tuple[str, InventoryTarget, InventoryResource]] = []
        unconfigured = 0
        # Pass 1: every selected registration row, before any request concerning a server.
        for item in entries[:10]:
            identifier = segment(item.get("id")) if isinstance(item, dict) else None
            if identifier is None or identifier in seen:
                complete = False
                continue
            seen.add(identifier)
            catalog.count = len(seen)
            reported_admin = item.get("adminUrl", item.get("adminURL"))
            configured = self._registry.server(item.get("url"), reported_admin)
            owner = configured.key if configured else f"reported-{identifier}"
            resource = InventoryResource(
                key=f"server:{identifier}",
                category="servers",
                name=text(item.get("name")),
                target=owner,
                facts={
                    "Federation ID": text(identifier),
                    "Reported public base": reported_base(item.get("url")),
                    "Reported admin base": reported_base(reported_admin),
                    "Role": text(item.get("serverRole")),
                    "Function": text(item.get("serverFunction")),
                    "Trust": "Configured public and admin bases match"
                    if configured
                    else "Not configured; no connection made",
                },
                observations=[observed],
            )
            self._run.add(resource)
            if configured is None:
                unconfigured += 1
                missing = self._run.unconfigured(
                    "inventory/target-trust",
                    "Reported public/admin bases do not match backend configuration. No address was contacted.",
                )
                resource.observations.append(missing)
                for category in ("services", "machines", "data_stores", "certificates"):
                    self._run.catalog(category, owner, missing, 0, False)
                continue
            resource.facts["Admin address match"] = (
                "Configured admin root"
                if configured.admin is not None and configured.admin.matches(reported_admin)
                else "Configured admin root without its terminal /admin (documented site base)"
            )
            matched.append((identifier, configured, resource))
        # Pass 2: Portal-reported validation, ahead of wide Server traversal that could starve it.
        await self._validate(body, entries, matched, unconfigured, complete)
        # Pass 3: the original independent Server reads, always against configured addresses.
        for _, configured, resource in matched:
            owner = configured.key
            health, health_observation = await self._run.read(
                ("rest", "info", "healthcheck"), "server/rest/info/healthcheck", target=configured.public
            )
            if health is not None and type(health.get("success")) is bool:
                health_observation.health = "healthy" if health["success"] else "down"
                health_observation.message = "The responding ArcGIS Server machine's request readiness was inspected; this does not establish every service or site member's health."
            resource.observations.append(health_observation)
            token, exchange_failure = await self._run.exchange_with_failure(configured.public)
            if token is None:
                missing = self._run.unconfigured(
                    "sharing/rest/generateToken",
                    "A server-scoped credential could not be obtained for the registered configured server.",
                )
                missing.availability, missing.failure = (
                    "unavailable",
                    exchange_failure or "SERVER_TOKEN_UNAVAILABLE",
                )
                resource.observations.append(missing)
                for category in ("services", "machines", "data_stores", "certificates"):
                    self._run.catalog(category, owner, missing, 0, False)
                continue
            resource.facts.update(
                {"Public base": configured.public_url, "Admin base": configured.admin_url or "Unknown"}
            )
            await ServiceInventory(self._run).collect(owner, configured.admin, token)
            await MachineInventory(self._run).collect(owner, target=configured.admin, token=token)
            await DataStoreInventory(self._run).collect(owner, configured.admin, token)
        if len(entries) > 10:
            self._run.limit("Federation inspection is limited to 10 reported servers per run.")
        # Assigned only after enrichment, so an interrupted inspection never claims completeness.
        catalog.complete = complete

    async def _validate(
        self,
        body: dict | None,
        entries: list,
        matched: list[tuple[str, InventoryTarget, InventoryResource]],
        unconfigured: int,
        complete: bool,
    ) -> None:
        if body is None or not self._registry.servers:
            self._withhold(LISTING)
            return
        if len(entries) > SCAN_ROWS:
            self._run.limit(SCAN_LIMIT)
            self._validation.withhold("limited", SCAN)
            return
        # Every scanned ID counts, even on a row whose address or other fields are malformed.
        identifiers = Counter(segment(item.get("id")) for item in entries if isinstance(item, dict))
        candidates = [
            Candidate(identifier, resource.name, configured)
            for identifier, configured, resource in matched
            if identifiers[identifier] == 1
        ]
        await self._validation.collect(
            candidates,
            Selection(unconfigured=unconfigured, ambiguous=len(matched) - len(candidates), complete=complete),
        )

    def _withhold(self, unavailable: str) -> None:
        if not self._registry.servers:
            self._validation.withhold("not_configured", NO_TARGETS)
        else:
            self._validation.withhold("limited", unavailable)
