"""Exact in-transaction saved source and private destination/window dedupe."""

from datetime import timedelta
from hashlib import sha256

from app.alerts.notices.certificate_notice_models import CertificateSelection, threshold
from app.alerts.rules.certificate_projection import job_link, report_resources, resource_evidence
from app.alerts.rules.certificate_store import CertificateEvidenceRepository
from app.inventory.targets import TrustedTarget
from app.operations.policy import OperationsError


def changed():
    return OperationsError(
        409,
        "CERTIFICATE_NOTICE_CHANGED",
        "The saved certificate source or local policy cannot be verified. Inspect exact records; nothing was resent.",
    )


class CertificateNoticeSource:
    def __init__(self):
        self.repository = CertificateEvidenceRepository()

    async def read(self, session, actor, identifier, target, now):
        try:
            job = await self.repository.job(session, actor, identifier)
            if job is None:
                raise ValueError("No exact owned succeeded inventory job.")
            link = job_link(job, now)
            snapshot = await self.repository.snapshot(session, actor, link["snapshot_id"])
            if snapshot is None or not now - timedelta(days=30) <= snapshot.checked_at <= now:
                raise ValueError("Exact saved snapshot unavailable.")
            resources = report_resources(snapshot, link, actor)
            resource = next(row for row in resources if row.get("key") == "gateway:" + target)
            evidence = resource_evidence(resource, snapshot.checked_at, job.finished_at)
            if evidence is None or not evidence.observed_at <= now <= evidence.observed_at + timedelta(
                minutes=30
            ):
                raise ValueError("A fresh exact saved observation is required.")
            selected = CertificateSelection(
                job_id=identifier,
                snapshot_id=snapshot.id,
                collected_at=snapshot.checked_at,
                evidence=evidence,
                threshold=threshold(evidence),
            )
            destination = TrustedTarget(resource["facts"]["Configured base"]).base_url
            dedupe = sha256(
                repr(
                    (
                        actor.portal,
                        actor.key,
                        target,
                        destination,
                        evidence.valid_from.isoformat(),
                        evidence.valid_until.isoformat(),
                        selected.threshold,
                    )
                ).encode()
            ).hexdigest()
            witness = sha256(repr((tuple(job), tuple(snapshot))).encode()).hexdigest()
            return selected, dedupe, witness
        except (ValueError, TypeError, KeyError, RecursionError, OverflowError, StopIteration):
            raise changed() from None
