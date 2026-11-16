"""Manual owned saved-certificate evidence; no native client or write path."""

from collections.abc import Callable
from datetime import timedelta

from app.alerts.rules.certificate_models import PAGE_SIZE, CertificateEvidencePage
from app.alerts.rules.certificate_projection import job_link, report_resources, resource_evidence
from app.alerts.rules.certificate_store import CertificateEvidenceRepository
from app.core.clock import Clock
from app.operations.policy import not_found
from app.operations.records import Actor
from app.storage.database import Database


class CertificateEvidenceService:
    def __init__(self, database: Database, clock: Clock, repository=None):
        self.database, self.clock = database, clock
        self.repository = repository or CertificateEvidenceRepository()

    async def read(self, actor: Actor, identifier: str, start: int, confirm: Callable[[], None]):
        checked_at = self.clock.now()
        page = CertificateEvidencePage(job_id=identifier, start=start, checked_at=checked_at)
        async with self.database.transaction() as session:
            confirm()
            job = await self.repository.job(session, actor, identifier)
            if job is None:
                confirm()
                raise not_found()
            try:
                link = job_link(job, checked_at)
                snapshot = await self.repository.snapshot(session, actor, link["snapshot_id"])
                if (
                    snapshot is None
                    or not checked_at - timedelta(days=30) <= snapshot.checked_at <= checked_at
                ):
                    raise ValueError("Snapshot unavailable.")
                resources = report_resources(snapshot, link, actor)
                records, limited = [], link["limited"]
                for resource in resources[start : start + PAGE_SIZE]:
                    try:
                        record = resource_evidence(resource, snapshot.checked_at, job.finished_at)
                        if record is not None:
                            records.append(record)
                            limited = limited or record.band == "unknown"
                    except (ValueError, KeyError, TypeError, OverflowError):
                        limited = True
                page = CertificateEvidencePage(
                    job_id=identifier,
                    snapshot_id=snapshot.id,
                    collected_at=snapshot.checked_at,
                    verified_snapshot=True,
                    records=records,
                    start=start,
                    next_start=start + PAGE_SIZE if len(resources) > start + PAGE_SIZE else -1,
                    examined=len(resources[start : start + PAGE_SIZE]),
                    limited=limited,
                    checked_at=checked_at,
                )
            except (ValueError, KeyError, TypeError, RecursionError, OverflowError):
                pass
            confirm()
        confirm()
        return page
