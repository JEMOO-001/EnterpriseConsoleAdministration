"""Bounded retained metric captures; capture time is separate from native observation time."""

from datetime import UTC, datetime, timedelta
from typing import Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_serializer,
    model_validator,
)

from app.agent.models import (
    CpuMeasurement,
    DiskLatencyMeasurement,
    IisPoolTelemetry,
    MemoryMeasurement,
    NetworkInterfaceMeasurement,
    RestartIndicatorMeasurement,
    SystemHandleMeasurement,
    pool_aliases_disjoint,
)
from app.monitoring.hosts.database_models import DatabaseEngine, DatabaseMetric, DatabaseSourceRef
from app.monitoring.hosts.host_clock_models import MAX_POST_RECEIPT_US, HostClockObservation, micros
from app.monitoring.hosts.host_models import POOL_SAMPLE_SKEW_SECONDS
from app.monitoring.metrics.metric_collector_models import MetricCollectionKind, MetricCollectionPlan

CAPTURE_SELECTION_NOTE = (
    "The half-open UTC hour selects Console capture timestamps, not native observation timestamps. "
    "A capture in this hour does not establish that its native evidence was observed in this hour."
)
CAPTURE_RETENTION_NOTE = (
    "Only retained private snapshots for the current configured source are shown: at most 14 days, "
    "80 snapshots per account and kind, and 1000 per Portal and kind. Caps can shorten history; "
    "an empty or populated hour does not establish complete coverage."
)
CAPTURE_INTERPRETATION_NOTE = (
    "Snapshots are independent observations. Missing values remain unknown, never zero. "
    "Counters must not be summed; no rates, continuity, health verdict, correlation or cause is inferred."
)


class MetricCaptureHistoryRequest(MetricCollectionPlan):
    hour_start: AwareDatetime

    @field_validator("hour_start")
    @classmethod
    def aligned_utc_hour(cls, value: datetime) -> datetime:
        if value.utcoffset() != timedelta(0) or value.minute or value.second or value.microsecond:
            raise ValueError("Choose an aligned UTC capture hour.")
        return value.astimezone(UTC)


def completed_capture_hour(query: MetricCaptureHistoryRequest, now: datetime) -> MetricCaptureHistoryRequest:
    """Revalidate copied/constructed inputs at every admission after a possible wait."""
    try:
        if not isinstance(query, MetricCaptureHistoryRequest):
            raise ValueError("A typed metric capture selection is required.")
        query = MetricCaptureHistoryRequest.model_validate(query.model_dump(warnings=False))
        if (
            not isinstance(now, datetime)
            or now.tzinfo is None
            or now.utcoffset() != timedelta(0)
            or query.hour_start + timedelta(hours=1) > now
            or query.hour_start < now - timedelta(days=14)
        ):
            raise ValueError("The capture hour must be complete and retained.")
        return query
    except (ValidationError, ValueError, TypeError, OverflowError, AttributeError):
        raise ValueError(
            "Choose a completed aligned UTC metric capture hour within the last 14 days."
        ) from None


class CaptureModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)


class MetricCaptureWindows(CaptureModel):
    checked_at: AwareDatetime
    cpu: CpuMeasurement
    memory: MemoryMeasurement
    # Snapshots retained before network evidence existed project an empty tuple.
    network: tuple[NetworkInterfaceMeasurement, ...] = Field(default=(), max_length=8)
    # Latency aliases are their own namespace; disk-capacity IDs are still never projected.
    disk_latency: tuple[DiskLatencyMeasurement, ...] = Field(default=(), max_length=8)
    # Snapshots retained before handle evidence existed, or without it, project null (unreported).
    handles: SystemHandleMeasurement | None = None
    # Likewise null (unreported) for snapshots without restart evidence.
    restart_indicators: RestartIndicatorMeasurement | None = None


