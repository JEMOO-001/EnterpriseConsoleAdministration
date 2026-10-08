"""Safe certificate catalog metadata; never export keys or certificate stores."""

from datetime import UTC, datetime, timedelta

from pydantic import SecretStr

from app.inventory.models import InventoryResource
from app.inventory.projection import epoch, segment, text
from app.inventory.run import CollectionRun
from app.inventory.targets import TrustedTarget


class CertificateInventory:
    def __init__(self, run: CollectionRun):
        self._run = run

    async def collect(
        self,
        owner: str,
        path: tuple[str, ...],
        *,
        target: TrustedTarget | None = None,
        token: SecretStr | None = None,
        portal: bool = False,
    ) -> None:
        key = "sslCertificates" if portal else "certificates"
        template = (
            "portaladmin/{certificateScope}/sslCertificates"
            if portal
            else "serveradmin/machines/{machine}/sslcertificates"
        )
        body, observed = await self._run.read(path, template, target=target, token=token, lists=(key,))
        entries = body[key] if body else []
        complete = body is not None and len(entries) <= 20
        for value in entries[:20]:
            alias = segment(value)
            if alias is None:
                complete = False
                continue
            details, detail_observation = await self._run.read(
                (*path, alias), template + "/{alias}", target=target, token=token
            )
            facts = {
                "Alias": text(alias),
                "Issuer": "Unknown",
                "Subject": "Unknown",
                "Valid from": "Unknown",
                "Valid until": "Unknown",
            }
            if details is not None:
                start, end = epoch(details.get("validFromEpoch")), epoch(details.get("validUntilEpoch"))
                facts.update(
                    {
                        "Issuer": text(details.get("issuer"), 300),
                        "Subject": text(details.get("subject"), 300),
                        "Valid from": start.isoformat() if start else "Unknown",
                        "Valid until": end.isoformat() if end else "Unknown",
                    }
                )
                now = datetime.now(UTC)
                if start and end and start <= end:
                    detail_observation.health = (
                        "down"
                        if end <= now or start > now
                        else "degraded"
                        if end <= now + timedelta(days=30)
                        else "healthy"
                    )
                    validity = (
                        "Certificate validity has expired."
                        if end <= now
                        else "Certificate validity has not started."
                        if start > now
                        else "Certificate expires within 30 days."
                        if end <= now + timedelta(days=30)
                        else "Certificate is within its validity dates."
                    )
                    detail_observation.message = (
                        f"{validity} Catalog metadata does not establish trust of a live TLS connection."
                    )
                else:
                    detail_observation.message = (
                        "Certificate validity could not be established from the returned metadata."
                    )
            self._run.add(
                InventoryResource(
                    key=f"{owner}:certificate:{alias}",
                    category="certificates",
                    name=text(alias),
                    target=owner,
                    facts=facts,
                    observations=[detail_observation],
                )
            )
        if len(entries) > 20:
            self._run.limit("Certificate catalogs are limited to 20 aliases per machine.")
        self._run.catalog("certificates", owner, observed, min(len(entries), 20), complete)
