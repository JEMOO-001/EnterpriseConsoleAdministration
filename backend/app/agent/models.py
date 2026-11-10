"""Allowlisted read-only agent contracts; source text never belongs in these models."""

from collections.abc import Iterable
from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    computed_field,
    field_validator,
    model_serializer,
    model_validator,
)

U64_MAX = 2**64 - 1
U32_MAX = 2**32 - 1
OpaqueResourceId = Annotated[str, Field(pattern=r"^resource-[0-9a-f]{8,32}$")]
ByteCount = Annotated[int, Field(strict=True, ge=0, le=U64_MAX)]
Completeness = Literal["complete", "partial", "unavailable"]


def _canonical_u64_text(value: str) -> str:
    # Independent of the pattern engine: ASCII digits only, no sign, padding or leading zero.
    if not value.isascii() or not value.isdecimal() or str(int(value)) != value or int(value) > U64_MAX:
        raise ValueError("A canonical unsigned 64-bit counter is required.")
    return value


# Exact decimal text; JSON numbers cannot preserve unsigned 64-bit values in browsers.
NetworkCounter = Annotated[
    str,
    StringConstraints(strict=True, max_length=20, pattern=r"^(0|[1-9][0-9]{0,19})$"),
    AfterValidator(_canonical_u64_text),
]


class IssueCode(StrEnum):
    PLATFORM_UNSUPPORTED = "platform_unsupported"
    CPU_SCOPE_UNSUPPORTED = "cpu_scope_unsupported"
    SOURCE_UNAVAILABLE = "source_unavailable"
    FIRST_CPU_SAMPLE = "first_cpu_sample"
    INVALID_CPU_SAMPLE = "invalid_cpu_sample"
    STALE_CPU_SAMPLE = "stale_cpu_sample"
    INVALID_MEMORY_SAMPLE = "invalid_memory_sample"
    INVALID_DISK_SAMPLE = "invalid_disk_sample"
    FILE_REJECTED = "file_rejected"
    INVALID_ENCODING = "invalid_encoding"
    MISSING_FIELDS = "missing_fields"
    MALFORMED_ROW = "malformed_row"
    MISSING_VALUE = "missing_value"
    INPUT_LIMIT = "input_limit"
    RECORD_LIMIT = "record_limit"
    FILE_CHANGED = "file_changed"
    INVALID_NETWORK_SAMPLE = "invalid_network_sample"
    NETWORK_INTERFACE_UNSUPPORTED = "network_interface_unsupported"
    FIRST_DISK_LATENCY_SAMPLE = "first_disk_latency_sample"
    STALE_DISK_LATENCY_SAMPLE = "stale_disk_latency_sample"
    SHORT_DISK_LATENCY_INTERVAL = "short_disk_latency_interval"
    DISK_LATENCY_COUNTER_RESET = "disk_latency_counter_reset"
    DISK_LATENCY_TIMING_INCOHERENT = "disk_latency_timing_incoherent"
    VOLUME_IDENTITY_CHANGED = "volume_identity_changed"
    NO_COMPLETED_READS = "no_completed_reads"
    NO_COMPLETED_WRITES = "no_completed_writes"
    INVALID_DISK_LATENCY_SAMPLE = "invalid_disk_latency_sample"
    DISK_LATENCY_UNSUPPORTED = "disk_latency_unsupported"
    INVALID_HANDLE_SAMPLE = "invalid_handle_sample"
    RESTART_INDICATOR_ACCESS_DENIED = "restart_indicator_access_denied"
    INVALID_RESTART_INDICATOR_SAMPLE = "invalid_restart_indicator_sample"
    IIS_POOL_NOT_REPORTED = "iis_pool_not_reported"
    IIS_POOL_COUNTER_UNSUPPORTED = "iis_pool_counter_unsupported"
    IIS_POOL_INSTANCE_AMBIGUOUS = "iis_pool_instance_ambiguous"
    IIS_POOL_AMBIGUITY_UNVERIFIED = "iis_pool_ambiguity_unverified"
    IIS_POOL_STATE_UNRECOGNIZED = "iis_pool_state_unrecognized"
    INVALID_IIS_POOL_SAMPLE = "invalid_iis_pool_sample"