class MetricCaptureSnapshot(CaptureModel):
    id: str = Field(pattern=r"^[a-f0-9]{32}$")
    collected_at: AwareDatetime
    checked_at: AwareDatetime
    sampled_at: AwareDatetime | None
    availability: Literal["available", "partial", "setup_required", "unavailable"]
    source_complete: bool
    database_metrics: list[DatabaseMetric] = Field(default_factory=list, max_length=32)
    database_engine: DatabaseEngine | None = None
    database_scope: Literal["connected_database", "instance_current_container"] | None = None
    stats_reset_at: AwareDatetime | None = None
    windows: MetricCaptureWindows | None = None
    # Host captures only; null for database captures and for snapshots retained before this field.
    clock: HostClockObservation | None = None
    # Host captures only, with the labels captured at read time; absent when unreported or earlier.
    iis_pools: IisPoolTelemetry | None = None

    @model_serializer(mode="wrap")
    def omit_unreported_pools(self, handler):
        # Captures without pool evidence keep their earlier public shape.
        data = handler(self)
        if isinstance(data, dict) and self.iis_pools is None:
            data.pop("iis_pools", None)
        return data

    @model_validator(mode="after")
    def represented_pool_evidence(self) -> "MetricCaptureSnapshot":
        pools = self.iis_pools
        if pools is None:
            return self
        if self.database_metrics or self.database_engine or self.database_scope or self.stats_reset_at:
            raise ValueError("Database captures carry no application pool evidence.")
        # Only the aliases this projection still represents; withheld disks and files stay withheld.
        if self.windows is not None and not pool_aliases_disjoint(
            pools, (item.resource_id for item in (*self.windows.network, *self.windows.disk_latency))
        ):
            raise ValueError("Projected pool aliases must differ from projected Windows aliases.")
        # Pools exist only beside an accepted native sample and stay within its nested report skew.
        if (
            self.sampled_at is None
            or abs((pools.checked_at - self.sampled_at).total_seconds()) > POOL_SAMPLE_SKEW_SECONDS
        ):
            raise ValueError("The projected pool evidence contradicts its capture.")
        return self

    @model_validator(mode="after")
    def represented_clock_carrier(self) -> "MetricCaptureSnapshot":
        """The complete stored carrier was validated before projection; these are the
        invariants this narrower projection can still represent (it has no failure code)."""
        clock = self.clock
        if clock is None:
            return self
        if self.database_metrics or self.database_engine or self.database_scope or self.stats_reset_at:
            raise ValueError("Database captures carry no host clock observation.")
        if clock.reason == "no_validated_response":
            consistent = (
                self.sampled_at is None
                and self.windows is None
                and self.iis_pools is None
                and self.availability in ("setup_required", "unavailable")
                and not self.source_complete
            )
        elif clock.native_sample == "accepted":
            consistent = self.sampled_at is not None
        else:
            consistent = (
                self.sampled_at is None
                and self.windows is None
                and self.iis_pools is None
                and self.availability == "unavailable"
                and not self.source_complete
            )
        # Represented status pairing: only complete source evidence is "available".
        consistent = consistent and self.source_complete == (self.availability == "available")
        if consistent and clock.outcome == "bounded":
            consistent = 0 <= micros(self.checked_at - clock.console_received_at) <= MAX_POST_RECEIPT_US
        if not consistent:
            raise ValueError("The projected clock observation contradicts its capture.")
        return self


class MetricCaptureHistory(CaptureModel):
    kind: MetricCollectionKind
    source: DatabaseSourceRef
    hour_start: AwareDatetime
    hour_end: AwareDatetime
    checked_at: AwareDatetime
    selection_axis: Literal["collected_at"] = "collected_at"
    coverage: Literal["not_established"] = "not_established"
    snapshots: list[MetricCaptureSnapshot] = Field(default_factory=list, max_length=80)
    interpretation: tuple[
        Literal[CAPTURE_SELECTION_NOTE],
        Literal[CAPTURE_RETENTION_NOTE],
        Literal[CAPTURE_INTERPRETATION_NOTE],
    ] = (CAPTURE_SELECTION_NOTE, CAPTURE_RETENTION_NOTE, CAPTURE_INTERPRETATION_NOTE)

    @model_validator(mode="after")
    def host_only_clock(self) -> "MetricCaptureHistory":
        # A database capture may have no database metadata; the outer kind still decides.
        if self.kind != "host" and any(snapshot.clock is not None for snapshot in self.snapshots):
            raise ValueError("Only host captures carry a clock observation.")
        # Likewise pool evidence, even without database metadata or a clock.
        if self.kind != "host" and any(snapshot.iis_pools is not None for snapshot in self.snapshots):
            raise ValueError("Only host captures carry application pool evidence.")
        return self
