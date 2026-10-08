"""Bounded traversal of actual Server service folders and separate runtime observations."""

from pydantic import SecretStr

from app.inventory.models import InventoryResource
from app.inventory.projection import number, segment, state, text
from app.inventory.run import CollectionRun
from app.inventory.targets import TrustedTarget


class ServiceInventory:
    def __init__(self, run: CollectionRun):
        self._run = run

    async def collect(self, owner: str, target: TrustedTarget, token: SecretStr) -> None:
        body, observed = await self._run.read(
            ("services",), "serveradmin/services", target=target, token=token, lists=("services", "folders")
        )
        if body is None:
            self._run.catalog("services", owner, observed, 0, False)
            return
        parent = self._run.catalog("services", owner, observed, 0, False)
        try:
            await self._catalog(owner, target, token, body, parent)
        finally:
            parent.count = sum(r.category == "services" and r.target == owner for r in self._run.resources)

    async def _catalog(self, owner, target, token, body, parent) -> None:
        root_complete, count = await self._services(owner, target, token, (), body["services"])
        folders = body["folders"]
        complete = root_complete and len(folders) <= 20
        visited: set[str] = set()
        for value in folders[:20]:
            folder = segment(value)
            if folder is None or folder in visited:
                complete = False
                continue
            visited.add(folder)
            catalog, folder_observed = await self._run.read(
                ("services", folder),
                "serveradmin/services/{folder}",
                target=target,
                token=token,
                lists=("services",),
            )
            folder_count, folder_complete = 0, False
            folder_result = self._run.catalog("services", f"{owner}/{folder}", folder_observed, 0, False)
            if catalog is not None:
                try:
                    folder_complete, folder_count = await self._services(
                        owner, target, token, (folder,), catalog["services"]
                    )
                finally:
                    folder_result.count = sum(
                        r.category == "services"
                        and r.target == owner
                        and r.key.startswith(f"{owner}:service:{folder}/")
                        for r in self._run.resources
                    )
            complete = complete and folder_complete
            count += folder_count
            folder_result.complete = folder_complete
        if len(folders) > 20:
            self._run.limit("Service traversal is limited to 20 folders per server.")
        parent.count, parent.complete = count, complete

    async def _services(
        self, owner: str, target: TrustedTarget, token: SecretStr, folder: tuple[str, ...], entries: list
    ) -> tuple[bool, int]:
        complete = len(entries) <= 50
        count = 0
        seen: set[str] = set()
        for item in entries[:50]:
            name = segment(item.get("serviceName")) if isinstance(item, dict) else None
            kind = segment(item.get("type")) if isinstance(item, dict) else None
            if name is None or kind is None or f"{name}.{kind}" in seen:
                complete = False
                continue
            identity = f"{name}.{kind}"
            seen.add(identity)
            path = ("services", *folder, identity)
            status, runtime = await self._run.read(
                (*path, "status"), "serveradmin/services/{service}/status", target=target, token=token
            )
            configured, current = (
                state(status.get("configuredState")) if status else "Unknown",
                state(status.get("realTimeState")) if status else "Unknown",
            )
            facts = {
                "Type": kind,
                "Folder": text(folder[0]) if folder else "Root",
                "Configured state": configured,
                "Runtime state": current,
            }
            if status is not None:
                runtime.health = (
                    "healthy" if current == "STARTED" else "down" if current == "STOPPED" else "unknown"
                )
                runtime.message = "Service runtime was inspected independently of its configured state and catalog visibility."
            resource = InventoryResource(
                key=f"{owner}:service:{'/'.join((*folder, identity))}",
                category="services",
                name=text(name),
                target=owner,
                facts=facts,
                observations=[runtime],
            )
            self._run.add(resource)
            count += 1
            details, metadata = await self._run.read(
                path, "serveradmin/services/{service}", target=target, token=token
            )
            resource.observations.append(metadata)
            if details is not None:
                for key, label in (
                    ("minInstancesPerNode", "Minimum instances"),
                    ("maxInstancesPerNode", "Maximum instances"),
                    ("maxWaitTime", "Maximum wait seconds"),
                    ("maxUsageTime", "Maximum usage seconds"),
                    ("maxIdleTime", "Maximum idle seconds"),
                ):
                    resource.facts[label] = number(details.get(key))
        if len(entries) > 50:
            self._run.limit("Each service folder is limited to 50 services.")
        return complete, count
