"""Exact local archive snapshots; archived does not mean healthy or deleted."""

from datetime import timedelta
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, RecordId
from app.alerts.notices.certificate_notice_models import CertificateNoticePreview
from app.alerts.notices.job_notice_models import JobNoticePreview
from app.alerts.notices.notice_limits import (
    ARCHIVE_LAST_START,
    ARCHIVE_REQUEST_LAST_START,
    ARCHIVED_NOTICES,
    RECENT_NOTICES,
    RETAINED_NOTICES,
)

Family = Literal["job", "certificate"]
View = Literal["recent", "archived"]
Notice = JobNoticePreview | CertificateNoticePreview


def selected_ids(records):
    return [record.id for record in records]


def selected_family(family, records):
    model = JobNoticePreview if family == "job" else CertificateNoticePreview
    return all(isinstance(record, model) and record.state == "applied" for record in records)


class NoticeArchiveCounts(ClosedModel):
    family: Family
    notice_count: int = Field(ge=0, le=RETAINED_NOTICES, strict=True)
    recent_count: int = Field(ge=0, le=RECENT_NOTICES, strict=True)
    archived_count: int = Field(ge=0, le=ARCHIVED_NOTICES, strict=True)
    last_changed_at: AwareDatetime | None

    @model_validator(mode="after")
    def coherent(self):
        if self.recent_count + self.archived_count != self.notice_count or (self.notice_count == 0) != (
            self.last_changed_at is None
        ):
            raise ValueError("Unverified notice counts.")
        return self


class NoticeArchiveState(NoticeArchiveCounts):
    checked_at: AwareDatetime

    @model_validator(mode="after")
    def current_time(self):
        if self.last_changed_at and self.last_changed_at > self.checked_at:
            raise ValueError("The saved notice chronology is unverified.")
        return self


class NoticeArchiveRequest(ClosedModel):
    revision: int = Field(ge=0, le=ARCHIVED_NOTICES, strict=True)
    notice_ids: list[RecordId] = Field(min_length=1, max_length=20)

    @model_validator(mode="after")
    def unique_selection(self):
        if len(set(self.notice_ids)) != len(self.notice_ids):
            raise ValueError("Choose distinct saved notices.")
        return self


class NoticeArchiveResult(ClosedModel):
    id: RecordId
    family: Family
    notice_ids: list[RecordId] = Field(min_length=1, max_length=20)
    changed_at: AwareDatetime
    after: NoticeArchiveCounts

    @model_validator(mode="after")
    def coherent(self):
        if (
            self.after.family != self.family
            or self.after.last_changed_at != self.changed_at
            or len(set(self.notice_ids)) != len(self.notice_ids)
            or self.after.archived_count < len(self.notice_ids)
        ):
            raise ValueError("The saved archive outcome is unverified.")
        return self


def result_matches(original, result):
    return (
        result.id == original.id
        and result.family == original.family
        and result.notice_ids == selected_ids(original.records)
        and result.after.notice_count == original.before.notice_count
        and result.after.recent_count == original.before.recent_count - len(original.records)
        and result.after.archived_count == original.before.archived_count + len(original.records)
        and original.created_at <= result.changed_at < original.expires_at
    )


class NoticeArchivePreview(ClosedModel):
    id: RecordId
    family: Family
    before: NoticeArchiveCounts
    records: list[Notice] = Field(min_length=1, max_length=20)
    created_at: AwareDatetime
    expires_at: AwareDatetime
    state: Literal["preview", "applied", "expired"] = "preview"
    result: NoticeArchiveResult | None = None

    @model_validator(mode="after")
    def coherent(self):
        identifiers = selected_ids(self.records)
        if (
            self.before.family != self.family
            or not selected_family(self.family, self.records)
            or len(set(identifiers)) != len(identifiers)
            or len(identifiers) > self.before.recent_count
            or self.before.archived_count + len(identifiers) > ARCHIVED_NOTICES
            or self.expires_at - self.created_at != timedelta(minutes=2)
            or self.before.last_changed_at is None
            or self.created_at < self.before.last_changed_at
            or any(record.result.evaluated_at > self.created_at for record in self.records)
            or (self.state == "applied") != (self.result is not None)
            or (self.result is not None and not result_matches(self, self.result))
        ):
            raise ValueError("The archive snapshot is not exactly bound.")
        return self


class NoticeArchiveCandidates(ClosedModel):
    family: Family
    view: View
    records: list[Notice] = Field(max_length=20)
    start: int = Field(ge=0, le=ARCHIVE_LAST_START)
    next_start: int
    limited: bool
    checked_at: AwareDatetime

    @model_validator(mode="after")
    def coherent(self):
        if not selected_family(self.family, self.records):
            raise ValueError("Wrong saved notice family.")
        return self


class NoticeArchiveHistory(ClosedModel):
    family: Family
    records: list[NoticeArchivePreview] = Field(max_length=20)
    start: int = Field(ge=0, le=ARCHIVE_LAST_START)
    next_start: int
    limited: bool
    checked_at: AwareDatetime


class NoticeArchiveAttempt(ClosedModel):
    id: RecordId
    family: Family
    requested_at: AwareDatetime
    proposal: NoticeArchivePreview
    outcome: NoticeArchivePreview | None = None
    limited: bool = False

    @model_validator(mode="after")
    def coherent(self):
        original = self.proposal
        if (
            self.id != original.id
            or self.family != original.family
            or original.state != "preview"
            or original.result is not None
            or not original.created_at <= self.requested_at < original.expires_at
            or (
                self.outcome is not None
                and (
                    self.limited
                    or self.outcome.state != "applied"
                    or self.outcome.model_copy(update={"state": "preview", "result": None}) != original
                    or self.outcome.result.changed_at < self.requested_at
                )
            )
        ):
            raise ValueError("The request outcome is not correlated.")
        return self


class NoticeArchiveAttempts(ClosedModel):
    family: Family
    records: list[NoticeArchiveAttempt] = Field(max_length=20)
    start: int = Field(ge=0, le=ARCHIVE_REQUEST_LAST_START)
    next_start: int
    limited: bool
    checked_at: AwareDatetime
