"""Closed private incident contracts. Operator assertions never establish health or cause."""

from typing import Annotated, Literal
from unicodedata import category

from pydantic import AwareDatetime, Field, StrictStr, field_validator, model_validator

from app.alerts.models import ClosedModel, Probe, RecordId, Revision

IncidentRevision = Annotated[int, Field(ge=0, le=101, strict=True)]
Action = Literal["create", "note", "resolve"]
Status = Literal["open", "resolved"]


def plain_text(value, multiline=False):
    result = value.strip()
    if not result or any(
        category(char) in ("Cc", "Cf", "Cs") and not (multiline and char in "\n\t") for char in value
    ):
        raise ValueError("Use nonempty plain text without hidden control characters.")
    return result


class IncidentRequest(ClosedModel):
    action: Action
    incident_id: RecordId | None = None
    revision: IncidentRevision
    title: Annotated[StrictStr, Field(min_length=1, max_length=120)] | None = None
    member_ids: list[RecordId] | None = Field(default=None, min_length=1, max_length=10)
    note: Annotated[StrictStr, Field(min_length=1, max_length=1000)] | None = None

    @field_validator("title")
    @classmethod
    def title_text(cls, value):
        return plain_text(value) if value is not None else None

    @field_validator("note")
    @classmethod
    def note_text(cls, value):
        return plain_text(value, True) if value is not None else None

    @model_validator(mode="after")
    def exact_action(self):
        if self.action == "create":
            if (
                self.incident_id is not None
                or self.revision != 0
                or self.title is None
                or not self.member_ids
                or self.note is not None
                or len(set(self.member_ids)) != len(self.member_ids)
            ):
                raise ValueError("Choose a title and unique owned opening IDs.")
        elif (
            self.incident_id is None
            or self.revision < 1
            or self.note is None
            or self.title is not None
            or self.member_ids is not None
        ):
            raise ValueError("Choose the current incident and a plain operator note.")
        return self


class Member(ClosedModel):
    id: RecordId
    verified_opening: bool
    probe: Probe | None = None
    opened_at: AwareDatetime | None = None
    anchor_id: RecordId | None = None
    current_state: Literal["active", "not_current", "unknown"] = "unknown"
    policy_revision: Revision | None = None


class IncidentSummary(ClosedModel):
    id: RecordId
    title: str
    revision: IncidentRevision
    status: Status
    member_count: Annotated[int, Field(ge=1, le=10)]
    created_at: AwareDatetime
    updated_at: AwareDatetime


class IncidentRecord(ClosedModel):
    id: RecordId
    incident_id: RecordId
    revision: IncidentRevision
    action: Action
    status: Status
    changed_at: AwareDatetime
    title: str
    note: str | None
    members: list[Member] = Field(min_length=1, max_length=10)


class IncidentPreview(ClosedModel):
    id: RecordId
    incident_id: RecordId
    revision: IncidentRevision
    action: Action
    proposed_status: Status
    title: str
    note: str | None
    members: list[Member] = Field(min_length=1, max_length=10)
    created_at: AwareDatetime
    expires_at: AwareDatetime
    state: Literal["preview", "applied", "expired"] = "preview"
    result: IncidentRecord | None = None


class IncidentsPage(ClosedModel):
    incidents: list[IncidentSummary] = Field(max_length=20)
    next_start: int
    checked_at: AwareDatetime


class OpeningsPage(ClosedModel):
    members: list[Member] = Field(max_length=20)
    limited: bool
    next_start: int
    checked_at: AwareDatetime


class IncidentDetail(ClosedModel):
    incident: IncidentSummary
    members: list[Member] = Field(min_length=1, max_length=10)
    events: list[IncidentRecord] = Field(max_length=20)
    next_start: int
    checked_at: AwareDatetime