_MESSAGES = {
    IssueCode.PLATFORM_UNSUPPORTED: "Native Windows metrics are unavailable on this platform.",
    IssueCode.CPU_SCOPE_UNSUPPORTED: "CPU utilization is unavailable on hosts with multiple processor groups.",
    IssueCode.SOURCE_UNAVAILABLE: "The configured source could not be read.",
    IssueCode.FIRST_CPU_SAMPLE: "CPU utilization needs a second valid sample.",
    IssueCode.INVALID_CPU_SAMPLE: "CPU counters or sample interval are invalid.",
    IssueCode.STALE_CPU_SAMPLE: "The CPU sample interval exceeds the configured limit.",
    IssueCode.INVALID_MEMORY_SAMPLE: "Memory counters are invalid.",
    IssueCode.INVALID_DISK_SAMPLE: "Disk counters are invalid.",
    IssueCode.FILE_REJECTED: "The configured file did not satisfy the trusted file boundary.",
    IssueCode.INVALID_ENCODING: "Some input could not be decoded as UTF-8.",
    IssueCode.MISSING_FIELDS: "A required W3C field is missing or ambiguous.",
    IssueCode.MALFORMED_ROW: "Some W3C records could not be parsed.",
    IssueCode.MISSING_VALUE: "Some W3C numeric values are missing or invalid.",
    IssueCode.INPUT_LIMIT: "The configured input bound was reached; evidence is incomplete.",
    IssueCode.RECORD_LIMIT: "Only the latest records within the scanned input are retained.",
    IssueCode.FILE_CHANGED: "The file changed during reading; evidence is incomplete.",
    IssueCode.INVALID_NETWORK_SAMPLE: "Network interface counters or identity are invalid.",
    IssueCode.NETWORK_INTERFACE_UNSUPPORTED: "The configured interface type does not report usable counters.",
    IssueCode.FIRST_DISK_LATENCY_SAMPLE: "Disk latency needs a second valid sample of the same volume.",
    IssueCode.STALE_DISK_LATENCY_SAMPLE: (
        "The disk latency sample interval exceeds the configured limit; a new baseline was started."
    ),
    IssueCode.SHORT_DISK_LATENCY_INTERVAL: (
        "The disk latency sample interval is shorter than one second; the earlier baseline is kept."
    ),
    IssueCode.DISK_LATENCY_COUNTER_RESET: (
        "Disk latency counters decreased or were inconsistent; a new baseline was started."
    ),
    IssueCode.DISK_LATENCY_TIMING_INCOHERENT: (
        "Native disk counter timestamps did not advance; a new baseline was started."
    ),
    IssueCode.VOLUME_IDENTITY_CHANGED: (
        "The configured volume's native identity changed; latency continuity is not claimed."
    ),
    IssueCode.NO_COMPLETED_READS: "No read operations completed in the observed window; read latency is unknown.",
    IssueCode.NO_COMPLETED_WRITES: (
        "No write operations completed in the observed window; write latency is unknown."
    ),
    IssueCode.INVALID_DISK_LATENCY_SAMPLE: "Disk latency counters or sample timing are invalid.",
    IssueCode.DISK_LATENCY_UNSUPPORTED: (
        "The configured volume does not report the expected native latency counter type."
    ),
    IssueCode.INVALID_HANDLE_SAMPLE: "The native system handle count is invalid.",
    IssueCode.RESTART_INDICATOR_ACCESS_DENIED: (
        "The agent account was denied read access to this fixed restart indicator; its state is unknown."
    ),
    IssueCode.INVALID_RESTART_INDICATOR_SAMPLE: "The native restart indicator result is invalid.",
    IssueCode.IIS_POOL_NOT_REPORTED: (
        "The counter provider did not report this configured application pool at this read; "
        "its existence and state are not inferred."
    ),
    IssueCode.IIS_POOL_COUNTER_UNSUPPORTED: (
        "The application pool counter did not report the accepted native raw counter type."
    ),
    IssueCode.IIS_POOL_INSTANCE_AMBIGUOUS: (
        "A second provider instance with this configured pool name was reported; both values are withheld."
    ),
    IssueCode.IIS_POOL_AMBIGUITY_UNVERIFIED: (
        "A second provider instance with this configured pool name could not be ruled out; "
        "this value is withheld."
    ),
    IssueCode.IIS_POOL_STATE_UNRECOGNIZED: (
        "The native application pool state code is outside the accepted fixed mapping; the state is unknown."
    ),
    IssueCode.INVALID_IIS_POOL_SAMPLE: "The native application pool counter result is invalid.",
}


class SafeModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False, revalidate_instances="always")


class AgentIssue(SafeModel):
    code: IssueCode

    @computed_field
    @property
    def message(self) -> str:
        return _MESSAGES[self.code]


class EvidenceState(SafeModel):
    completeness: Completeness
    issues: Annotated[tuple[AgentIssue, ...], Field(max_length=16)] = ()


class CheckedModel(SafeModel):
    checked_at: AwareDatetime

    @field_validator("checked_at")
    @classmethod
    def utc_checked_at(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)


class CpuMeasurement(EvidenceState):
    utilization_percent: Annotated[float | None, Field(ge=0, le=100)] = None
    window_seconds: Annotated[float | None, Field(gt=0, le=3600)] = None
    unit: Literal["percent"] = "percent"


class MemoryMeasurement(EvidenceState):
    total_bytes: ByteCount | None = None
    available_bytes: ByteCount | None = None
    used_bytes: ByteCount | None = None
    unit: Literal["bytes"] = "bytes"


class DiskMeasurement(EvidenceState):
    resource_id: OpaqueResourceId
    total_bytes: ByteCount | None = None
    free_bytes: ByteCount | None = None
    used_bytes: ByteCount | None = None
    unit: Literal["bytes"] = "bytes"


class NetworkInterfaceMeasurement(EvidenceState):
    """Native cumulative counters for one configured alias; reset time and lifetime are unknown."""

    completeness: Literal["complete", "unavailable"]
    resource_id: OpaqueResourceId
    received_bytes: NetworkCounter | None = None
    sent_bytes: NetworkCounter | None = None
    receive_error_packets: NetworkCounter | None = None
    transmit_error_packets: NetworkCounter | None = None
    receive_discard_packets: NetworkCounter | None = None
    transmit_discard_packets: NetworkCounter | None = None
    counter_semantics: Literal["native_cumulative_counter"] = "native_cumulative_counter"

    @model_validator(mode="after")
    def consistent_evidence(self) -> "NetworkInterfaceMeasurement":
        values = (
            self.received_bytes,
            self.sent_bytes,
            self.receive_error_packets,
            self.transmit_error_packets,
            self.receive_discard_packets,
            self.transmit_discard_packets,
        )
        if self.completeness == "complete" and (self.issues or any(value is None for value in values)):
            raise ValueError("Complete network evidence requires every counter and no issue.")
        if self.completeness == "unavailable" and (
            not self.issues or any(value is not None for value in values)
        ):
            raise ValueError("Unavailable network evidence has fixed issues and no counters.")
        return self


# Each state has its own fixed reasons; a known global code is not enough on this component.
DISK_LATENCY_UNAVAILABLE_REASONS = frozenset(
    {
        IssueCode.PLATFORM_UNSUPPORTED,
        IssueCode.SOURCE_UNAVAILABLE,
        IssueCode.INVALID_DISK_LATENCY_SAMPLE,
        IssueCode.DISK_LATENCY_UNSUPPORTED,
        IssueCode.VOLUME_IDENTITY_CHANGED,
    }
)
DISK_LATENCY_BASELINE_REASONS = frozenset(
    {
        IssueCode.FIRST_DISK_LATENCY_SAMPLE,
        IssueCode.STALE_DISK_LATENCY_SAMPLE,
        IssueCode.SHORT_DISK_LATENCY_INTERVAL,
        IssueCode.DISK_LATENCY_COUNTER_RESET,
        IssueCode.DISK_LATENCY_TIMING_INCOHERENT,
        IssueCode.VOLUME_IDENTITY_CHANGED,
    }
)
MAX_DISK_LATENCY_MS = 3_600_000


