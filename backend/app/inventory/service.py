"""Coordinate a bounded Enterprise collection using the current verified Portal identity."""

import asyncio
import time
from datetime import UTC, datetime

from app.inventory.client import InventoryClient
from app.inventory.federation import FederationInventory
from app.inventory.gateways import REQUIRED_SOURCES, TRANSPORT_SOURCES, GatewayInspector
from app.inventory.machines import MachineInventory
from app.inventory.models import InventoryReport, Observation
from app.inventory.platform import PortalPlatformInventory
from app.inventory.registry import TargetRegistry
from app.inventory.run import CollectionRun, InspectionLimit


class InventoryService:
    COLLECTION_SECONDS = 90

    def __init__(
        self,
        client: InventoryClient,
        registry: TargetRegistry,
        gateways: GatewayInspector,
        portal_url: str,
        actor: str,
    ):
        self._client, self._registry, self._gateways = client, registry, gateways
        self._portal_url, self._actor = portal_url, actor

    async def collect(self) -> InventoryReport:
        began = time.monotonic()
        checked = datetime.now(UTC)
        run = CollectionRun(self._client)
        platform = PortalPlatformInventory(run)
        platform.pending()
        federation = FederationInventory(run, self._registry)
        federation.pending()
        try:
            async with asyncio.timeout(self.COLLECTION_SECONDS):
                # Two global low-fanout reads go first so wide discovery cannot always starve them.
                await platform.collect()
                await MachineInventory(run).collect("Portal")
                await federation.collect()
                for target in self._registry.gateways:
                    catalog = run.catalog(
                        "gateways",
                        target.key,
                        Observation(
                            source="inventory/gateways",
                            checked_at=datetime.now(UTC),
                            availability="limited",
                            message="Gateway inspection was configured but did not finish within the collection bounds; its evidence remains unknown.",
                        ),
                        0,
                        False,
                    )
                    resource = await self._gateways.inspect(target, admit=run.admit, retain=run.add)
                    sources = [observation.source for observation in resource.observations]
                    catalog.count = 1
                    catalog.complete = all(sources.count(source) == 1 for source in REQUIRED_SOURCES)
                    # Catalog evidence is the last transport check, never the locally derived expiry check.
                    catalog.observation = next(
                        o for o in reversed(resource.observations) if o.source in TRANSPORT_SOURCES
                    )
                if not self._registry.gateways:
                    run.catalog(
                        "gateways",
                        "Console configuration",
                        run.unconfigured(
                            "inventory/gateways",
                            "No gateway endpoints are configured for DNS/TCP/TLS inspection.",
                        ),
                        0,
                        False,
                    )
        except (InspectionLimit, TimeoutError):
            run.limit(
                "Collection reached its 90-second, 120-request or 300-resource inspection bound. Completed observations are retained; omitted resources remain unknown."
            )
        limitations = [
            "Catalog visibility and completeness are separate from component health; this is one identity's bounded observation.",
            "Data registration searches cover enterpriseDatabases, fileShares, cloudStores, rasterStores, bigDataFileShares and arcgisdata; other roots are not inspected.",
            "Registration alone does not establish data-store connectivity or primary/standby health. OS measurements require a connected Windows agent.",
            "Gateway checks concern configured hosts and ports from the Console host; IIS, proxy and load-balancer internals remain unknown. Gateway certificate expiry covers only the leaf certificate presented on one verified connection, not chains, revocation, rotation or other certificates.",
            "Authenticated unattended inventory collectors require separately configured credentials and are not supplied by an interactive browser token.",
            "Portal index counts and syncStatus are reported values; a count difference can reflect indexing in progress or a problem and establishes neither cause nor search correctness.",
            "License expirations are reported per entitlement and read as epoch milliseconds, inferred from the documented 11.4 example; they do not establish Portal or entitlement usability.",
            "Federation validation is requested from Portal only for selected registrations matching backend configuration. Its reported status is Portal's result, separate from Console-host readiness and Server health.",
        ]
        return InventoryReport(
            actor=self._actor,
            portal_url=self._portal_url,
            checked_at=checked,
            duration_ms=round((time.monotonic() - began) * 1000),
            resources=run.resources,
            catalogs=run.catalogs,
            limited=run.limited,
            request_count=run.requests,
            scope=f"Signed-in Portal user {self._actor} on {self._portal_url}; explicit backend targets only. Observed from the Console host.",
            limitations=[*run.limitations, *limitations],
        )
