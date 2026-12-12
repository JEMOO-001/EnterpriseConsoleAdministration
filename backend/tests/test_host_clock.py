"""Synthetic fresh reported-clock observations: real agent app -> Console route -> retention -> hour.

Every peer, clock, nonce, transport and database here is synthetic and isolated.
"""

import asyncio
import json
import math
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from pydantic import SecretStr, ValidationError
from sqlalchemy import func, insert, select, update

from app.agent import AgentTelemetry, create_agent_app
from app.agent.models import (
    CpuMeasurement,
    IisFileTelemetry,
    IisRecord,
    IisTelemetry,
    MemoryMeasurement,
    WindowsTelemetry,
)
from app.monitoring.hosts.database_models import DatabaseMetric, DatabaseMetricResult
from app.monitoring.hosts.host_clock import ResponseClockBinding, bounded_observation
from app.monitoring.hosts.host_clock_models import (
    NO_VALIDATED_RESPONSE,
    HostClockObservation,
    micros,
    unknown_clock,
)
from app.monitoring.hosts.host_models import (
    ConfiguredHostReadGrant,
    ConfiguredHostSource,
    HostConnectionSettings,
    HostMetricResult,
)
from app.monitoring.metrics.metric_collector_models import StoredMetricCollection
from app.monitoring.metrics.metric_history_models import (
    MetricCaptureHistory,
    MetricCaptureHistoryRequest,
    MetricCaptureSnapshot,
)
from app.monitoring.metrics.metric_history_storage import MetricCaptureHistoryStorage
from app.monitoring.metrics.metric_storage import MetricCollectionRepository, MetricCollectionStorage
from app.operations.policy import OperationsError
from app.operations.records import Actor
from app.storage.database import Database
from app.storage.location import DatabaseLocation
from app.storage.schema import metric_collections
from tests.operations_support import (
    PORTAL,
    FakePortal,
    ManualClock,
    browser,
    console,
    route_outbound,
    sign_in,
    sign_out,
)

KEY = "agent-a"
SECRET = "synthetic-agent-key-00000000000000000000000000"
TARGET = "https://private-agent.example"
NONCE = "0123456789abcdef0123456789abcdef"
T0 = datetime(2026, 10, 21, 8, tzinfo=UTC)
CPU = 37.25


def at(microseconds: int) -> datetime:
    return T0 + timedelta(microseconds=microseconds)


def text(value: datetime) -> str:
    return value.strftime("%Y-%m-%dT%H:%M:%S.%fZ")


class Scripted:
    """Ordered synthetic readings; an Exception item is raised at its turn."""

    def __init__(self, *values):
        self.values = list(values)

    def __call__(self):
        value = self.values.pop(0)
        if isinstance(value, Exception):
            raise value
        return value


def telemetry(checked_at=T0, *, windows_at=None) -> AgentTelemetry:
    return AgentTelemetry(
        checked_at=checked_at,
        windows=WindowsTelemetry(
            checked_at=checked_at if windows_at is None else windows_at,
            cpu=CpuMeasurement(completeness="complete", utilization_percent=CPU, window_seconds=2),
            memory=MemoryMeasurement(
                completeness="complete", total_bytes=1000, available_bytes=250, used_bytes=750
            ),
        ),
        iis=IisTelemetry(
            checked_at=checked_at,
            files=(
                IisFileTelemetry(
                    resource_id="resource-00000001",
                    completeness="complete",
                    rows_seen=1,
                    bytes_read=100,
                    records=(
                        IisRecord(
                            resource_id="resource-00000001",
                            timestamp=checked_at - timedelta(days=1),
                            duration_ms=15,
                            status=200,
                            substatus=0,
                            win32_status=0,
                        ),
                    ),
                ),
            ),
        ),
    )


class StaticReader:
    def __init__(self, value: AgentTelemetry):
        self.value = value

    def read(self) -> AgentTelemetry:
        return self.value


def recording(app, seen: list):
    async def wrapped(scope, receive, send):
        if scope["type"] == "http":
            seen.append({name.decode(): value.decode() for name, value in scope["headers"]})
        await app(scope, receive, send)

    return wrapped


def standard_wall(read_at=None):
    # Initial result time, bracket send, bracket receipt (full body), read completion.
    return Scripted(T0 - timedelta(seconds=1), at(0), at(15_625), read_at or at(20_000))


def standard_monotonic():
    # Exactly representable binary fractions: 15 625 microseconds elapsed.
    return Scripted(64.0, 64.015625)


@pytest.fixture
def portal(monkeypatch):
    value = FakePortal()
    route_outbound(monkeypatch, value)
    return value


@asynccontextmanager
async def clock_console(transport, *, wall=None, monotonic=None, nonce=lambda: NONCE):
    sources = [
        ConfiguredHostSource(
            key=KEY, connection=HostConnectionSettings(base_url=TARGET, read_key=SecretStr(SECRET))
        )
    ]
    grants = [ConfiguredHostReadGrant(source=KEY, portal_url=PORTAL, username="alice")]
    async with console(host_metric_sources=sources, host_metric_read_grants=grants) as app:
        async with httpx.AsyncClient(transport=transport) as client:
            runtime = app.state.host_metrics
            runtime._http = client
            runtime._clock = wall or standard_wall()
            runtime._monotonic = monotonic or standard_monotonic()
            runtime._nonce = nonce
            yield app, runtime


