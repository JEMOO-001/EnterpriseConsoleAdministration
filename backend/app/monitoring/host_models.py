"""Private backend agent configuration and fixed-scope telemetry responses."""

from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, SecretStr, field_validator, model_validator

from app.agent.models import AgentTelemetry
from app.inventory.targets import TrustedTarget
from app.monitoring.host_clock_models import MAX_POST_RECEIPT_US, HostClockObservation, micros

HostSourceRef = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
NETWORK_INTERPRETATION = (
    "Network values are native cumulative counter observations for explicitly configured interfaces; "
    "reset time and counter lifetime are unknown, and no rates, loss percentages, utilization, "
    "host totals, health or cause are inferred."
)
DISK_LATENCY_INTERPRETATION = (
    "Disk latency values are observed native counter-delta means per operation completed between two "
    "agent samples of an explicitly configured local volume. Unknown covers first, stale, short, reset, "
    "failed, unsupported and idle windows; partial does not mean unhealthy. Matching volume identity and "
    "increasing counters cannot exclude a hidden counter reset or remapping, and no physical-disk identity, "
    "coverage of all I/O, host totals, saturation, health or cause is inferred."
)
HANDLE_INTERPRETATION = (
    "The system handle count is one native point observation of open handles across the agent host, "
    "labelled with its containing agent sample time rather than an exact native call time. An absent or "
    "unknown count was not reported and does not establish a cause. No process ownership, leak, rate, "
    "window, capacity, total across hosts, health or cause is inferred."
)
RESTART_INDICATOR_INTERPRETATION = (
    "Restart indicators are sequential presence checks of three fixed local registry locations in the "
    "agent host's 64-bit view, labelled with the containing agent sample time; they are not an atomic "
    "snapshot. Observed means only that the selected key or value existed: value type, contents and "
    "scheduled operations are not examined, and it is neither proof that a restart is required or "
    "beneficial nor an instruction to restart. Not observed means only that the location was absent at "
    "that read; unknown covers denied, failed, invalid and unsupported reads and is never negative. "
    "Locations can be stale or set by other software, other restart requirements are not covered, and "
    "no urgency, health or cause is inferred."
)
IIS_POOL_INTERPRETATION = (
    "IIS application pool values are two fixed native counters read for explicitly configured local "
    "pool names, labelled with the containing agent read time rather than an exact or atomic native "
    "time. A value is shown only when its named instance was reported and a second same-named instance "
    "was reported absent in the same collection; a reported second instance withholds both values. "
    "State names follow a fixed Console mapping of the native code whose target acceptance is pending. "
    "The recycle total is a point count: no rate, increase, reset time, uptime, HTTP availability, "
    "health or cause is inferred, unknown is never a negative, and a configured label or mapping is not "
    "a verified Web Adaptor or application dependency."
)
# Pool reports must stay within the runtime's nested report skew of their snapshot.
POOL_SAMPLE_SKEW_SECONDS = 30
HostFailure = Literal[
    "NOT_CONFIGURED",
    "TLS_NOT_CONFIGURED",
    "AGENT_AUTH_FAILED",
    "AGENT_HTTP_FAILED",
    "TIMEOUT",
    "CONNECTION_FAILED",
    "INVALID_RESPONSE",
    "RESPONSE_TOO_LARGE",
    "SOURCES_DISABLED",
]


def with_restart_note(notes: tuple[str, ...]) -> tuple[str, ...]:
    """Insert the restart note once, before the final network note when that note is present."""
    if RESTART_INDICATOR_INTERPRETATION in notes:
        return notes
    if notes and notes[-1] == NETWORK_INTERPRETATION:
        return (*notes[:-1], RESTART_INDICATOR_INTERPRETATION, NETWORK_INTERPRETATION)
    return (*notes, RESTART_INDICATOR_INTERPRETATION)


def with_iis_pool_note(notes: tuple[str, ...]) -> tuple[str, ...]:
    """Insert the pool note once, before the final network note when that note is present."""
    if IIS_POOL_INTERPRETATION in notes:
        return notes
    if notes and notes[-1] == NETWORK_INTERPRETATION:
        return (*notes[:-1], IIS_POOL_INTERPRETATION, NETWORK_INTERPRETATION)
    return (*notes, IIS_POOL_INTERPRETATION)


class HostConnectionSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    base_url: str = Field(repr=False, exclude=True)
    read_key: SecretStr = Field(repr=False, exclude=True)

    @field_validator("base_url")
    @classmethod
    def configured_origin(cls, value: str) -> str:
        target = TrustedTarget(value)
        if urlsplit(target.base_url).path:
            raise ValueError("An origin-only configured HTTPS agent target is required.")
        return target.base_url

    @field_validator("read_key")
    @classmethod
    def bounded_separate_key(cls, value: SecretStr) -> SecretStr:
        key = value.get_secret_value()
        if (
            not 32 <= len(key) <= 256
            or not key.isascii()
            or any(ord(char) <= 32 or ord(char) == 127 for char in key)
        ):
            raise ValueError("A bounded separate agent read credential is required.")
        return value


class ConfiguredHostSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    key: HostSourceRef
    connection: HostConnectionSettings | None = Field(default=None, repr=False, exclude=True)


