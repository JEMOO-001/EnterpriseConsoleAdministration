"""Closed local certificate validity-window notices, never live TLS health."""

from datetime import timedelta
from typing import Literal

from pydantic import AwareDatetime, Field, model_validator

from app.alerts.models import ClosedModel, MaintenanceState
from app.alerts.notices.maintenance_request_models import MaintenanceRequestRecord
from app.alerts.notices.notice_limits import NOTICE_LAST_START, RETAINED_NOTICES
from app.alerts.rules.certificate_models import CertificateEvidence, Identifier, Target
from app.alerts.rules.maintenance_models import MaintenancePreview, MaintenanceRequest, MaintenanceResult
from app.inventory.certificate_expiry import expiry_band

NOTICE_OWNER_LIMIT = 100
NOTICE_GLOBAL_LIMIT = 10_000
REQUEST_OWNER_LIMIT = 125
REQUEST_GLOBAL_LIMIT = 12_500
REQUEST_LAST_START = 120
POLICY = "cert_expiry"
Threshold = Literal["warning", "elevated", "critical"]


def threshold(evidence):
    if evidence.observed_at is None or evidence.valid_from is None or evidence.valid_until is None:
        raise ValueError("Certificate dates are not established.")
    if not evidence.valid_from <= evidence.observed_at < evidence.valid_until:
        raise ValueError("Certificate dates are inconsistent.")
    remaining = evidence.valid_until - evidence.observed_at
    if evidence.band != expiry_band(remaining) or remaining >= timedelta(days=30):
        raise ValueError("No saved expiry notice threshold.")
    return (
        "critical"
        if remaining < timedelta(days=7)
        else "elevated"
        if remaining < timedelta(days=14)
        else "warning"
    )


class CertificateSelection(ClosedModel):
    job_id: Identifier
    snapshot_id: Identifier
    collected_at: AwareDatetime
    evidence: CertificateEvidence
    threshold: Threshold

    @model_validator(mode="after")
    def coherent(self):
        if self.threshold != threshold(self.evidence) or self.collected_at > self.evidence.observed_at:
            raise ValueError("The exact saved certificate evidence is inconsistent.")
        return self


class CertificateNoticeRequest(ClosedModel):
    job_id: Identifier
    target: Target
    revision: int = Field(ge=0, le=RETAINED_NOTICES, strict=True)
    maintenance_revision: int = Field(ge=0, le=200, strict=True)


class CertificateNoticeResult(ClosedModel):
    id: Identifier
    revision: int = Field(ge=1, le=RETAINED_NOTICES, strict=True)
    source: CertificateSelection
    evaluated_at: AwareDatetime
    maintenance_revision: int = Field(ge=0, le=200, strict=True)
    maintenance_window_id: Identifier | None
    suppressed: bool
    inbox: bool

    @model_validator(mode="after")
    def coherent(self):
        if (
            not self.source.evidence.observed_at
            <= self.evaluated_at
            <= self.source.evidence.observed_at + timedelta(minutes=30)
            or self.suppressed != (self.maintenance_window_id is not None)
            or self.inbox == self.suppressed
        ):
            raise ValueError("The private notice outcome is inconsistent.")
        return self


def result_matches(original, result):
    return (
        result.id == original.id
        and result.revision == original.revision + 1
        and result.source == original.source
        and result.maintenance_revision == original.maintenance_revision
        and result.maintenance_window_id == original.maintenance_window_id
        and result.suppressed == original.suppressed
        and original.created_at <= result.evaluated_at < original.expires_at
    )