def agent_transport(value=None, *, stamp=at(5_000), seen=None):  # noqa: B008  # datetime is immutable
    app = create_agent_app(StaticReader(value or telemetry()), SecretStr(SECRET), clock=lambda: stamp)
    return httpx.ASGITransport(app=recording(app, seen if seen is not None else []))


async def read_route(app):
    async with browser(app) as owner:
        await sign_in(owner)
        return await owner.get("/api/monitoring/host-metrics", params={"source": KEY})


def without_clock(body: dict) -> dict:
    return {name: value for name, value in body.items() if name != "clock"}


@pytest.mark.parametrize(
    "stamp,bounds",
    [
        (at(5_000), (-10_625, 5_000)),
        (at(5_000_000), (4_984_375, 5_000_000)),
        (at(-90_000_000), (-90_015_625, -90_000_000)),
        (at(15_626), (1, 15_626)),
        (at(-1), (-15_626, -1)),
    ],
    ids=["includes-zero", "ahead", "behind", "tiny-ahead", "tiny-behind"],
)
def test_actual_agent_to_console_route_returns_exact_bounds(portal, caplog, stamp, bounds):
    async def run():
        seen = []
        async with clock_console(agent_transport(stamp=stamp, seen=seen)) as (app, runtime):
            response = await read_route(app)
        body = response.json()
        assert response.status_code == 200 and body["availability"] == "available" and body["complete"]
        assert body["telemetry"]["windows"]["cpu"]["utilization_percent"] == CPU
        assert datetime.fromisoformat(body["sampled_at"]) == T0
        assert body["sampled_at"] == body["telemetry"]["checked_at"]
        assert datetime.fromisoformat(body["checked_at"]) == at(20_000)
        assert (body["clock"]["difference_lower_us"], body["clock"]["difference_upper_us"]) == bounds
        assert body["clock"] == {
            "outcome": "bounded",
            "reason": None,
            "native_sample": "accepted",
            "agent_responded_at": text(stamp),
            "console_sent_at": "2026-10-21T08:00:00.000000Z",
            "console_received_at": "2026-10-21T08:00:00.015625Z",
            "console_elapsed_us": 15_625,
            "difference_lower_us": micros(stamp - at(15_625)),
            "difference_upper_us": micros(stamp - at(0)),
            "unit": "microseconds",
            "reference": "console_utc_clock",
            "difference_semantics": "agent_response_stamp_minus_console_request_bracket",
            "interpretation": HostClockObservation.model_fields["interpretation"].default,
        }
        assert seen[0]["x-agent-clock-nonce"] == NONCE and seen[0]["x-agent-read-key"] == SECRET
        assert NONCE not in response.text + caplog.text and SECRET not in response.text

    asyncio.run(run())


def test_cached_reader_keeps_its_old_sample_time_beside_a_fresh_bound_stamp(portal):
    async def run():
        old = telemetry(T0 - timedelta(seconds=100))
        async with clock_console(agent_transport(old, stamp=at(7_000))) as (app, runtime):
            body = (await read_route(app)).json()
        assert body["availability"] == "available"
        assert datetime.fromisoformat(body["sampled_at"]) == T0 - timedelta(seconds=100)
        assert body["clock"]["agent_responded_at"] == text(at(7_000))
        assert body["clock"]["outcome"] == "bounded" and body["clock"]["native_sample"] == "accepted"

    asyncio.run(run())


@pytest.mark.parametrize("sample_offset", [timedelta(seconds=45), timedelta(minutes=-10)])
def test_native_freshness_only_failure_withholds_metrics_and_keeps_the_bound_clock(portal, sample_offset):
    async def run():
        stale = telemetry(T0 + sample_offset)
        stamp = T0 + sample_offset
        async with clock_console(agent_transport(stale, stamp=stamp)) as (app, runtime):
            response = await read_route(app)
        body = response.json()
        assert body["failure"] == "INVALID_RESPONSE" and body["availability"] == "unavailable"
        assert body["telemetry"] is None and body["sampled_at"] is None and not body["complete"]
        assert str(CPU) not in response.text
        assert datetime.fromisoformat(body["checked_at"]) == at(20_000)
        clock = body["clock"]
        assert clock["outcome"] == "bounded" and clock["native_sample"] == "outside_freshness_bounds"
        assert clock["difference_lower_us"] == micros(stamp - at(15_625))
        assert clock["difference_upper_us"] == micros(stamp - at(0))

    asyncio.run(run())


