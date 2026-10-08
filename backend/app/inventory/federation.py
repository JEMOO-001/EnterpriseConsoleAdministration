"""Reported federation and explicit trust matching, followed by independent supported reads."""

from app.inventory.data_stores import DataStoreInventory
from app.inventory.machines import MachineInventory
from app.inventory.models import InventoryResource
from app.inventory.projection import reported_base, segment, text
from app.inventory.registry import TargetRegistry
from app.inventory.run import CollectionRun
from app.inventory.services import ServiceInventory


class FederationInventory:
    def __init__(self, run: CollectionRun, registry: TargetRegistry):
        self._run, self._registry = run, registry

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
        for item in entries[:10]:
            identifier = segment(item.get("id")) if isinstance(item, dict) else None
            if identifier is None or identifier in seen:
                complete = False
                continue
            seen.add(identifier)
            catalog.count = len(seen)
            configured = self._registry.server(item.get("url"), item.get("adminUrl", item.get("adminURL")))
            owner = configured.key if configured else f"reported-{identifier}"
            resource = InventoryResource(
                key=f"server:{identifier}",
                category="servers",
                name=text(item.get("name")),
                target=owner,
                facts={
                    "Federation ID": text(identifier),
                    "Reported public base": reported_base(item.get("url")),
                    "Reported admin base": reported_base(item.get("adminUrl", item.get("adminURL"))),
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
                missing = self._run.unconfigured(
                    "inventory/target-trust",
                    "Reported public/admin bases do not match backend configuration. No address was contacted.",
                )
                resource.observations.append(missing)
                for category in ("services", "machines", "data_stores", "certificates"):
                    self._run.catalog(category, owner, missing, 0, False)
                continue
            health, health_observation = await self._run.read(
                ("rest", "info", "healthcheck"), "server/rest/info/healthcheck", target=configured.public
            )
            if health is not None and type(health.get("success")) is bool:
                health_observation.health = "healthy" if health["success"] else "down"
                health_observation.message = "The responding ArcGIS Server machine's request readiness was inspected; this does not establish every service or site member's health."
            resource.observations.append(health_observation)
            token = await self._run.exchange(configured.public)
            if token is None:
                missing = self._run.unconfigured(
                    "sharing/rest/generateToken",
                    "A server-scoped credential could not be obtained for the registered configured server.",
                )
                missing.availability, missing.failure = "unavailable", "SERVER_TOKEN_UNAVAILABLE"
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
        catalog.complete = complete
