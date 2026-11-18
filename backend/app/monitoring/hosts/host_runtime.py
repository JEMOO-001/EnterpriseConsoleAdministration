"""Exact actor grants precede configuration and a bounded fixed HTTPS agent read."""

import asyncio
import json
import logging
import re
import ssl
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime

import httpx
from pydantic import ValidationError

from app.agent.clock_protocol import NONCE_HEADER, RESPONSE_TIME_HEADER
from app.agent.models import AgentIssue, AgentTelemetry, EvidenceState
from app.inventory.targets import TrustedTarget
from app.monitoring.hosts.host_clock import ResponseClockBinding, new_clock_nonce
from app.monitoring.hosts.host_clock_models import NO_VALIDATED_RESPONSE, HostClockObservation
from app.monitoring.hosts.host_models import (
    ConfiguredHostReadGrant,
    ConfiguredHostSource,
    HostActor,
    HostConnectionSettings,
    HostFailure,
    HostMetricResult,
    HostSource,
    HostSourceCatalog,
    with_iis_pool_note,
    with_restart_note,
)

log = logging.getLogger("portal_console.monitoring")

_MESSAGES: dict[HostFailure, str] = {
    "NOT_CONFIGURED": "No backend agent connection is configured for this source.",
    "TLS_NOT_CONFIGURED": "A verified backend TLS context is required for this agent source.",
    "AGENT_AUTH_FAILED": "The agent rejected its separate backend read credential.",
    "AGENT_HTTP_FAILED": "The configured agent did not return a successful telemetry response.",
    "TIMEOUT": "Host telemetry inspection stopped at its 10-second total time limit.",
    "CONNECTION_FAILED": "The configured host telemetry agent could not be read.",
    "INVALID_RESPONSE": "The agent response did not match the bounded telemetry contract.",
    "RESPONSE_TOO_LARGE": "The agent response exceeded the telemetry byte limit.",
    "SOURCES_DISABLED": "The agent has no enabled Windows or IIS source evidence.",
}


class HostReadDenied(Exception):
    code = "HOST_READ_DENIED"
    message = "This account is not permitted to read this host telemetry source."


class _HostReadFailure(Exception):
    def __init__(self, code: HostFailure):
        self.code = code
        super().__init__(_MESSAGES[code])


class _SampleTimeRejected(Exception):
    """Only native freshness failed; native evidence is withheld, the bound clock survives."""

    def __init__(self, clock: HostClockObservation, read_at: datetime):
        self.clock, self.read_at = clock, read_at
        super().__init__(_MESSAGES["INVALID_RESPONSE"])


def _incomplete_sections(telemetry: AgentTelemetry) -> list[str]:
    """Fixed section names that are missing or incomplete; no paths or raw errors."""
    sections: list[str] = []
    windows = telemetry.windows
    if windows is None:
        sections.append("Windows not reported")
    elif any(
        state.completeness != "complete"
        for state in (
            windows.cpu,
            windows.memory,
            *windows.disks,
            *windows.network,
            *windows.disk_latency,
            *( (windows.handles,) if windows.handles is not None else ()),
            *( (windows.restart_indicators,) if windows.restart_indicators is not None else ()),
        )
    ):
        sections.append("Windows partial")
    if telemetry.iis is None:
        sections.append("IIS not reported")
    elif not telemetry.iis.files:
        sections.append("no IIS files configured")
    elif any(file.completeness != "complete" for file in telemetry.iis.files):
        sections.append("IIS files partial")
    if telemetry.iis_pools is not None and any(
        pool.completeness != "complete" for pool in telemetry.iis_pools.pools
    ):
        sections.append("application pools partial")
    return sections