def echo_handler(body, *, status=200, headers=None, nonce_case="echo", time_value=None, stream=None):
    """A synthetic agent that can echo, omit, duplicate or corrupt the response clock pair."""
    seen = []

    async def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        nonce = request.headers.get("x-agent-clock-nonce", "")
        stamp = time_value or text(at(5_000))
        pairs = {
            "echo": [("x-agent-clock-nonce", nonce), ("x-agent-response-time", stamp)],
            "none": [],
            "nonce_only": [("x-agent-clock-nonce", nonce)],
            "time_only": [("x-agent-response-time", stamp)],
            "duplicate_nonce": [
                ("x-agent-clock-nonce", nonce),
                ("x-agent-clock-nonce", nonce),
                ("x-agent-response-time", stamp),
            ],
            "duplicate_time": [
                ("x-agent-clock-nonce", nonce),
                ("x-agent-response-time", stamp),
                ("x-agent-response-time", stamp),
            ],
            "comma_nonce": [("x-agent-clock-nonce", f"{nonce}, {nonce}"), ("x-agent-response-time", stamp)],
            "mismatch": [("x-agent-clock-nonce", "f" * 32), ("x-agent-response-time", stamp)],
            "uppercase": [("x-agent-clock-nonce", nonce.upper()), ("x-agent-response-time", stamp)],
        }[nonce_case]
        encoded = body if isinstance(body, bytes) else json.dumps(body).encode()
        return httpx.Response(
            status,
            headers=[("content-type", "application/json"), *(headers or []), *pairs],
            stream=stream or httpx.ByteStream(encoded),
        )

    return handler, seen


def body_of(value: AgentTelemetry) -> dict:
    return json.loads(value.model_dump_json())


def test_older_agent_without_clock_support_is_unreported_and_native_values_match(portal):
    async def run():
        handler, seen = echo_handler(body_of(telemetry()), nonce_case="none")
        async with clock_console(httpx.MockTransport(handler)) as (app, runtime):
            legacy = (await read_route(app)).json()
        handler, _ = echo_handler(body_of(telemetry()))
        async with clock_console(httpx.MockTransport(handler)) as (app, runtime):
            bound = (await read_route(app)).json()
        assert seen[0].headers["x-agent-clock-nonce"] == NONCE
        assert legacy["clock"] == unknown_clock("not_reported_by_agent", "accepted").model_dump(mode="json")
        assert bound["clock"]["outcome"] == "bounded"
        assert without_clock(legacy) == without_clock(bound)

    asyncio.run(run())


@pytest.mark.parametrize(
    "nonce_case,time_value,reason",
    [
        ("nonce_only", None, "clock_response_invalid"),
        ("time_only", None, "clock_response_invalid"),
        ("duplicate_nonce", None, "clock_response_invalid"),
        ("duplicate_time", None, "clock_response_invalid"),
        ("comma_nonce", None, "clock_response_invalid"),
        ("mismatch", None, "clock_response_invalid"),
        ("uppercase", None, "clock_response_invalid"),
        ("echo", "2026-10-21T08:00:00.00500Z", "clock_response_invalid"),
        ("echo", "2026-10-21T08:00:00.005000+00:00", "clock_response_invalid"),
        ("echo", "2026-02-30T08:00:00.005000Z", "clock_response_invalid"),
        ("echo", "2026-10-21T08:00:00.005000Z " + "x" * 64, "clock_response_invalid"),
        ("echo", "9999-12-31T23:59:59.999999Z", "reported_time_out_of_range"),
        ("echo", "0001-01-01T00:00:00.000000Z", "reported_time_out_of_range"),
    ],
)
def test_clock_header_faults_only_change_the_clock(portal, nonce_case, time_value, reason):
    async def run():
        handler, _ = echo_handler(body_of(telemetry()), nonce_case=nonce_case, time_value=time_value)
        async with clock_console(httpx.MockTransport(handler)) as (app, runtime):
            faulty = await read_route(app)
        handler, _ = echo_handler(body_of(telemetry()))
        async with clock_console(httpx.MockTransport(handler)) as (app, runtime):
            baseline = (await read_route(app)).json()
        body = faulty.json()
        assert body["clock"] == unknown_clock(reason, "accepted").model_dump(mode="json")
        assert without_clock(body) == without_clock(baseline) and body["availability"] == "available"
        assert "x" * 64 not in faulty.text and "9999" not in faulty.text

    asyncio.run(run())


@pytest.mark.parametrize(
    "wall,monotonic,reason",
    [
        ((at(0), at(65_625)), (64.0, 64.015625), None),
        ((at(0), at(65_626)), (64.0, 64.015625), "console_timing_incoherent"),
        ((at(15_625), at(0)), (64.0, 64.015625), "console_timing_incoherent"),
        ((at(0), at(15_625)), (64.015625, 64.0), "console_timing_incoherent"),
        ((at(0), at(60_000_001)), (64.0, 64.0 + 60.000001), "console_timing_incoherent"),
        ((at(0), at(15_625)), (64.0, math.nan), "console_capture_failed"),
        ((at(0), at(15_625)), (math.inf, 64.0), "console_capture_failed"),
        ((at(0), at(15_625)), (True, 64.0), "console_capture_failed"),
        ((RuntimeError("private wall fault"), at(15_625)), (64.0, 64.015625), "console_capture_failed"),
        ((at(0), at(15_625).replace(tzinfo=None)), (64.0, 64.015625), "console_capture_failed"),
    ],
    ids=[
        "tolerance-boundary",
        "beyond-tolerance",
        "backward-wall",
        "backward-monotonic",
        "over-cap",
        "nan-monotonic",
        "infinite-monotonic",
        "boolean-monotonic",
        "wall-raises",
        "naive-wall",
    ],
)
def test_console_timing_admission_is_refused_never_repaired(portal, wall, monotonic, reason):
    async def run():
        sent, received = wall
        read_at = (received if isinstance(received, datetime) else at(15_625)).replace(tzinfo=UTC)
        scripted_wall = Scripted(T0 - timedelta(seconds=1), sent, received, read_at + timedelta(seconds=1))
        async with clock_console(agent_transport(), wall=scripted_wall, monotonic=Scripted(*monotonic)) as (
            app,
            runtime,
        ):
            response = await read_route(app)
        body = response.json()
        assert (
            body["availability"] == "available" and body["telemetry"]["windows"]["cpu"]["utilization_percent"]
        )
        if reason is None:
            assert body["clock"]["outcome"] == "bounded" and body["clock"]["console_elapsed_us"] == 15_625
        else:
            assert body["clock"] == unknown_clock(reason, "accepted").model_dump(mode="json")
        assert "private wall fault" not in response.text

    asyncio.run(run())


