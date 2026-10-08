"""Coordinate a bounded Enterprise collection using the current verified Portal identity."""

import asyncio
import time
from datetime import UTC, datetime

from app.inventory.client import InventoryClient
from app.inventory.federation import FederationInventory
from app.inventory.gateways import GatewayInspector
from app.inventory.machines import MachineInventory
from app.inventory.models import InventoryReport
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
        try:
            async with asyncio.timeout(self.COLLECTION_SECONDS):
                await MachineInventory(run).collect("Portal")
                await FederationInventory(run, self._registry).collect()
                for target in self._registry.gateways:
                    catalog = run.catalog(
                        "gateways",
                        target.key,
                        run.unconfigured("inventory/gateways", "Gateway inspection did not finish."),
                        0,
                        False,
                    )
                    resource = await self._gateways.inspect(target, admit=run.admit, retain=run.add)
                    catalog.count = 1
                    catalog.complete = len(resource.observations) == 2
                    catalog.observation = resource.observations[-1]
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
            "Gateway checks concern configured hosts and ports from the Console host; IIS, proxy and load-balancer internals remain unknown.",
            "Authenticated unattended inventory collectors require separately configured credentials and are not supplied by an interactive browser token.",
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