class DiskLatencyMeasurement(EvidenceState):
    """Observed native counter-delta mean per completed operation between two agent samples.

    Neither lifetime, physical identity nor coverage of every I/O in the window is established.
    """

    resource_id: OpaqueResourceId
    window_seconds: Annotated[float | None, Field(ge=1, le=3600)] = None
    completed_reads: NetworkCounter | None = None
    completed_writes: NetworkCounter | None = None
    read_latency_ms: Annotated[float | None, Field(ge=0, le=MAX_DISK_LATENCY_MS)] = None
    write_latency_ms: Annotated[float | None, Field(ge=0, le=MAX_DISK_LATENCY_MS)] = None
    unit: Literal["milliseconds"] = "milliseconds"
    latency_semantics: Literal["native_counter_delta_mean"] = "native_counter_delta_mean"

    @model_validator(mode="after")
    def closed_state(self) -> "DiskLatencyMeasurement":
        codes = tuple(issue.code for issue in self.issues)
        values = (
            self.window_seconds,
            self.completed_reads,
            self.completed_writes,
            self.read_latency_ms,
            self.write_latency_ms,
        )
        if self.completeness != "complete" and self.window_seconds is None:
            reasons = (
                DISK_LATENCY_UNAVAILABLE_REASONS
                if self.completeness == "unavailable"
                else DISK_LATENCY_BASELINE_REASONS
            )
            # No-data states: exactly one compatible reason and no numeric value.
            if len(codes) != 1 or codes[0] not in reasons or any(value is not None for value in values):
                raise ValueError("Disk latency without a window has one fixed reason and no values.")
            return self
        if (
            self.completeness == "unavailable"
            or self.window_seconds is None
            or self.completed_reads is None
            or self.completed_writes is None
        ):
            raise ValueError("Windowed disk latency requires a window and both completed-operation counts.")
        expected = []
        for count, latency, code in (
            (self.completed_reads, self.read_latency_ms, IssueCode.NO_COMPLETED_READS),
            (self.completed_writes, self.write_latency_ms, IssueCode.NO_COMPLETED_WRITES),
        ):
            if count == "0":
                if latency is not None:
                    raise ValueError("No completed operations cannot have a latency.")
                expected.append(code)
            elif latency is None:
                raise ValueError("Completed operations require a latency.")
        if self.completeness == "complete" and (expected or codes):
            raise ValueError("Complete disk latency requires both directions and no issue.")
        if self.completeness == "partial" and (not expected or codes != tuple(expected)):
            raise ValueError("Windowed partial disk latency names exactly its idle directions.")
        return self


HANDLE_UNAVAILABLE_REASONS = frozenset(
    {IssueCode.PLATFORM_UNSUPPORTED, IssueCode.SOURCE_UNAVAILABLE, IssueCode.INVALID_HANDLE_SAMPLE}
)


class SystemHandleMeasurement(EvidenceState):
    """One system-wide native open-handle count from a single agent sample.

    A point observation only: no process attribution, window, rate, capacity or threshold.
    """

    completeness: Literal["complete", "unavailable"]
    handle_count: Annotated[int | None, Field(strict=True, ge=0, le=U32_MAX)] = None
    scope: Literal["system"] = "system"
    unit: Literal["handles"] = "handles"
    count_semantics: Literal["native_point_observation"] = "native_point_observation"

    @model_validator(mode="after")
    def closed_state(self) -> "SystemHandleMeasurement":
        codes = tuple(issue.code for issue in self.issues)
        if self.completeness == "complete" and (codes or self.handle_count is None):
            raise ValueError("A complete handle count has a count and no issue.")
        if self.completeness == "unavailable" and (
            len(codes) != 1 or codes[0] not in HANDLE_UNAVAILABLE_REASONS or self.handle_count is not None
        ):
            raise ValueError("An unavailable handle count has one fixed reason and no count.")
        return self


RestartIndicatorName = Literal["component_servicing", "windows_update", "delayed_file_operations"]
# The complete fixed check set, in order; a subset can never claim complete selected-scope evidence.
RESTART_INDICATORS: tuple[RestartIndicatorName, ...] = (
    "component_servicing",
    "windows_update",
    "delayed_file_operations",
)
RESTART_UNKNOWN_REASONS = frozenset(
    {
        IssueCode.PLATFORM_UNSUPPORTED,
        IssueCode.SOURCE_UNAVAILABLE,
        IssueCode.RESTART_INDICATOR_ACCESS_DENIED,
        IssueCode.INVALID_RESTART_INDICATOR_SAMPLE,
    }
)