@pytest.mark.parametrize("read_offset_us", [-1, 60_000_001])
def test_read_time_must_follow_receipt_within_policy(portal, read_offset_us):
    async def run():
        wall = Scripted(T0 - timedelta(seconds=1), at(0), at(15_625), at(15_625 + read_offset_us))
        async with clock_console(agent_transport(), wall=wall) as (app, runtime):
            body = (await read_route(app)).json()
        assert body["availability"] == "available"
        assert body["clock"] == unknown_clock("console_timing_incoherent", "accepted").model_dump(mode="json")

    asyncio.run(run())


@pytest.mark.parametrize(
    "nonce",
    [
        lambda: (_ for _ in ()).throw(OSError("private entropy fault")),
        lambda: "0" * 31,
        lambda: NONCE.upper(),
        lambda: 7,
    ],
    ids=["raises", "short", "uppercase", "integer"],
)
def test_nonce_faults_send_no_weak_binding_and_keep_native_values(portal, nonce):
    async def run():
        seen = []
        async with clock_console(agent_transport(seen=seen), nonce=nonce) as (app, runtime):
            response = await read_route(app)
        body = response.json()
        assert "x-agent-clock-nonce" not in seen[0]
        assert body["availability"] == "available"
        assert body["clock"] == unknown_clock("console_capture_failed", "accepted").model_dump(mode="json")
        assert "private entropy" not in response.text

    asyncio.run(run())


def stale_body(change):
    body = body_of(telemetry(T0 + timedelta(minutes=10)))
    if change == "memory":
        body["windows"]["memory"]["used_bytes"] = 0
    elif change == "nested_time":
        body["windows"]["checked_at"] = (T0 + timedelta(minutes=10, seconds=40)).isoformat()
    elif change == "extra":
        body["private"] = "x"
    return body


class StalledStream(httpx.AsyncByteStream):
    async def __aiter__(self):
        await asyncio.Event().wait()
        yield b""


@pytest.mark.parametrize(
    "case,failure",
    [
        ("stale_memory", "INVALID_RESPONSE"),
        ("stale_nested_time", "INVALID_RESPONSE"),
        ("stale_extra", "INVALID_RESPONSE"),
        ("duplicate_key", "INVALID_RESPONSE"),
        ("malformed", "INVALID_RESPONSE"),
        ("status_500", "AGENT_HTTP_FAILED"),
        ("status_401", "AGENT_AUTH_FAILED"),
        ("redirect", "AGENT_HTTP_FAILED"),
        ("oversized", "RESPONSE_TOO_LARGE"),
        ("encoded", "INVALID_RESPONSE"),
        ("stalled", "TIMEOUT"),
    ],
)
def test_unvalidated_error_or_oversized_responses_recover_no_clock(portal, case, failure):
    async def run():
        body, status, headers, stream = body_of(telemetry()), 200, [], None
        if case.startswith("stale_"):
            body = stale_body(case.removeprefix("stale_"))
        elif case == "duplicate_key":
            body = b'{"checked_at":"2026-10-21T08:00:00Z","checked_at":"2026-10-21T08:00:00Z"}'
        elif case == "malformed":
            body = b"{private"
        elif case.startswith("status_"):
            status = int(case.removeprefix("status_"))
        elif case == "redirect":
            status, headers = 302, [("location", "https://foreign.example/")]
        elif case == "oversized":
            body = b"x" * (1024 * 1024 + 1)
        elif case == "encoded":
            headers = [("content-encoding", "gzip")]
        else:
            stream = StalledStream()
        handler, _ = echo_handler(body, status=status, headers=headers, stream=stream)
        async with clock_console(httpx.MockTransport(handler)) as (app, runtime):
            if case == "stalled":
                runtime.DEADLINE_SECONDS = 0.05
            response = await read_route(app)
        result = response.json()
        assert result["failure"] == failure and result["telemetry"] is None
        assert result["clock"] == NO_VALIDATED_RESPONSE.model_dump(mode="json")
        assert text(at(5_000)) not in response.text and "private" not in response.text

    asyncio.run(run())


