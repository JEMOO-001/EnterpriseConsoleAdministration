"""Strict current lifecycle markers, independent of retained probe measurements."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, ConfigDict, Field, field_validator, model_validator

from app.performance.probe_models import ServerSourceKey
from app.performance.types import PerformanceModel

LifecycleEventType = Literal["created", "edited", "stopped", "started"]
MAX_LIFECYCLE_EVENTS = 128
MAX_NATIVE_TIMESTAMP_MS = 253_402_300_799_999
_EPOCH = datetime(1970, 1, 1, tzinfo=UTC)
_EVENT_TYPES = frozenset(("created", "edited", "stopped", "started"))
LIFECYCLE_INTERPRETATION = (
    "These are current lifecycle markers reported by the configured service through the signed-in operator's administrative read.",
    "Native event times use Unix epoch milliseconds and are independent of the Console read clock.",
    "Returned events do not establish a complete lifecycle history, uninterrupted operation or a physical Server identity.",
    "No historical probe cohort, component health, another user's access or cause of a performance change is established.",
)
LifecycleInterpretation = Literal[
    "These are current lifecycle markers reported by the configured service through the signed-in operator's administrative read.",
    "Native event times use Unix epoch milliseconds and are independent of the Console read clock.",
    "Returned events do not establish a complete lifecycle history, uninterrupted operation or a physical Server identity.",
    "No historical probe cohort, component health, another user's access or cause of a performance change is established.",
]


def _utc(value: datetime) -> datetime:
    if value.utcoffset() != timedelta(0):
        raise ValueError("Lifecycle observations require UTC timestamps.")
    return value


class ServiceLifecycleEvent(PerformanceModel):
    model_config = ConfigDict(revalidate_instances="always")

    type: LifecycleEventType
    reported_at: AwareDatetime

    @field_validator("reported_at")
    @classmethod
    def native_timestamp(cls, value: datetime) -> datetime:
        value = _utc(value)
        if value < _EPOCH or value.microsecond % 1000:
            raise ValueError("A native lifecycle timestamp requires exact supported epoch milliseconds.")
        return value


class ServiceLifecycleReport(PerformanceModel):
    model_config = ConfigDict(revalidate_instances="always")

    probe: ServerSourceKey
    source: ServerSourceKey
    checked_at: AwareDatetime
    events: Annotated[list[ServiceLifecycleEvent], Field(max_length=MAX_LIFECYCLE_EVENTS)]
    last_modified_at: AwareDatetime | None
    timestamp_basis: Literal["native_unix_milliseconds"] = "native_unix_milliseconds"
    history_coverage: Literal["not_established"] = "not_established"
    physical_continuity: Literal["not_established"] = "not_established"
    interpretation: Annotated[list[LifecycleInterpretation], Field(min_length=4, max_length=4)]

    @field_validator("checked_at", "last_modified_at")
    @classmethod
    def utc_timestamp(cls, value: datetime | None) -> datetime | None:
        return _utc(value) if value is not None else None

    @model_validator(mode="after")
    def fixed_projection(self) -> Self:
        if self.interpretation != list(LIFECYCLE_INTERPRETATION):
            raise ValueError("Current lifecycle markers require their fixed interpretations.")
        if self.last_modified_at is not None and (
            self.last_modified_at < _EPOCH or self.last_modified_at.microsecond % 1000
        ):
            raise ValueError("A native last-modified marker requires exact supported epoch milliseconds.")
        return self


def _native_time(value: object) -> datetime:
    if type(value) is not int or not 0 <= value <= MAX_NATIVE_TIMESTAMP_MS:
        raise ValueError("A native lifecycle timestamp requires bounded integer epoch milliseconds.")
    return _EPOCH + timedelta(milliseconds=value)


def project_service_lifecycle(body: dict) -> tuple[list[ServiceLifecycleEvent], datetime | None]:
    """Project the complete bounded returned list, discarding users and all other extras."""
    if type(body) is not dict:
        raise ValueError("A native lifecycle object is required.")
    rows = body.get("lifecycleinfos")
    if type(rows) is not list or len(rows) > MAX_LIFECYCLE_EVENTS:
        raise ValueError("A bounded native lifecycle list is required.")
    events = []
    for row in rows:
        if type(row) is not dict or type(row.get("type")) is not str or row["type"] not in _EVENT_TYPES:
            raise ValueError("Only supported native lifecycle event types are available.")
        events.append(ServiceLifecycleEvent(type=row["type"], reported_at=_native_time(row.get("timestamp"))))
    last_modified_at = _native_time(body["lastmodified"]) if "lastmodified" in body else None
    return events, last_modified_at
