"""Console side of one nonce-bound agent clock exchange and its exact interval arithmetic."""

import hmac
import logging
import math
import secrets
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from app.agent.clock_protocol import NONCE_HEADER, NONCE_PATTERN, parse_response_time
from app.monitoring.hosts.host_clock_models import (
    MAX_BRACKET_US,
    MAX_POST_RECEIPT_US,
    MAX_SAFE_US,
    MAX_TIMING_DISAGREEMENT_US,
    HostClockObservation,
    HostClockReason,
    NativeSampleState,
    micros,
    unknown_clock,
)

log = logging.getLogger("enterprise_console.monitoring")


def new_clock_nonce() -> str:
    return secrets.token_hex(16)


def bounded_observation(
    *,
    agent_responded_at: datetime,
    sent_at: datetime,
    sent_monotonic: float,
    received_at: datetime,
    received_monotonic: float,
    read_at: datetime,
    native_sample: NativeSampleState,
) -> HostClockObservation:
    """Exact bounds on reported times, or a fixed unknown when admission policy refuses them.

    Incoherent timing is never repaired or padded into a wider interval.
    """
    elapsed = received_monotonic - sent_monotonic
    if not math.isfinite(elapsed) or elapsed < 0:
        return unknown_clock("console_timing_incoherent", native_sample)
    elapsed_us = math.floor(elapsed * 1_000_000)
    wall_us = micros(received_at - sent_at)
    post_receipt_us = micros(read_at - received_at)
    if (
        not 0 <= wall_us <= MAX_BRACKET_US
        or elapsed_us > MAX_BRACKET_US
        or abs(wall_us - elapsed_us) > MAX_TIMING_DISAGREEMENT_US
        or not 0 <= post_receipt_us <= MAX_POST_RECEIPT_US
    ):
        return unknown_clock("console_timing_incoherent", native_sample)
    lower_us = micros(agent_responded_at - received_at)
    upper_us = micros(agent_responded_at - sent_at)
    if abs(lower_us) > MAX_SAFE_US or abs(upper_us) > MAX_SAFE_US:
        return unknown_clock("reported_time_out_of_range", native_sample)
    return HostClockObservation(
        outcome="bounded",
        native_sample=native_sample,
        agent_responded_at=agent_responded_at,
        console_sent_at=sent_at,
        console_received_at=received_at,
        console_elapsed_us=elapsed_us,
        difference_lower_us=lower_us,
        difference_upper_us=upper_us,
    )


class ResponseClockBinding:
    """Per-request nonce and Console bracket. The nonce never leaves this object.

    Local capture faults become a fixed unknown clock; they never affect native evidence.
    """

    def __init__(
        self,
        clock: Callable[[], datetime],
        monotonic: Callable[[], float],
        nonce: Callable[[], str] = new_clock_nonce,
    ) -> None:
        self._clock, self._monotonic = clock, monotonic
        self._failed = False
        self._nonce: str | None = None
        try:
            value = nonce()
            if not isinstance(value, str) or NONCE_PATTERN.fullmatch(value) is None:
                raise ValueError("A fresh bounded nonce is required.")
            self._nonce = value
        except Exception as error:
            log.debug(
                "Host clock nonce exchange failed; no clock for this exchange: %s", type(error).__name__
            )
            # Never fall back to a constant or weak nonce; this exchange simply has no clock.
            self._failed = True
        self._sent: tuple[datetime, float] | None = None
        self._received: tuple[datetime, float] | None = None
        self._reported: datetime | None = None
        self._reason: HostClockReason | None = None

    def request_headers(self) -> dict[str, str]:
        return {NONCE_HEADER: self._nonce} if self._nonce is not None else {}

    def mark_sent(self) -> None:
        self._sent = self._capture()

    def mark_received(self) -> None:
        self._received = self._capture()

    def _capture(self) -> tuple[datetime, float] | None:
        try:
            wall, monotonic = self._clock(), self._monotonic()
            if (
                not isinstance(wall, datetime)
                or wall.utcoffset() != timedelta(0)
                or type(monotonic) not in (int, float)
                or not math.isfinite(monotonic)
            ):
                raise ValueError("Console clock readings are invalid.")
            return wall, float(monotonic)
        except Exception as error:
            log.debug("Console clock reading failed: %s", type(error).__name__)
            self._failed = True
            return None

    def accept_headers(self, nonces: Sequence[str], times: Sequence[str]) -> None:
        """Classify the response pair; never retains raw header text."""
        if not nonces and not times:
            self._reason = "not_reported_by_agent"
            return
        try:
            if (
                self._nonce is None
                or len(nonces) != 1
                or len(times) != 1
                or len(nonces[0]) != 32
                or len(times[0]) != 27
                or not hmac.compare_digest(nonces[0].encode("ascii"), self._nonce.encode("ascii"))
            ):
                raise ValueError("Response clock binding mismatch.")
            self._reported = parse_response_time(times[0])
        except (ValueError, UnicodeEncodeError):
            self._reason, self._reported = "clock_response_invalid", None

    def observe(self, *, read_at: datetime, native_sample: NativeSampleState) -> HostClockObservation:
        if self._failed or self._sent is None or self._received is None:
            return unknown_clock("console_capture_failed", native_sample)
        if self._reason is not None:
            return unknown_clock(self._reason, native_sample)
        if self._reported is None:
            # The response pair was never classified; claim no agent capability either way.
            return unknown_clock("console_capture_failed", native_sample)
        try:
            return bounded_observation(
                agent_responded_at=self._reported,
                sent_at=self._sent[0],
                sent_monotonic=self._sent[1],
                received_at=self._received[0],
                received_monotonic=self._received[1],
                read_at=read_at,
                native_sample=native_sample,
            )
        except (OverflowError, ValueError, TypeError):
            return unknown_clock("console_timing_incoherent", native_sample)