def test_internal_carrier_contradiction_fails_closed_after_authority(portal, monkeypatch):
    async def run():
        async with clock_console(agent_transport()) as (app, runtime):
            faulted = []

            def broken(telemetry):
                # A fault after the accepted clock was assigned leaves a contradictory carrier.
                faulted.append(True)
                raise LookupError("private state fault")

            monkeypatch.setattr(runtime, "_states", broken)
            actor = runtime.actor(PORTAL, "alice")
            with pytest.raises(RuntimeError, match="could not be validated") as failure:
                await runtime.read(KEY, actor, confirm=lambda: None)
            assert "private" not in str(failure.value) and faulted
            runtime._clock, runtime._monotonic = standard_wall(), standard_monotonic()
            faulted.clear()

            def ended():
                # The session ends exactly when the contradiction arises; authority still wins.
                if faulted:
                    raise PermissionError("session ended")

            with pytest.raises(PermissionError):
                await runtime.read(KEY, actor, confirm=ended)

    asyncio.run(run())


def test_missing_setup_contacts_nothing_and_records_no_validated_response(portal):
    async def run():
        handler, seen = echo_handler(body_of(telemetry()))
        async with clock_console(httpx.MockTransport(handler)) as (app, runtime):
            runtime._tls_verified = False
            body = (await read_route(app)).json()
        assert body["failure"] == "TLS_NOT_CONFIGURED" and not seen
        assert body["clock"] == NO_VALIDATED_RESPONSE.model_dump(mode="json")

    asyncio.run(run())


class ReleasedStream(httpx.AsyncByteStream):
    def __init__(self, body: bytes, arrived: asyncio.Event, release: asyncio.Event):
        self.body, self.arrived, self.release = body, arrived, release

    async def __aiter__(self):
        self.arrived.set()
        await self.release.wait()
        yield self.body


@pytest.mark.parametrize("ending", ["signout", "grant_revoked"])
def test_session_or_grant_ending_in_flight_exposes_no_clock(portal, ending):
    async def run():
        arrived, release = asyncio.Event(), asyncio.Event()
        stream = ReleasedStream(telemetry().model_dump_json().encode(), arrived, release)
        handler, _ = echo_handler(b"", stream=stream)
        async with clock_console(httpx.MockTransport(handler)) as (app, runtime):
            async with browser(app) as owner:
                await sign_in(owner)
                pending = asyncio.create_task(
                    owner.get("/api/monitoring/host-metrics", params={"source": KEY})
                )
                try:
                    await asyncio.wait_for(arrived.wait(), 2)
                    if ending == "signout":
                        await sign_out(owner)
                    else:
                        runtime._grants = frozenset()
                    release.set()
                    response = await asyncio.wait_for(pending, 5)
                finally:
                    # Every exit releases the held stream and settles the request, boundedly.
                    release.set()
                    if not pending.done():
                        pending.cancel()
                    await asyncio.wait({pending}, timeout=2)
        assert response.status_code == (401 if ending == "signout" else 403)
        assert "clock" not in response.text and "agent_responded_at" not in response.text

    asyncio.run(run())


def clock_value(native_sample="accepted", *, stamp_offset_us=3_000_000, read_at=None):
    read_at = read_at or T0
    sent, received = read_at - timedelta(microseconds=40_000), read_at - timedelta(microseconds=10_000)
    stamp = read_at + timedelta(microseconds=stamp_offset_us)
    return HostClockObservation(
        outcome="bounded",
        native_sample=native_sample,
        agent_responded_at=stamp,
        console_sent_at=sent,
        console_received_at=received,
        console_elapsed_us=30_000,
        difference_lower_us=micros(stamp - received),
        difference_upper_us=micros(stamp - sent),
    )


def test_closed_clock_states_recompute_both_exact_bound_positions():
    valid = clock_value().model_dump()
    assert HostClockObservation.model_validate(valid).difference_upper_us == 3_040_000
    shifted = {**valid, "difference_lower_us": valid["difference_lower_us"] + 1}
    shifted["difference_upper_us"] += 1
    for invalid in (
        shifted,
        {
            **valid,
            "difference_lower_us": valid["difference_upper_us"],
            "difference_upper_us": valid["difference_lower_us"],
        },
        {**valid, "difference_lower_us": valid["difference_lower_us"] + 1},
        {**valid, "difference_upper_us": valid["difference_upper_us"] - 1},
        {**valid, "console_elapsed_us": 30_000 + 50_001},
        {**valid, "console_elapsed_us": 60_000_001},
        {**valid, "console_elapsed_us": True},
        {**valid, "console_elapsed_us": 30_000.0},
        {**valid, "difference_lower_us": "2990000"},
        {**valid, "reason": "console_timing_incoherent"},
        {**valid, "native_sample": None},
        {**valid, "console_received_at": valid["console_sent_at"] - timedelta(microseconds=1)},
        {**valid, "agent_responded_at": valid["agent_responded_at"].replace(tzinfo=None)},
        {**valid, "unit": "milliseconds"},
        {**valid, "interpretation": "Clock is synchronized."},
        {**valid, "nonce": NONCE},
        {
            "outcome": "unknown",
            "reason": "not_reported_by_agent",
            "native_sample": "accepted",
            "console_elapsed_us": 0,
        },
        {"outcome": "unknown", "native_sample": "accepted"},
        {"outcome": "unknown", "reason": "no_validated_response", "native_sample": "accepted"},
        {"outcome": "bounded", "reason": "no_validated_response"},
        {"outcome": "unknown", "reason": "private_reason", "native_sample": "accepted"},
    ):
        with pytest.raises(ValidationError):
            HostClockObservation.model_validate(invalid)