class ConfiguredHostReadGrant(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, hide_input_in_errors=True)
    source: HostSourceRef
    portal_url: str = Field(repr=False)
    username: str = Field(min_length=1, max_length=128, repr=False)

    @field_validator("portal_url")
    @classmethod
    def canonical_portal(cls, value: str) -> str:
        return TrustedTarget(value).base_url

    @field_validator("username")
    @classmethod
    def exact_username(cls, value: str) -> str:
        if not value.isprintable() or value != value.strip():
            raise ValueError("An exact printable agent reader account is required.")
        return value


@dataclass(frozen=True)
class HostActor:
    portal: str
    username: str


class HostSource(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    key: HostSourceRef
    kind: Literal["windows_iis_agent"] = "windows_iis_agent"
    availability: Literal["configured", "setup_required"]
    failure: Literal["NOT_CONFIGURED", "TLS_NOT_CONFIGURED"] | None = None


class HostSourceCatalog(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    sources: tuple[HostSource, ...] = Field(default=(), max_length=16)
    message: Literal["Host sources require explicit backend read grants for the verified Portal account."] = (
        "Host sources require explicit backend read grants for the verified Portal account."
    )


class HostMetricRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)
    source: HostSourceRef


class HostCatalogRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)


class HostMetricResult(BaseModel):
    # Populated by assignment; revalidating instances lets an explicit final model_validate
    # and every containing model run the carrier check below.
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True, revalidate_instances="always")
    source_ref: HostSourceRef
    checked_at: AwareDatetime
    sampled_at: datetime | None = None
    availability: Literal["available", "partial", "setup_required", "unavailable"] = "unavailable"
    complete: bool = False
    failure: HostFailure | None = None
    message: str = "Host telemetry has not been observed."
    provenance: Literal["configured_authenticated_read_only_agent"] = (
        "configured_authenticated_read_only_agent"
    )
    scope: Literal["local_windows_metrics_and_explicit_iis_files"] = (
        "local_windows_metrics_and_explicit_iis_files"
    )
    telemetry: AgentTelemetry | None = None
    # Earlier retained snapshots carry only the first three, four or five notes; all remain valid.
    # The handle and latency notes precede the network note so it keeps its final position.
    # The restart note is never a default: it is added only beside reported restart evidence
    # (see with_restart_note), so failure results keep their bounded size.
    interpretation: tuple[
        Literal[
            "Evidence covers only the configured agent and its explicitly configured sources.",
            "Source completeness does not establish host health, a diagnosis or a historical coverage window.",
            "Missing CPU, memory, disk and IIS values remain unknown; no rates or health thresholds are inferred.",
            HANDLE_INTERPRETATION,
            RESTART_INDICATOR_INTERPRETATION,
            IIS_POOL_INTERPRETATION,
            DISK_LATENCY_INTERPRETATION,
            NETWORK_INTERPRETATION,
        ],
        ...,
    ] = (
        "Evidence covers only the configured agent and its explicitly configured sources.",
        "Source completeness does not establish host health, a diagnosis or a historical coverage window.",
        "Missing CPU, memory, disk and IIS values remain unknown; no rates or health thresholds are inferred.",
        HANDLE_INTERPRETATION,
        DISK_LATENCY_INTERPRETATION,
        NETWORK_INTERPRETATION,
    )
    # Absent (results and snapshots before this field) is not recorded; it is never backfilled.
    clock: HostClockObservation | None = None

    @model_validator(mode="after")
    def pool_sample_timing(self) -> "HostMetricResult":
        # Live and retained carriers alike: pool evidence belongs to this accepted native sample.
        pools = self.telemetry.iis_pools if self.telemetry is not None else None
        if pools is not None and (
            self.sampled_at != self.telemetry.checked_at
            or abs((pools.checked_at - self.telemetry.checked_at).total_seconds()) > POOL_SAMPLE_SKEW_SECONDS
        ):
            raise ValueError("Pool evidence does not belong to this native sample.")
        return self

    @model_validator(mode="after")
    def clock_carrier(self) -> "HostMetricResult":
        clock = self.clock
        if clock is None:
            return self
        if clock.reason == "no_validated_response":
            consistent = (
                self.telemetry is None
                and self.sampled_at is None
                and self.failure not in (None, "SOURCES_DISABLED")
                and self.availability in ("setup_required", "unavailable")
                and not self.complete
            )
        elif clock.native_sample == "accepted":
            consistent = (
                self.telemetry is not None
                and self.sampled_at == self.telemetry.checked_at
                and (
                    self.failure is None
                    and self.availability != "setup_required"
                    or self.failure == "SOURCES_DISABLED"
                    and self.availability == "setup_required"
                    and not self.complete
                )
            )
        else:
            # Only a native freshness failure keeps a clock beside withheld native evidence.
            consistent = (
                self.telemetry is None
                and self.sampled_at is None
                and self.failure == "INVALID_RESPONSE"
                and self.availability == "unavailable"
                and not self.complete
            )
        # Only complete evidence is "available"; every other availability is incomplete.
        consistent = consistent and self.complete == (self.availability == "available")
        if consistent and clock.outcome == "bounded":
            post_receipt = micros(self.checked_at - clock.console_received_at)
            consistent = 0 <= post_receipt <= MAX_POST_RECEIPT_US
        if not consistent:
            raise ValueError("The clock observation contradicts its host result.")
        return self
