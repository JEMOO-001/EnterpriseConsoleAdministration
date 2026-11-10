"""Closed reported-clock observation contract; exact integer microseconds, no inferred verdicts."""

from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    PlainSerializer,
    model_serializer,
    model_validator,
)

from app.agent.clock_protocol import response_time_text

# Admission policies only. They decide whether a value is reported; they do not establish
# clock resolution, accuracy, stability or synchronization.
MAX_TIMING_DISAGREEMENT_US = 50_000
MAX_BRACKET_US = 60_000_000
MAX_POST_RECEIPT_US = 60_000_000
# Every bound stays an exact JavaScript integer.
MAX_SAFE_US = 2**53 - 1

HOST_CLOCK_INTERPRETATION = (
    "The interval compares one agent response stamp, bound to this request by a fresh nonce, with "
    "Console UTC clock readings taken before sending and after receiving the complete response. "
    "It assumes both clocks were stable during the exchange and takes reported times at face value; "
    "clock accuracy and resolution, gradual slew, small or compensating steps and the agent's honesty "
    "are not verified. It is not NTP synchronization and establishes no drift, stability, health, "
    "token-error or cause."
)
HostClockReason = Literal[
    "no_validated_response",
    "console_capture_failed",
    "not_reported_by_agent",
    "clock_response_invalid",
    "console_timing_incoherent",
    "reported_time_out_of_range",
]
NativeSampleState = Literal["accepted", "outside_freshness_bounds"]


def _utc(value: datetime) -> datetime:
    return value.astimezone(UTC)


# The fixed six-digit UTC text lets browsers recompute exact microseconds.
ClockTime = Annotated[
    AwareDatetime,
    AfterValidator(_utc),
    PlainSerializer(response_time_text, return_type=str, when_used="json"),
]


def micros(delta: timedelta) -> int:
    """Exact integer microseconds of a datetime difference."""
    return delta // timedelta(microseconds=1)


class HostClockObservation(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        allow_inf_nan=False,
        hide_input_in_errors=True,
        revalidate_instances="always",
    )
    outcome: Literal["bounded", "unknown"]
    reason: HostClockReason | None = None
    # Null only when no strictly validated response exists to classify.
    native_sample: NativeSampleState | None = None
    agent_responded_at: ClockTime | None = None
    console_sent_at: ClockTime | None = None
    console_received_at: ClockTime | None = None
    console_elapsed_us: Annotated[int | None, Field(strict=True, ge=0, le=MAX_BRACKET_US)] = None
    difference_lower_us: Annotated[int | None, Field(strict=True, ge=-MAX_SAFE_US, le=MAX_SAFE_US)] = None
    difference_upper_us: Annotated[int | None, Field(strict=True, ge=-MAX_SAFE_US, le=MAX_SAFE_US)] = None
    unit: Literal["microseconds"] = "microseconds"
    reference: Literal["console_utc_clock"] = "console_utc_clock"
    difference_semantics: Literal["agent_response_stamp_minus_console_request_bracket"] = (
        "agent_response_stamp_minus_console_request_bracket"
    )
    interpretation: Literal[HOST_CLOCK_INTERPRETATION] = HOST_CLOCK_INTERPRETATION

    @model_validator(mode="after")
    def closed_state(self) -> "HostClockObservation":
        values = (
            self.agent_responded_at,
            self.console_sent_at,
            self.console_received_at,
            self.console_elapsed_us,
            self.difference_lower_us,
            self.difference_upper_us,
        )
        if self.reason == "no_validated_response":
            if (
                self.outcome != "unknown"
                or self.native_sample is not None
                or any(v is not None for v in values)
            ):
                raise ValueError("Without a validated response the clock has no sample state or values.")
            return self
        if self.native_sample is None:
            raise ValueError("A validated response records its native sample state.")
        if self.outcome == "unknown":
            if self.reason is None or any(value is not None for value in values):
                raise ValueError("An unknown clock has exactly one fixed reason and no values.")
            return self
        if self.reason is not None or any(value is None for value in values):
            raise ValueError("A bounded clock has every value and no reason.")
        wall = micros(self.console_received_at - self.console_sent_at)
        if (
            not 0 <= wall <= MAX_BRACKET_US
            or abs(wall - self.console_elapsed_us) > MAX_TIMING_DISAGREEMENT_US
            or self.difference_lower_us != micros(self.agent_responded_at - self.console_received_at)
            or self.difference_upper_us != micros(self.agent_responded_at - self.console_sent_at)
        ):
            raise ValueError("Bounded clock values must equal their exact recorded bracket.")
        return self

    @model_serializer(mode="wrap")
    def compact_unknown(self, handler):
        # An unknown observation carries no values, so only its closed state is written;
        # the omitted fields reopen as their null or fixed defaults.
        data = handler(self)
        if self.outcome == "unknown" and isinstance(data, dict):
            return {key: data[key] for key in ("outcome", "reason", "native_sample") if data[key] is not None}
        return data


def unknown_clock(reason: HostClockReason, native_sample: NativeSampleState | None) -> HostClockObservation:
    return HostClockObservation(outcome="unknown", reason=reason, native_sample=native_sample)


NO_VALIDATED_RESPONSE = HostClockObservation(outcome="unknown", reason="no_validated_response")