def test_bounded_observation_arithmetic_is_exact_without_padding_or_midpoint():
    observed = bounded_observation(
        agent_responded_at=at(1),
        sent_at=at(0),
        sent_monotonic=10.0,
        received_at=at(0),
        received_monotonic=10.0,
        read_at=at(0),
        native_sample="accepted",
    )
    assert (observed.difference_lower_us, observed.difference_upper_us) == (1, 1)
    zero = bounded_observation(
        agent_responded_at=at(0),
        sent_at=at(0),
        sent_monotonic=10.0,
        received_at=at(0),
        received_monotonic=10.0,
        read_at=at(0),
        native_sample="accepted",
    )
    assert (zero.difference_lower_us, zero.difference_upper_us) == (0, 0)


def test_binding_never_classifies_an_unseen_response_as_unreported():
    binding = ResponseClockBinding(standard_wall(), standard_monotonic(), lambda: NONCE)
    binding.request_headers()
    binding.mark_sent()
    binding.mark_received()
    assert binding.observe(read_at=at(16_000), native_sample="accepted").reason == "console_capture_failed"
    assert NONCE not in repr(binding.observe(read_at=at(16_000), native_sample="accepted"))


def accepted_result(read_at=T0, **changes) -> HostMetricResult:
    values = dict(
        source_ref="host-one",
        checked_at=read_at,
        sampled_at=read_at,
        availability="available",
        complete=True,
        message="Synthetic.",
        telemetry=telemetry(read_at),
        clock=clock_value(read_at=read_at),
    )
    values.update(changes)
    return HostMetricResult(**values)


def freshness_result(read_at=T0) -> HostMetricResult:
    return HostMetricResult(
        source_ref="host-one",
        checked_at=read_at,
        failure="INVALID_RESPONSE",
        message="Synthetic.",
        clock=clock_value("outside_freshness_bounds", read_at=read_at),
    )


def failed_result(read_at=T0) -> HostMetricResult:
    return HostMetricResult(
        source_ref="host-one",
        checked_at=read_at,
        failure="CONNECTION_FAILED",
        message="Synthetic.",
        clock=NO_VALIDATED_RESPONSE,
    )


def test_carrier_rules_bind_clock_to_failure_freshness_sample_and_read_time():
    accepted_result()
    freshness_result()
    failed_result()
    disabled = AgentTelemetry(checked_at=T0)
    HostMetricResult(
        source_ref="host-one",
        checked_at=T0,
        sampled_at=T0,
        availability="setup_required",
        failure="SOURCES_DISABLED",
        telemetry=disabled,
        clock=unknown_clock("not_reported_by_agent", "accepted"),
    )
    base = accepted_result().model_dump(exclude_computed_fields=True)
    for changes in (
        {"telemetry": None, "sampled_at": None},
        {"sampled_at": T0 - timedelta(seconds=1)},
        {"failure": "INVALID_RESPONSE"},
        {"failure": "SOURCES_DISABLED"},
        {"checked_at": T0 - timedelta(microseconds=10_001)},
        {"checked_at": T0 + timedelta(seconds=60)},
        {"clock": clock_value("outside_freshness_bounds").model_dump()},
        {"clock": NO_VALIDATED_RESPONSE.model_dump()},
    ):
        with pytest.raises(ValidationError):
            HostMetricResult.model_validate({**base, **changes})
    fresh = freshness_result().model_dump(exclude_computed_fields=True)
    for changes in (
        {"failure": "TIMEOUT"},
        {"availability": "partial"},
        {"telemetry": body_of(telemetry()), "sampled_at": T0},
    ):
        with pytest.raises(ValidationError):
            HostMetricResult.model_validate({**fresh, **changes})
    with pytest.raises(ValidationError):
        HostMetricResult.model_validate(
            {**failed_result().model_dump(exclude_computed_fields=True), "failure": None}
        )


def test_assignment_and_copy_bypass_is_caught_by_final_revalidation():
    result = accepted_result()
    result.telemetry = None
    with pytest.raises(ValidationError):
        HostMetricResult.model_validate(result)
    copied = accepted_result().model_copy(update={"failure": "TIMEOUT"})
    with pytest.raises(ValidationError):
        StoredMetricCollection(
            id="a" * 32,
            kind="host",
            source="host-one",
            checked_at=T0,
            collected_at=T0,
            report=copied,
        )


def test_legacy_results_without_a_clock_stay_readable_and_unbackfilled():
    legacy = accepted_result().model_dump(mode="json", exclude_computed_fields=True)
    del legacy["clock"]
    parsed = HostMetricResult.model_validate_json(json.dumps(legacy))
    assert parsed.clock is None
    assert "clock" in parsed.model_dump() and parsed.model_dump()["clock"] is None


OWNER = Actor.of("https://fixture.test/portal", "alice")
FINGERPRINT = "a" * 64
NOW = datetime(2026, 10, 16, 12, tzinfo=UTC)
HOUR = NOW - timedelta(hours=1)


@asynccontextmanager
async def database_at(path):
    database = Database(DatabaseLocation.sqlite_file(path))
    assert await database.open()
    try:
        yield database
    finally:
        await database.close()