class RestartIndicatorObservation(EvidenceState):
    """Presence of one fixed local registry location; never its contents, type or size.

    Observed is evidence that the location existed, not proof that a restart is needed.
    Not observed applies only to that location and view at that read; unknown is never negative.
    """

    completeness: Literal["complete", "unavailable"]
    indicator: RestartIndicatorName
    state: Literal["observed", "not_observed", "unknown"]

    @model_validator(mode="after")
    def closed_state(self) -> "RestartIndicatorObservation":
        codes = tuple(issue.code for issue in self.issues)
        if self.completeness == "complete" and (codes or self.state == "unknown"):
            raise ValueError("A known restart indicator is observed or not observed with no issue.")
        if self.completeness == "unavailable" and (
            self.state != "unknown" or len(codes) != 1 or codes[0] not in RESTART_UNKNOWN_REASONS
        ):
            raise ValueError("An unknown restart indicator has one fixed reason.")
        return self


def restart_completeness(indicators: tuple[RestartIndicatorObservation, ...]) -> Completeness:
    """Selected-scope completeness: unknown is never counted as a negative or a known state."""
    known = sum(item.state != "unknown" for item in indicators)
    return "complete" if known == len(indicators) else "unavailable" if known == 0 else "partial"


class RestartIndicatorMeasurement(EvidenceState):
    """Sequential presence checks of the fixed selected locations within one agent sample.

    Not an atomic registry snapshot, a per-check native time, complete restart coverage,
    urgency, health or cause.
    """

    indicators: Annotated[tuple[RestartIndicatorObservation, ...], Field(min_length=3, max_length=3)]
    scope: Literal["agent_host_fixed_local_registry"] = "agent_host_fixed_local_registry"
    coverage: Literal["selected_indicators_only"] = "selected_indicators_only"
    presence_semantics: Literal["sequential_native_presence_checks"] = "sequential_native_presence_checks"

    @model_validator(mode="after")
    def closed_state(self) -> "RestartIndicatorMeasurement":
        if self.issues or tuple(item.indicator for item in self.indicators) != RESTART_INDICATORS:
            raise ValueError("Restart evidence has exactly the fixed indicators in order and no own issue.")
        if self.completeness != restart_completeness(self.indicators):
            raise ValueError("Restart evidence completeness must follow its indicators.")
        return self


class WindowsTelemetry(CheckedModel):
    cpu: CpuMeasurement
    memory: MemoryMeasurement
    disks: Annotated[tuple[DiskMeasurement, ...], Field(max_length=16)] = ()
    network: Annotated[tuple[NetworkInterfaceMeasurement, ...], Field(max_length=8)] = ()
    disk_latency: Annotated[tuple[DiskLatencyMeasurement, ...], Field(max_length=8)] = ()
    # Absent or null is unreported; it does not establish that the reader is disabled.
    handles: SystemHandleMeasurement | None = None
    # Absent or null is unreported, exactly like handles.
    restart_indicators: RestartIndicatorMeasurement | None = None

    @model_serializer(mode="wrap")
    def omit_disabled_network(self, handler):
        # Without configured interfaces, latency volumes, a handle or restart-indicator reader
        # the wire shape stays the earlier shape, so an older Console (extra fields forbidden)
        # keeps accepting this agent.
        data = handler(self)
        if isinstance(data, dict):
            if not self.network:
                data.pop("network", None)
            if not self.disk_latency:
                data.pop("disk_latency", None)
            if self.handles is None:
                data.pop("handles", None)
            if self.restart_indicators is None:
                data.pop("restart_indicators", None)
        return data


