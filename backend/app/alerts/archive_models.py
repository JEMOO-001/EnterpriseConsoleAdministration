"""Closed private archive contracts; moving history never means health recovery."""

from typing import Annotated, Literal

from pydantic import AwareDatetime, Field

from app.alerts.models import ARCHIVED_PER_POLICY, ClosedModel, Probe, RecordId, Revision


class ArchiveRequest(ClosedModel):
    probe: Probe
    revision: Revision


class ArchiveResult(ClosedModel):
    id: RecordId
    probe: Probe
    revision: Revision
    archived_at: AwareDatetime
    event_ids: list[RecordId] = Field(min_length=1, max_length=100)
    moved_count: Annotated[int, Field(ge=1, le=100)]
    retained_evaluations: Annotated[int, Field(ge=0, le=101)]
    archived_evaluations: Annotated[int, Field(ge=1, le=ARCHIVED_PER_POLICY)]


class ArchivePreview(ClosedModel):
    id: RecordId
    probe: Probe
    revision: Revision
    created_at: AwareDatetime
    expires_at: AwareDatetime
    event_ids: list[RecordId] = Field(min_length=1, max_length=100)
    retained_evaluations: Annotated[int, Field(ge=1, le=101)]
    archived_evaluations: Annotated[int, Field(ge=0, le=ARCHIVED_PER_POLICY)]
    active_alert: RecordId | None
    latest_event_id: RecordId
    state: Literal["preview", "applied", "expired"] = "preview"
    result: ArchiveResult | None = None