def test_saved_collection_keeps_exact_clock_and_withholds_it_only_with_omitted_telemetry(
    isolated_operation_storage,
):
    async def run():
        read_at = HOUR + timedelta(minutes=5)
        async with database_at(isolated_operation_storage) as database:
            storage = MetricCollectionStorage(database, clock=ManualClock(read_at + timedelta(seconds=1)))
            saved = await storage.save(
                OWNER, accepted_result(read_at), source_fingerprint=FINGERPRINT, confirm=lambda: None
            )
            assert saved.report.clock == clock_value(read_at=read_at)
            latest = await MetricCollectionStorage(database, clock=ManualClock(NOW)).latest(
                OWNER, "host", "host-one", source_fingerprint=FINGERPRINT, confirm=lambda: None
            )
            assert latest.report.clock == clock_value(read_at=read_at)
            async with database.transaction() as session:
                payload = (await session.execute(select(metric_collections.c.report))).scalar()
            assert text(clock_value(read_at=read_at).agent_responded_at) in payload
            assert NONCE not in payload and "x-agent-clock-nonce" not in payload
        expired = read_at + timedelta(days=14, seconds=1)
        retained = MetricCollectionRepository.retained(saved, expired)
        assert retained.report.telemetry is None and retained.report.clock is None
        assert retained.report.availability == "unavailable"
        freshness = StoredMetricCollection(
            id="b" * 32,
            kind="host",
            source="host-one",
            checked_at=read_at,
            collected_at=read_at,
            report=freshness_result(read_at),
        )
        kept = MetricCollectionRepository.retained(freshness, expired)
        assert kept.report.clock == clock_value("outside_freshness_bounds", read_at=read_at)

    asyncio.run(run())


def test_contradictory_report_is_refused_before_save(isolated_operation_storage):
    async def run():
        async with database_at(isolated_operation_storage) as database:
            report = accepted_result(HOUR)
            report.failure = "TIMEOUT"
            with pytest.raises(ValidationError):
                await MetricCollectionStorage(database, clock=ManualClock(HOUR)).save(
                    OWNER, report, source_fingerprint=FINGERPRINT, confirm=lambda: None
                )
            async with database.transaction() as session:
                count = (await session.execute(select(func.count()).select_from(metric_collections))).scalar()
            assert count == 0

    asyncio.run(run())


async def seed(database, report, *, identifier, at_time):
    saved = StoredMetricCollection(
        id=f"{identifier:032x}",
        kind="database" if isinstance(report, DatabaseMetricResult) else "host",
        source=report.source_ref,
        checked_at=report.checked_at,
        collected_at=at_time,
        report=report,
    )
    async with database.transaction() as session:
        await session.execute(
            insert(metric_collections).values(
                id=saved.id,
                portal=OWNER.portal,
                actor_key=OWNER.key,
                actor=OWNER.username,
                kind=saved.kind,
                source=saved.source,
                source_fingerprint=FINGERPRINT,
                collected_at=at_time,
                oldest_at=report.sampled_at,
                report=saved.model_dump_json(exclude_computed_fields=True),
            )
        )
    return saved


async def history(database, kind="host", source="host-one"):
    return await MetricCaptureHistoryStorage(database, clock=ManualClock(NOW)).read(
        OWNER,
        MetricCaptureHistoryRequest(kind=kind, source=source, hour_start=HOUR),
        source_fingerprint=FINGERPRINT,
        confirm=lambda: None,
    )


def test_selected_hour_projects_clock_states_and_legacy_null(isolated_operation_storage):
    async def run():
        async with database_at(isolated_operation_storage) as database:
            times = [HOUR + timedelta(minutes=minute) for minute in (5, 6, 7, 8)]
            legacy = accepted_result(times[3]).model_copy(update={"clock": None})
            for identifier, (report, moment) in enumerate(
                zip(
                    (accepted_result(times[0]), freshness_result(times[1]), failed_result(times[2]), legacy),
                    times,
                    strict=True,
                ),
                1,
            ):
                await seed(database, report, identifier=identifier, at_time=moment)
            database_report = DatabaseMetricResult(
                source_ref="database-one",
                engine="postgresql",
                checked_at=times[0],
                sampled_at=times[0],
                availability="available",
                complete=True,
                metrics=[DatabaseMetric(name="sessions_total", value=0, unit="sessions", kind="gauge")],
            )
            await seed(database, database_report, identifier=9, at_time=times[0])
            accepted, freshness, failed, old = (await history(database)).snapshots
            [database_snapshot] = (await history(database, "database", "database-one")).snapshots
        assert accepted.clock == clock_value(read_at=times[0]) and accepted.windows is not None
        assert freshness.clock == clock_value("outside_freshness_bounds", read_at=times[1])
        assert freshness.windows is None and freshness.sampled_at is None
        assert failed.clock == NO_VALIDATED_RESPONSE and old.clock is None
        assert database_snapshot.clock is None
        serialized = accepted.model_dump_json()
        assert text(clock_value(read_at=times[0]).agent_responded_at) in serialized

    asyncio.run(run())


