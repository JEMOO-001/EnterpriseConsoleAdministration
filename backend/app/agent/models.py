"""Allowlisted read-only agent contracts; source text never belongs in these models."""

from datetime import datetime, timezone
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, computed_field, field_validator

OpaqueResourceId = Annotated[str, Field(pattern=r"^resource-[0-9a-f]{8,32}$")]
ByteCount = Annotated[int, Field(strict=True, ge=0, le=2**64 - 1)]
Completeness = Literal["complete", "partial", "unavailable"]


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


class WindowsTelemetry(CheckedModel):
    cpu: CpuMeasurement
    memory: MemoryMeasurement
    disks: Annotated[tuple[DiskMeasurement, ...], Field(max_length=16)] = ()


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


class AgentTelemetry(CheckedModel):
    windows: WindowsTelemetry | None = None
    iis: IisTelemetry | None = None


def issues(*codes: IssueCode) -> tuple[AgentIssue, ...]:
    """Deduplicate fixed codes without retaining exception or input strings."""
    return tuple(AgentIssue(code=code) for code in dict.fromkeys(codes))