class HostMetricRuntime:
    DEADLINE_SECONDS = 10.0
    MAX_RESPONSE_BYTES = 1024 * 1024
    MAX_SAMPLE_AGE_SECONDS = 120
    MAX_CLOCK_SKEW_SECONDS = 30

    def __init__(
        self,
        sources: Sequence[ConfiguredHostSource],
        grants: Sequence[ConfiguredHostReadGrant],
        http: httpx.AsyncClient,
        gate: asyncio.Semaphore,
        *,
        tls_context: ssl.SSLContext | None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        monotonic: Callable[[], float] = time.monotonic,
        nonce: Callable[[], str] = new_clock_nonce,
    ) -> None:
        if len(sources) > 16 or len(grants) > 256:
            raise ValueError("Host source configuration exceeds its bounds.")
        if not all(isinstance(source, ConfiguredHostSource) for source in sources) or not all(
            isinstance(grant, ConfiguredHostReadGrant) for grant in grants
        ):
            raise ValueError("Typed backend host configuration is required.")
        self._sources = {source.key: source for source in sources}
        self._grants = frozenset((grant.portal_url, grant.username, grant.source) for grant in grants)
        if (
            len(self._sources) != len(sources)
            or len(self._grants) != len(grants)
            or any(grant.source not in self._sources for grant in grants)
        ):
            raise ValueError("Host sources and exact read grants must be unique and explicitly configured.")
        self._http, self._gate, self._clock = http, gate, clock
        self._monotonic, self._nonce = monotonic, nonce
        self._admission = asyncio.Semaphore(4)
        self._tls_verified = (
            tls_context is not None
            and tls_context.verify_mode == ssl.CERT_REQUIRED
            and tls_context.check_hostname
        )

    @staticmethod
    def actor(portal: str, username: str) -> HostActor:
        return HostActor(TrustedTarget(portal).base_url, username)

    def _require(self, actor: HostActor, source_ref: str) -> None:
        if (actor.portal, actor.username, source_ref) not in self._grants:
            raise HostReadDenied(HostReadDenied.message)

    def configuration(self, source_ref: str) -> HostConnectionSettings | None:
        """Only the authorized path invokes this credential-bearing lookup."""
        source = self._sources.get(source_ref)
        return source.connection if source is not None else None

    def catalog(self, actor: HostActor, *, confirm: Callable[[], None]) -> HostSourceCatalog:
        confirm()
        visible = []
        for key in sorted(self._sources):
            if (actor.portal, actor.username, key) not in self._grants:
                continue
            self._require(actor, key)
            configured = self._sources[key].connection is not None
            failure = (
                "NOT_CONFIGURED"
                if not configured
                else "TLS_NOT_CONFIGURED"
                if not self._tls_verified
                else None
            )
            visible.append(
                HostSource(
                    key=key, availability="setup_required" if failure else "configured", failure=failure
                )
            )
        confirm()
        return HostSourceCatalog(sources=tuple(visible))

    async def read(
        self, source_ref: str, actor: HostActor, *, confirm: Callable[[], None]
    ) -> HostMetricResult:
        confirm()
        if not isinstance(source_ref, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", source_ref):
            raise ValueError("A configured host source reference is required.")
        self._require(actor, source_ref)
        result = HostMetricResult(source_ref=source_ref, checked_at=self._clock())
        # Populated by assignment from here on; the carrier is revalidated once before exposure.
        result.clock = NO_VALIDATED_RESPONSE
        try:
            async with asyncio.timeout(self.DEADLINE_SECONDS), self._admission, self._gate:
                confirm()
                self._require(actor, source_ref)
                connection = self.configuration(source_ref)
                if connection is None:
                    raise _HostReadFailure("NOT_CONFIGURED")
                if not self._tls_verified:
                    raise _HostReadFailure("TLS_NOT_CONFIGURED")
                confirm()
                binding = ResponseClockBinding(self._clock, self._monotonic, self._nonce)
                telemetry = await self._fetch(connection, confirm, binding)
                now = self._clock()
                # Body consistency first: only a precisely native-freshness failure may keep a clock.
                self._validate_time_consistency(telemetry)
                self._validate_measurements(telemetry)
                if not self._fresh(telemetry, now):
                    raise _SampleTimeRejected(
                        binding.observe(read_at=now, native_sample="outside_freshness_bounds"), now
                    )
                clock = binding.observe(read_at=now, native_sample="accepted")
                result.checked_at, result.sampled_at, result.telemetry = now, telemetry.checked_at, telemetry
                result.clock = clock
                if telemetry.windows is not None and telemetry.windows.restart_indicators is not None:
                    # Only beside reported restart evidence; failure results keep the default notes.
                    result.interpretation = with_restart_note(result.interpretation)
                if telemetry.iis_pools is not None:
                    result.interpretation = with_iis_pool_note(result.interpretation)
                states = self._states(telemetry)
                if not states:
                    result.availability, result.failure, result.message = (
                        "setup_required",
                        "SOURCES_DISABLED",
                        _MESSAGES["SOURCES_DISABLED"],
                    )
                elif all(state.completeness == "unavailable" for state in states):
                    sections = _incomplete_sections(telemetry)
                    result.availability, result.message = (
                        "unavailable",
                        "All configured agent source evidence is unavailable."
                        + (f" {'; '.join(sections)}." if sections else ""),
                    )
                elif (
                    telemetry.windows is None
                    or telemetry.iis is None
                    or not telemetry.iis.files
                    or any(state.completeness != "complete" for state in states)
                ):
                    sections = _incomplete_sections(telemetry)
                    result.availability, result.message = (
                        "partial",
                        "The agent returned partial configured source evidence."
                        + (f" {'; '.join(sections)}." if sections else ""),
                    )
                else:
                    result.availability, result.complete, result.message = (
                        "available",
                        True,
                        "The agent returned complete configured source evidence.",
                    )
        except _SampleTimeRejected as error:
            # Native telemetry and sampled_at stay withheld; the read time completes the bracket.
            # The code stays INVALID_RESPONSE (the carrier requires it for a withheld
            # sample); only the message names freshness as the cause.
            result.checked_at, result.clock = error.read_at, error.clock
            result.failure, result.message = (
                "INVALID_RESPONSE",
                "Agent sample was outside the accepted freshness window.",
            )
            result.availability = "unavailable"
        except _HostReadFailure as error:
            result.failure, result.message = error.code, _MESSAGES[error.code]
            result.availability = (
                "setup_required"
                if error.code in {"NOT_CONFIGURED", "TLS_NOT_CONFIGURED", "AGENT_AUTH_FAILED"}
                else "unavailable"
            )
        except (TimeoutError, httpx.TimeoutException):
            result.failure, result.message = "TIMEOUT", _MESSAGES["TIMEOUT"]
        except Exception as error:
            log.warning(
                "Host metric read failed for source %s: %s", source_ref, type(error).__name__
            )
            # Session/auth errors must outrank source faults at the final confirmation.
            result.failure, result.message = "CONNECTION_FAILED", _MESSAGES["CONNECTION_FAILED"]
        try:
            final: HostMetricResult | None = HostMetricResult.model_validate(result)
        except ValidationError:
            final = None
        # Session and grant failures still outrank an internal contradiction.
        confirm()
        self._require(actor, source_ref)
        if final is None:
            # Never an input error and never a partially checked result; the caller fails closed.
            raise RuntimeError("The host result could not be validated.")
        return final

    async def _fetch(
        self, connection: HostConnectionSettings, confirm: Callable[[], None], binding: ResponseClockBinding
    ) -> AgentTelemetry:
        request = httpx.Request(
            "GET",
            TrustedTarget(connection.base_url).endpoint("v1", "telemetry"),
            headers={
                "X-Agent-Read-Key": connection.read_key.get_secret_value(),
                "Accept": "application/json",
                "Accept-Encoding": "identity",
                **binding.request_headers(),
            },
            extensions={"timeout": {"connect": 10.0, "read": 10.0, "write": 10.0, "pool": 10.0}},
        )
        # A standalone Request avoids merging client/browser cookies or default auth.
        binding.mark_sent()
        response = await self._http.send(request, stream=True, auth=None, follow_redirects=False)
        try:
            confirm()
            if response.status_code in {401, 403}:
                raise _HostReadFailure("AGENT_AUTH_FAILED")
            if response.status_code != 200:
                raise _HostReadFailure("AGENT_HTTP_FAILED")
            if (
                response.headers.get("content-encoding", "identity").lower() not in {"", "identity"}
                or response.headers.get("content-type", "").split(";", 1)[0].strip().lower()
                != "application/json"
            ):
                raise _HostReadFailure("INVALID_RESPONSE")
            length = response.headers.get("content-length")
            if length is not None:
                if not length.isascii() or not length.isdigit() or len(length) > 7:
                    raise _HostReadFailure("INVALID_RESPONSE")
                if int(length) > self.MAX_RESPONSE_BYTES:
                    raise _HostReadFailure("RESPONSE_TOO_LARGE")
            # Clock headers only classify the clock; they never decide native validity.
            binding.accept_headers(
                response.headers.get_list(NONCE_HEADER), response.headers.get_list(RESPONSE_TIME_HEADER)
            )
            data = bytearray()
            async for chunk in response.aiter_raw():
                confirm()
                if len(data) + len(chunk) > self.MAX_RESPONSE_BYTES:
                    raise _HostReadFailure("RESPONSE_TOO_LARGE")
                data.extend(chunk)
            binding.mark_received()
            return self._parse(bytes(data))
        finally:
            await response.aclose()

    @staticmethod
    def _parse(data: bytes) -> AgentTelemetry:
        def unique_object(pairs):
            result = {}
            for name, value in pairs:
                if name in result:
                    raise ValueError("Duplicate agent field.")
                result[name] = value
            return result

        def fixed_issues(state):
            if not isinstance(state, dict):
                raise ValueError("Invalid agent state.")
            for issue in state.get("issues", []):
                if not isinstance(issue, dict) or set(issue) - {"code", "message"}:
                    raise ValueError("Invalid agent issue.")
                typed = AgentIssue.model_validate({"code": issue.get("code")})
                if "message" in issue and issue["message"] != typed.message:
                    raise ValueError("Invalid agent issue message.")
                issue.pop("message", None)

        try:
            body = json.loads(data.decode("utf-8"), object_pairs_hook=unique_object)
            if not isinstance(body, dict):
                raise ValueError("Invalid agent document.")
            windows = body.get("windows")
            if windows is not None:
                fixed_issues(windows.get("cpu"))
                fixed_issues(windows.get("memory"))
                for disk in windows.get("disks", []):
                    fixed_issues(disk)
                for interface in windows.get("network", []):
                    fixed_issues(interface)
                for volume in windows.get("disk_latency", []):
                    fixed_issues(volume)
                # Absent or null is unreported; any present object is strictly revalidated.
                if windows.get("handles") is not None:
                    fixed_issues(windows["handles"])
                restart = windows.get("restart_indicators")
                if restart is not None:
                    fixed_issues(restart)
                    indicators = restart.get("indicators", [])
                    if not isinstance(indicators, list):
                        raise ValueError("Invalid restart indicators.")
                    for indicator in indicators:
                        fixed_issues(indicator)
            iis = body.get("iis")
            if iis is not None:
                for file in iis.get("files", []):
                    fixed_issues(file)
            # Absent or null is unreported; a present report is revalidated with each observation.
            pools = body.get("iis_pools")
            if pools is not None:
                fixed_issues(pools)
                entries = pools.get("pools", [])
                if not isinstance(entries, list):
                    raise ValueError("Invalid application pools.")
                for pool in entries:
                    fixed_issues(pool)
                    fixed_issues(pool.get("state"))
                    fixed_issues(pool.get("recycles"))
            return AgentTelemetry.model_validate_json(json.dumps(body, allow_nan=False), strict=True)
        except (ValueError, TypeError, AttributeError, ValidationError, RecursionError):
            raise _HostReadFailure("INVALID_RESPONSE") from None

    @staticmethod
    def _reports(telemetry: AgentTelemetry) -> list:
        return [
            telemetry,
            *(
                report
                for report in (telemetry.windows, telemetry.iis, telemetry.iis_pools)
                if report is not None
            ),
        ]

    @classmethod
    def _fresh(cls, telemetry: AgentTelemetry, now: datetime) -> bool:
        """Native freshness against the Console clock, separate from internal consistency."""
        return all(
            -cls.MAX_CLOCK_SKEW_SECONDS
            <= (now - report.checked_at).total_seconds()
            <= cls.MAX_SAMPLE_AGE_SECONDS
            for report in cls._reports(telemetry)
        )

    @classmethod
    def _validate_time_consistency(cls, telemetry: AgentTelemetry) -> None:
        if any(
            abs((telemetry.checked_at - report.checked_at).total_seconds()) > cls.MAX_CLOCK_SKEW_SECONDS
            for report in cls._reports(telemetry)
        ):
            raise _HostReadFailure("INVALID_RESPONSE")
        if telemetry.iis is not None and any(
            (record.timestamp - telemetry.iis.checked_at).total_seconds() > cls.MAX_CLOCK_SKEW_SECONDS
            for file in telemetry.iis.files
            for record in file.records
        ):
            raise _HostReadFailure("INVALID_RESPONSE")

    @staticmethod
    def _states(telemetry: AgentTelemetry) -> list[EvidenceState]:
        states = []
        if telemetry.windows is not None:
            windows = telemetry.windows
            # Idle/first/stale latency is honestly partial evidence; partial is not unhealthy.
            states.extend(
                (windows.cpu, windows.memory, *windows.disks, *windows.network, *windows.disk_latency)
            )
            # An unreported handle count is not a configured state; an unavailable one is partial.
            if windows.handles is not None:
                states.append(windows.handles)
            # Likewise for restart indicators; only unknown checks make this state incomplete,
            # while an observed flag is known evidence and never a failure.
            if windows.restart_indicators is not None:
                states.append(windows.restart_indicators)
        if telemetry.iis is not None:
            states.extend(telemetry.iis.files)
        # Each configured pool is one state; an unknown observation makes it incomplete, never negative.
        if telemetry.iis_pools is not None:
            states.extend(telemetry.iis_pools.pools)
        return states

    @classmethod
    def _validate_measurements(cls, telemetry: AgentTelemetry) -> None:
        def reject():
            raise _HostReadFailure("INVALID_RESPONSE")

        for state in cls._states(telemetry):
            if state.completeness == "complete" and state.issues:
                reject()
        # The pool alias namespace is enforced by AgentTelemetry itself, for live and stored reads.
        if telemetry.iis is not None:
            ids = [file.resource_id for file in telemetry.iis.files]
            if len(set(ids)) != len(ids):
                reject()
            for file in telemetry.iis.files:
                if file.completeness == "complete" and any(
                    any(
                        value is None
                        for value in (
                            record.duration_ms,
                            record.status,
                            record.substatus,
                            record.win32_status,
                        )
                    )
                    for record in file.records
                ):
                    reject()
                if (
                    file.completeness == "unavailable"
                    and file.records
                    or len(file.records) > file.rows_seen
                    or any(record.resource_id != file.resource_id for record in file.records)
                ):
                    reject()
                for record in file.records:
                    expected = []
                    if record.status is not None and record.status >= 500:
                        expected.append("http_server_error")
                    if record.status in {401, 403}:
                        expected.append("http_access_denied")
                    if record.status == 404:
                        expected.append("http_not_found")
                    if record.status == 408:
                        expected.append("http_timeout")
                    if record.win32_status is not None and record.win32_status != 0:
                        expected.append("win32_error")
                    if record.symptoms != tuple(expected):
                        reject()
        if telemetry.windows is None:
            return
        windows = telemetry.windows
        # Disk, network and latency aliases share one namespace; item consistency is model-validated.
        ids = (
            [disk.resource_id for disk in windows.disks]
            + [item.resource_id for item in windows.network]
            + [item.resource_id for item in windows.disk_latency]
        )
        if len(set(ids)) != len(ids):
            reject()
        cpu = windows.cpu
        if (
            (cpu.utilization_percent is None) != (cpu.window_seconds is None)
            or cpu.completeness == "complete"
            and cpu.utilization_percent is None
            or cpu.completeness == "unavailable"
            and cpu.utilization_percent is not None
        ):
            reject()
        memory = windows.memory
        values = (memory.total_bytes, memory.available_bytes, memory.used_bytes)
        if (
            memory.completeness == "complete"
            and any(value is None for value in values)
            or memory.completeness == "unavailable"
            and any(value is not None for value in values)
        ):
            reject()
        if all(value is not None for value in values) and (
            memory.total_bytes <= 0 or memory.available_bytes + memory.used_bytes != memory.total_bytes
        ):
            reject()
        for disk in windows.disks:
            values = (disk.total_bytes, disk.free_bytes, disk.used_bytes)
            if (
                disk.completeness == "complete"
                and any(value is None for value in values)
                or disk.completeness == "unavailable"
                and any(value is not None for value in values)
            ):
                reject()
            if all(value is not None for value in values) and (
                disk.total_bytes <= 0 or disk.free_bytes + disk.used_bytes != disk.total_bytes
            ):
                reject()