@pytest.mark.parametrize("tamper", ["shifted_bounds", "carrier", "native_sample"])
def test_tampered_retained_clock_is_withheld(isolated_operation_storage, tamper):
    async def run():
        async with database_at(isolated_operation_storage) as database:
            moment = HOUR + timedelta(minutes=5)
            saved = await seed(database, accepted_result(moment), identifier=1, at_time=moment)
            payload = json.loads(saved.model_dump_json(exclude_computed_fields=True))
            clock = payload["report"]["clock"]
            if tamper == "shifted_bounds":
                clock["difference_lower_us"] += 1
                clock["difference_upper_us"] += 1
            elif tamper == "carrier":
                payload["report"]["telemetry"], payload["report"]["sampled_at"] = None, None
            else:
                clock["native_sample"] = "outside_freshness_bounds"
            async with database.transaction() as session:
                await session.execute(update(metric_collections).values(report=json.dumps(payload)))
            with pytest.raises(OperationsError) as failure:
                await history(database)
            assert failure.value.code == "METRIC_HISTORY_INVALID"
            with pytest.raises(ValidationError):
                await MetricCollectionStorage(database, clock=ManualClock(NOW)).latest(
                    OWNER, "host", "host-one", source_fingerprint=FINGERPRINT, confirm=lambda: None
                )

    asyncio.run(run())


def test_projection_refuses_clock_contradictions_it_can_represent():
    accepted = clock_value(read_at=HOUR)
    base = dict(
        id="c" * 32,
        collected_at=HOUR,
        checked_at=HOUR,
        sampled_at=HOUR,
        availability="available",
        source_complete=True,
        clock=accepted,
    )
    MetricCaptureSnapshot(**base)
    for changes in (
        {"sampled_at": None},
        {"database_engine": "postgresql"},
        {"database_metrics": [DatabaseMetric(name="sessions_total", value=0, unit="sessions", kind="gauge")]},
        {"checked_at": HOUR - timedelta(seconds=1)},
        {"clock": clock_value("outside_freshness_bounds", read_at=HOUR)},
        {"clock": NO_VALIDATED_RESPONSE},
    ):
        with pytest.raises(ValidationError):
            MetricCaptureSnapshot(**{**base, **changes})


# The runtime pairs "available" with complete evidence and every other availability with
# incomplete evidence; a clock-bearing carrier must not claim otherwise.
STATUS_CONTRADICTIONS = [("available", False), ("partial", True), ("unavailable", True)]


@pytest.mark.parametrize("availability,complete", STATUS_CONTRADICTIONS)
def test_accepted_carrier_refuses_availability_completeness_contradictions(availability, complete):
    base = accepted_result().model_dump(exclude_computed_fields=True)
    with pytest.raises(ValidationError):
        HostMetricResult.model_validate({**base, "availability": availability, "complete": complete})


@pytest.mark.parametrize("availability,complete", STATUS_CONTRADICTIONS)
def test_capture_refuses_availability_completeness_contradictions(availability, complete):
    with pytest.raises(ValidationError):
        MetricCaptureSnapshot(
            id="c" * 32,
            collected_at=HOUR,
            checked_at=HOUR,
            sampled_at=HOUR,
            availability=availability,
            source_complete=complete,
            clock=clock_value(read_at=HOUR),
        )


def test_legitimate_accepted_status_combinations_stay_valid():
    base = accepted_result().model_dump(exclude_computed_fields=True)
    for availability in ("partial", "unavailable"):
        HostMetricResult.model_validate({**base, "availability": availability, "complete": False})
    for availability, complete in (("available", True), ("partial", False), ("unavailable", False)):
        # IIS-only or retention-trimmed accepted captures have no Windows projection.
        MetricCaptureSnapshot(
            id="c" * 32,
            collected_at=HOUR,
            checked_at=HOUR,
            sampled_at=HOUR,
            availability=availability,
            source_complete=complete,
            windows=None,
            clock=clock_value(read_at=HOUR),
        )
    MetricCaptureSnapshot(
        id="c" * 32,
        collected_at=HOUR,
        checked_at=HOUR,
        sampled_at=HOUR,
        availability="setup_required",
        source_complete=False,
        clock=unknown_clock("not_reported_by_agent", "accepted"),
    )


def database_history(clock):
    snapshot = MetricCaptureSnapshot(
        id="d" * 32,
        collected_at=HOUR + timedelta(minutes=5),
        checked_at=HOUR + timedelta(minutes=5),
        sampled_at=None,
        availability="unavailable",
        source_complete=False,
        clock=clock,
    )
    return dict(
        source="database-one",
        hour_start=HOUR,
        hour_end=NOW,
        checked_at=NOW,
        snapshots=[snapshot],
    )


@pytest.mark.parametrize(
    "clock",
    [NO_VALIDATED_RESPONSE, clock_value("outside_freshness_bounds", read_at=HOUR + timedelta(minutes=5))],
    ids=["no-validated-response", "freshness-withheld"],
)
def test_outer_database_history_cannot_carry_a_host_clock(clock):
    # Empty database metadata leaves only the outer kind to identify the capture family.
    MetricCaptureHistory(kind="host", **database_history(clock))
    MetricCaptureHistory(kind="database", **database_history(None))
    with pytest.raises(ValidationError):
        MetricCaptureHistory(kind="database", **database_history(clock))