class CertificateNoticePreview(ClosedModel):
    id: Identifier
    revision: int = Field(ge=0, lt=RETAINED_NOTICES, strict=True)
    source: CertificateSelection
    maintenance_revision: int = Field(ge=0, le=200, strict=True)
    maintenance_window_id: Identifier | None
    suppressed: bool
    created_at: AwareDatetime
    expires_at: AwareDatetime
    state: Literal["preview", "applied", "expired"] = "preview"
    result: CertificateNoticeResult | None = None

    @model_validator(mode="after")
    def coherent(self):
        if (
            self.expires_at - self.created_at != timedelta(minutes=2)
            or not self.source.evidence.observed_at
            <= self.created_at
            <= self.source.evidence.observed_at + timedelta(minutes=30)
            or self.suppressed != (self.maintenance_window_id is not None)
            or (self.state == "applied") != (self.result is not None)
            or (self.result is not None and not result_matches(self, self.result))
        ):
            raise ValueError("The saved certificate notice is not bound to its original.")
        return self


class CertificateMaintenanceState(ClosedModel):
    probe: Literal["cert_expiry"] = POLICY
    revision: int = Field(ge=0, le=RETAINED_NOTICES, strict=True)
    last_evaluation: CertificateNoticeResult | None
    maintenance: MaintenanceState


class CertificatePolicyState(CertificateMaintenanceState):
    recent_notice_count: int | None = Field(default=None, ge=0, le=100, strict=True)
    archived_notice_count: int = Field(default=0, ge=0, le=1000, strict=True)
    checked_at: AwareDatetime

    @model_validator(mode="after")
    def counts_match(self):
        if self.recent_notice_count is None:
            self.recent_notice_count = self.revision - self.archived_notice_count
        if (
            not 0 <= self.recent_notice_count <= 100
            or self.recent_notice_count + self.archived_notice_count != self.revision
        ):
            raise ValueError("Unverified certificate notice counts.")
        return self


class CertificateMaintenanceRequest(MaintenanceRequest):
    probe: Literal["cert_expiry"]


class CertificateMaintenanceResult(MaintenanceResult):
    probe: Literal["cert_expiry"]
    revision: int = Field(ge=0, le=RETAINED_NOTICES, strict=True)


class CertificateMaintenancePreview(MaintenancePreview):
    probe: Literal["cert_expiry"]
    revision: int = Field(ge=0, le=RETAINED_NOTICES, strict=True)
    result: CertificateMaintenanceResult | None = None


class CertificateMaintenanceRequestRecord(MaintenanceRequestRecord):
    family: Literal["cert_maintenance"]
    proposal: CertificateMaintenancePreview
    outcome: CertificateMaintenanceResult | None


class CertificateMaintenanceRequestPage(ClosedModel):
    family: Literal["cert_maintenance"]
    records: list[CertificateMaintenanceRequestRecord] = Field(max_length=20)
    start: int = Field(ge=0, le=1500)
    next_start: int
    limited: bool
    checked_at: AwareDatetime


class CertificateNoticeHistory(ClosedModel):
    records: list[CertificateNoticePreview] = Field(max_length=20)
    start: int = Field(ge=0, le=NOTICE_LAST_START)
    next_start: int
    limited: bool
    checked_at: AwareDatetime


class CertificateNoticeAttempt(ClosedModel):
    id: Identifier
    requested_at: AwareDatetime
    proposal: CertificateNoticePreview
    outcome: CertificateNoticeResult | None = None
    limited: bool = False

    @model_validator(mode="after")
    def coherent(self):
        if (
            self.id != self.proposal.id
            or self.proposal.state != "preview"
            or self.proposal.result is not None
            or not self.proposal.created_at <= self.requested_at < self.proposal.expires_at
            or (
                self.outcome is not None
                and (
                    self.limited
                    or not result_matches(self.proposal, self.outcome)
                    or self.outcome.evaluated_at < self.requested_at
                )
            )
        ):
            raise ValueError("The accepted request is not correlated with its original.")
        return self


class CertificateNoticeAttempts(ClosedModel):
    records: list[CertificateNoticeAttempt] = Field(max_length=20)
    start: int = Field(ge=0, le=REQUEST_LAST_START)
    next_start: int
    limited: bool
    checked_at: AwareDatetime
