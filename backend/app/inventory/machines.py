"""Portal and Server machine metadata and independently read runtime status."""

from pydantic import SecretStr

from app.inventory.certificates import CertificateInventory
from app.inventory.models import InventoryResource
from app.inventory.projection import segment, state, text
from app.inventory.run import CollectionRun
from app.inventory.targets import TrustedTarget


class MachineInventory:
    def __init__(self, run: CollectionRun):
        self._run = run
        self._certificates = CertificateInventory(run)

    async def collect(
        self, owner: str, *, target: TrustedTarget | None = None, token: SecretStr | None = None
    ) -> None:
        portal = target is None
        path = ("portaladmin", "machines") if portal else ("machines",)
        template = "portaladmin/machines" if portal else "serveradmin/machines"
        body, observed = await self._run.read(path, template, target=target, token=token, lists=("machines",))
        entries = body["machines"] if body else []
        complete = body is not None and len(entries) <= 10
        for item in entries[:10]:
            name = segment(item.get("machineName")) if isinstance(item, dict) else None
            if name is None:
                complete = False
                continue
            status_path = (*path, "status", name) if portal else (*path, name, "status")
            status_template = (
                "portaladmin/machines/status/{machine}" if portal else "serveradmin/machines/{machine}/status"
            )
            status, runtime = await self._run.read(status_path, status_template, target=target, token=token)
            facts = {
                "Role": text(item.get("role")),
                "Platform": text(item.get("platform")),
                "OS health": "Unknown; no Windows agent connected",
            }
            if status is not None:
                if portal and status.get("status") == "success":
                    runtime.health, runtime.message = (
                        "healthy",
                        "Portal reports that this machine is ready to receive requests.",
                    )
                elif not portal:
                    configured, current = (
                        state(status.get("configuredState")),
                        state(status.get("realTimeState")),
                    )
                    facts.update({"Configured state": configured, "Runtime state": current})
                    runtime.health = (
                        "healthy" if current == "STARTED" else "down" if current == "STOPPED" else "unknown"
                    )
                    runtime.message = (
                        "ArcGIS machine runtime was inspected; this does not establish OS health."
                    )
            self._run.add(
                InventoryResource(
                    key=f"{owner}:machine:{name}",
                    category="machines",
                    name=text(name),
                    target=owner,
                    facts=facts,
                    observations=[runtime],
                )
            )
            if not portal or len(entries) > 1:
                certificate_path = (*path, name, "sslCertificates" if portal else "sslcertificates")
                await self._certificates.collect(
                    f"{owner}/{name}", certificate_path, target=target, token=token, portal=portal
                )
        if len(entries) > 10:
            self._run.limit("Machine catalogs are limited to 10 members per site.")
        self._run.catalog("machines", owner, observed, min(len(entries), 10), complete)
        if portal:
            if body is not None and len(entries) == 1 and complete:
                await self._certificates.collect(
                    owner, ("portaladmin", "security", "sslCertificates"), portal=True
                )
            elif body is None or not entries:
                missing = self._run.unconfigured(
                    "portaladmin/{certificateScope}/sslCertificates",
                    "Certificate deployment scope could not be established because the Portal machine catalog was unavailable or empty.",
                )
                self._run.catalog("certificates", owner, missing, 0, False)