class IisRecord(SafeModel):
    resource_id: OpaqueResourceId
    timestamp: AwareDatetime
    duration_ms: Annotated[int | None, Field(strict=True, ge=0, le=2**32 - 1)] = None
    status: Annotated[int | None, Field(strict=True, ge=100, le=599)] = None
    substatus: Annotated[int | None, Field(strict=True, ge=0, le=999)] = None
    win32_status: Annotated[int | None, Field(strict=True, ge=0, le=2**32 - 1)] = None
    symptoms: tuple[
        Literal["http_server_error", "http_access_denied", "http_not_found", "http_timeout", "win32_error"],
        ...,
    ] = ()

    @field_validator("timestamp")
    @classmethod
    def utc_timestamp(cls, value: datetime) -> datetime:
        return value.astimezone(timezone.utc)


class IisFileTelemetry(EvidenceState):
    resource_id: OpaqueResourceId
    bytes_read: Annotated[int, Field(strict=True, ge=0, le=1024 * 1024)] = 0
    rows_seen: Annotated[int, Field(strict=True, ge=0, le=10_000)] = 0
    records: Annotated[tuple[IisRecord, ...], Field(max_length=200)] = ()


class IisTelemetry(CheckedModel):
    files: Annotated[tuple[IisFileTelemetry, ...], Field(max_length=16)] = ()


IisPoolState = Literal[
    "uninitialized",
    "initialized",
    "running",
    "disabling",
    "disabled",
    "shutdown_pending",
    "delete_pending",
    "unknown",
]
_POOL_SHARED_UNKNOWN_REASONS = frozenset(
    {
        IssueCode.PLATFORM_UNSUPPORTED,
        IssueCode.SOURCE_UNAVAILABLE,
        IssueCode.IIS_POOL_NOT_REPORTED,
        IssueCode.IIS_POOL_COUNTER_UNSUPPORTED,
        IssueCode.IIS_POOL_INSTANCE_AMBIGUOUS,
        IssueCode.IIS_POOL_AMBIGUITY_UNVERIFIED,
        IssueCode.INVALID_IIS_POOL_SAMPLE,
    }
)
IIS_POOL_STATE_UNKNOWN_REASONS = _POOL_SHARED_UNKNOWN_REASONS | {IssueCode.IIS_POOL_STATE_UNRECOGNIZED}
IIS_POOL_RECYCLE_UNKNOWN_REASONS = _POOL_SHARED_UNKNOWN_REASONS
MAX_IIS_POOLS = 8
MAX_IIS_POOL_LABEL = 64


def _pool_label(value: str) -> str:
    # Operator-chosen display text: printable, trimmed and bounded; it is not a privacy control.
    if not value.isprintable() or value != value.strip() or not 1 <= len(value) <= MAX_IIS_POOL_LABEL:
        raise ValueError("A printable configured pool label is required.")
    return value


IisPoolLabel = Annotated[
    str,
    StringConstraints(strict=True, min_length=1, max_length=MAX_IIS_POOL_LABEL),
    AfterValidator(_pool_label),
]


def _single_reason(codes: tuple[IssueCode, ...], reasons: frozenset[IssueCode]) -> bool:
    return len(codes) == 1 and codes[0] in reasons


class IisPoolStateObservation(EvidenceState):
    """One reported state under the Console's fixed code mapping; unknown is never a negative."""

    completeness: Literal["complete", "unavailable"]
    state: IisPoolState

    @model_validator(mode="after")
    def closed_state(self) -> "IisPoolStateObservation":
        codes = tuple(issue.code for issue in self.issues)
        if self.completeness == "complete" and (codes or self.state == "unknown"):
            raise ValueError("A known pool state has no issue.")
        if self.completeness == "unavailable" and (
            self.state != "unknown" or not _single_reason(codes, IIS_POOL_STATE_UNKNOWN_REASONS)
        ):
            raise ValueError("An unknown pool state has one fixed reason.")
        return self


class IisPoolRecycleObservation(EvidenceState):
    """One native point count; zero is an observed zero. No rate, delta or reset time is inferred."""

    completeness: Literal["complete", "unavailable"]
    recycles: Annotated[int | None, Field(strict=True, ge=0, le=U32_MAX)] = None

    @model_validator(mode="after")
    def closed_state(self) -> "IisPoolRecycleObservation":
        codes = tuple(issue.code for issue in self.issues)
        if self.completeness == "complete" and (codes or self.recycles is None):
            raise ValueError("A known recycle count has a count and no issue.")
        if self.completeness == "unavailable" and (
            self.recycles is not None or not _single_reason(codes, IIS_POOL_RECYCLE_UNKNOWN_REASONS)
        ):
            raise ValueError("An unknown recycle count has one fixed reason and no count.")
        return self


