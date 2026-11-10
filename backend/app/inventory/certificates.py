"""Safe certificate catalog metadata; never export keys or certificate stores."""

from datetime import datetime

from pydantic import SecretStr

from app.core.clock import Clock
from app.inventory.certificate_expiry import expiry_band
from app.inventory.models import Health, InventoryResource
from app.inventory.projection import epoch, segment, text
from app.inventory.run import CollectionRun
from app.inventory.targets import TrustedTarget


def _validity(
    start: datetime | None, end: datetime | None, checked_at: datetime
) -> tuple[Health, str | None, str]:
    if start is None or end is None or start > end:
        return (
            "unknown",
            "CERTIFICATE_CATALOGUE_DATES_UNAVAILABLE",
            "Certificate validity could not be established from the returned metadata.",
        )
    if end <= checked_at:
        return "degraded", "CERTIFICATE_CATALOGUE_EXPIRED", "Catalogue certificate validity has expired."
    if start > checked_at:
        return (
            "degraded",
            "CERTIFICATE_CATALOGUE_NOT_YET_VALID",
            "Catalogue certificate validity has not started.",
        )
    band = expiry_band(end - checked_at)
    if band == "critical":
        return (
            "degraded",
            "CERTIFICATE_EXPIRY_CRITICAL",
            "Catalogue certificate expires in less than 7 days (critical threshold).",
        )
    if band == "warning":
        return (
            "degraded",
            "CERTIFICATE_EXPIRY_WARNING",
            "Catalogue certificate expires in less than 30 days (warning threshold).",
        )
    return (
        "healthy",
        None,
        "Catalogue certificate is within its validity dates and expires in 30 days or more.",
    )


class CertificateInventory:
    def __init__(self, run: CollectionRun, clock: Clock | None = None):
        self._run = run
        self._clock = clock or Clock()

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
                # Store one interpretation instant after the metadata read. Saved rows retain it;
                # the native HTTP trace keeps its own request timing and successful-read outcome.
                detail_observation.checked_at = self._clock.now()
                health, failure, validity = _validity(start, end, detail_observation.checked_at)
                detail_observation.health, detail_observation.failure = health, failure
                if health == "unknown":
                    detail_observation.availability = "unavailable"
                detail_observation.message = (
                    f"At its recorded check time: {validity} "
                    "Catalog metadata does not establish trust of a live TLS connection, "
                    "whether this certificate is in use, or application health."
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
