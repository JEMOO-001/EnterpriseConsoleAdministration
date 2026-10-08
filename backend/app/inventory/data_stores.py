"""Registered data metadata; connection strings and credential material are excluded entirely."""

from pydantic import SecretStr

from app.inventory.models import InventoryResource
from app.inventory.projection import text
from app.inventory.run import CollectionRun
from app.inventory.targets import TrustedTarget

ROOTS = (
    "/enterpriseDatabases",
    "/fileShares",
    "/cloudStores",
    "/rasterStores",
    "/bigDataFileShares",
    "/arcgisdata",
)


class DataStoreInventory:
    def __init__(self, run: CollectionRun):
        self._run = run

    async def collect(self, owner: str, target: TrustedTarget, token: SecretStr) -> None:
        seen: set[str] = set()
        for root in ROOTS:
            body, observed = await self._run.read(
                ("data", "findItems"),
                "serveradmin/data/findItems",
                target=target,
                token=token,
                params={"ancestorPath": root},
                lists=("items",),
            )
            entries = body["items"] if body else []
            complete = body is not None and len(entries) <= 50
            count = 0
            for item in entries[:50]:
                if (
                    not isinstance(item, dict)
                    or not isinstance(item.get("id"), str)
                    or not item["id"]
                    or len(item["id"]) > 128
                ):
                    complete = False
                    continue
                identity = text(item["id"], 128)
                if identity in seen:
                    continue
                seen.add(identity)
                info = item.get("info") if isinstance(item.get("info"), dict) else {}
                facts = {
                    "Registration ID": identity,
                    "Type": text(item.get("type")),
                    "Managed": str(info["isManaged"]) if type(info.get("isManaged")) is bool else "Unknown",
                    "Connection classification": text(info.get("dataStoreConnectionType")),
                    "Connectivity": "Unknown; registration does not establish database or Data Store health",
                }
                self._run.add(
                    InventoryResource(
                        key=f"{owner}:data:{identity}",
                        category="data_stores",
                        name=identity,
                        target=owner,
                        facts=facts,
                        observations=[observed],
                    )
                )
                count += 1
            if len(entries) > 50:
                self._run.limit("Data registration results are limited to 50 per inspected root.")
            self._run.catalog("data_stores", f"{owner}{root}", observed, count, complete)