def iis_pool_completeness(
    state: IisPoolStateObservation, recycles: IisPoolRecycleObservation
) -> Completeness:
    known = (state.completeness == "complete") + (recycles.completeness == "complete")
    return "complete" if known == 2 else "unavailable" if known == 0 else "partial"


class IisPoolMeasurement(EvidenceState):
    """Two fixed counters for one configured pool name, each admitted or withheld independently.

    The label is configured display text captured with the evidence. selection_semantics names
    the method only; each observation and its fixed issue record what was established.
    """

    resource_id: OpaqueResourceId
    label: IisPoolLabel
    state: IisPoolStateObservation
    recycles: IisPoolRecycleObservation
    count_semantics: Literal["native_point_observation"] = "native_point_observation"
    selection_semantics: Literal["configured_named_counters_with_duplicate_probe"] = (
        "configured_named_counters_with_duplicate_probe"
    )

    @model_validator(mode="after")
    def closed_state(self) -> "IisPoolMeasurement":
        if self.issues or self.completeness != iis_pool_completeness(self.state, self.recycles):
            raise ValueError("Pool completeness follows its two observations and has no own issue.")
        ambiguous = [
            any(issue.code == IssueCode.IIS_POOL_INSTANCE_AMBIGUOUS for issue in item.issues)
            for item in (self.state, self.recycles)
        ]
        if ambiguous[0] != ambiguous[1]:
            raise ValueError("A duplicate pool instance withholds both observations.")
        return self


class IisPoolTelemetry(CheckedModel):
    """checked_at labels the containing agent read; it is not an exact or atomic native time."""

    pools: Annotated[tuple[IisPoolMeasurement, ...], Field(min_length=1, max_length=MAX_IIS_POOLS)]
    scope: Literal["agent_host_local_app_pool_was_counters"] = "agent_host_local_app_pool_was_counters"

    @model_validator(mode="after")
    def distinct_pools(self) -> "IisPoolTelemetry":
        ids = [pool.resource_id for pool in self.pools]
        # Display labels are exactly distinct; they carry no selection or authorization meaning.
        labels = [pool.label for pool in self.pools]
        if len(set(ids)) != len(ids) or len(set(labels)) != len(labels):
            raise ValueError("Pool aliases and labels must be distinct.")
        return self


def pool_aliases_disjoint(pools: IisPoolTelemetry, others: Iterable[str]) -> bool:
    """Pool aliases are their own namespace: never a Windows or IIS file alias."""
    return not {pool.resource_id for pool in pools.pools} & set(others)


class AgentTelemetry(CheckedModel):
    windows: WindowsTelemetry | None = None
    iis: IisTelemetry | None = None
    # Absent or null is unreported; it does not establish that the reader is disabled.
    iis_pools: IisPoolTelemetry | None = None

    @model_validator(mode="after")
    def distinct_pool_namespace(self) -> "AgentTelemetry":
        # Agent output, live parse and retained JSON alike; without pools nothing new applies.
        if self.iis_pools is None:
            return self
        others = [file.resource_id for file in self.iis.files] if self.iis is not None else []
        if self.windows is not None:
            windows = self.windows
            others += [item.resource_id for item in (*windows.disks, *windows.network, *windows.disk_latency)]
        if not pool_aliases_disjoint(self.iis_pools, others):
            raise ValueError("Pool aliases must differ from Windows and IIS file aliases.")
        return self

    @model_serializer(mode="wrap")
    def omit_unconfigured_pools(self, handler):
        # Without a pool reader the wire keeps its earlier shape and key order, so an older
        # Console (extra fields forbidden) keeps accepting this agent.
        data = handler(self)
        if isinstance(data, dict) and self.iis_pools is None:
            data.pop("iis_pools", None)
        return data


def issues(*codes: IssueCode) -> tuple[AgentIssue, ...]:
    """Deduplicate fixed codes without retaining exception or input strings."""
    return tuple(AgentIssue(code=code) for code in dict.fromkeys(codes))
