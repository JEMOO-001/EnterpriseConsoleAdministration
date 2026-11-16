"""Project exact retained positives only; source jobs and native targets are never read."""

from hashlib import sha256

from app.alerts.errors import refused


def changed():
    return refused(
        "NOTICE_ARCHIVE_CHANGED",
        "Saved notice evidence or archive capacity changed. Keep uncertain outcomes unknown and inspect exact records.",
    )


def project(family, row):
    if family == "job":
        from app.alerts.notices.job_notice_models import correlated

        return correlated(row)
    from app.alerts.notices.certificate_notices import CertificateNoticeService

    return CertificateNoticeService.correlated(row)


class NoticeArchiveSource:
    def __init__(self, repository):
        self.repository = repository

    async def read(self, session, actor, family, identifiers, archive_ref=None):
        rows = await self.repository.selected(session, actor, family, identifiers)
        by_id = {row.id: row for row in rows}
        if len(by_id) != len(identifiers):
            raise changed()
        records, raw = [], []
        try:
            for identifier in identifiers:
                row = by_id[identifier]
                if row.archive_ref != archive_ref:
                    raise changed()
                records.append(project(family, row))
                raw.append(tuple(row)[:-1])
        except (ValueError, TypeError):
            raise changed() from None
        return records, sha256(repr(raw).encode()).hexdigest()
