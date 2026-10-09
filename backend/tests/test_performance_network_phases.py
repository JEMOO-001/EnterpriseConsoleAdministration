"""Native interval semantics, bounded privacy and owned HTTP transport evidence."""

import asyncio
import gc
import weakref
from datetime import UTC, datetime, timedelta, timezone

import httpcore
import httpx
import pytest

from app.operations.catalog import ErrorClass
from app.performance.network_phases import NetworkPhaseCode, NetworkPhaseObserver

AT = datetime(2026, 10, 9, 10, tzinfo=UTC)
PREFIXES = (
    "connection.connect_tcp",
    "connection.start_tls",
    "http11.send_request_headers",
    "http11.send_request_body",
    "http11.receive_response_headers",
    "http11.receive_response_body",
    "http11.response_closed",
)


def observer_at(*native_times: int, wall_times: tuple[datetime, ...] | None = None) -> NetworkPhaseObserver:
    times = iter(native_times)
    walls = iter(wall_times) if wall_times is not None else None
    return NetworkPhaseObserver(
        monotonic_ns=lambda: next(times),
        wall_clock=(lambda: next(walls)) if walls is not None else lambda: AT,
    )


async def pair(observer: NetworkPhaseObserver, prefix: str, terminal: str = "complete") -> None:
    await observer.trace(f"{prefix}.started", {})
    await observer.trace(f"{prefix}.{terminal}", {})


def test_complete_native_intervals_preserve_exact_zero_and_large_decimal_milliseconds():
    async def run():
        large = 2**53 + 101
        after_large = large * 1_000_000 + 1
        observer = observer_at(0, 0, 1, after_large, *(after_large for _ in range(10)))
        for prefix in PREFIXES:
            await pair(observer, prefix)
        result = observer.finish()
        assert result.status == "complete"
        assert result.issues == []
        assert result.unobserved_phase_codes == []
        assert [phase.duration_ms for phase in result.phases] == ["0", str(large), *(["0"] * 5)]
        assert all(phase.started_at == AT and phase.finished_at == AT for phase in result.phases)
        assert all(phase.status == "complete" for phase in result.phases)
        assert result.phases[0].label == "Connection (combined name lookup and TCP)"
        assert "dns" not in {phase.code for phase in result.phases}
        assert "ttfb" not in {phase.code for phase in result.phases}
        assert str(large) in result.model_dump_json()

    asyncio.run(run())


def test_information_dictionary_is_never_accessed_or_retained_even_for_failure():
    class OpaqueInfo(dict):
        def __repr__(self):
            raise AssertionError("Trace information must never be represented.")

        def __getitem__(self, key):
            raise AssertionError("Trace information must never be inspected.")

        def __iter__(self):
            raise AssertionError("Trace information must never be iterated.")

        def get(self, key, default=None):
            raise AssertionError("Trace information must never be inspected.")

        def items(self):
            raise AssertionError("Trace information must never be copied.")

    async def run():
        observer = observer_at(0, 7_000_000)
        info = OpaqueInfo(
            request="synthetic-private-request-token",
            exception=RuntimeError("synthetic-private-exception-token"),
            return_value={"authorization": "synthetic-private-authorization"},
        )
        reference = weakref.ref(info)
        await observer.trace("connection.connect_tcp.started", info)
        await observer.trace("connection.connect_tcp.failed", info)
        del info
        gc.collect()
        assert reference() is None
        result = observer.finish(outcome="failed")
        assert result.phases[0].duration_ms == "7"
        assert result.phases[0].status == "failed"
        assert result.phases[0].error_class is None
        assert result.error_class is None
        assert "synthetic-private" not in result.model_dump_json()
        assert "exception" not in result.model_dump_json()

    asyncio.run(run())


def test_reused_or_unobserved_connection_phases_remain_unknown():
    async def run():
        observer = observer_at(*(0 for _ in range(10)))
        for prefix in PREFIXES[2:]:
            await pair(observer, prefix)
        result = observer.finish()
        assert result.status == "partial"
        assert result.unobserved_phase_codes == [NetworkPhaseCode.CONNECT, NetworkPhaseCode.TLS]
        assert result.issues == ["unobserved_phases"]
        assert all(phase.duration_ms == "0" for phase in result.phases)

    asyncio.run(run())


@pytest.mark.parametrize("terminal", ["complete", "failed"])
def test_unmatched_terminal_retains_no_invented_interval(terminal):
    async def run():
        observer = observer_at(99_000_000)
        await observer.trace(f"connection.connect_tcp.{terminal}", {})
        result = observer.finish(outcome="failed" if terminal == "failed" else "completed")
        phase = result.phases[0]
        assert result.status == "partial"
        assert phase.started_at is None
        assert phase.finished_at == AT
        assert phase.duration_ms is None
        assert "unmatched_terminal" in phase.issues
        assert phase.error_class is None

    asyncio.run(run())


@pytest.mark.parametrize(
    "events, issue, count",
    [
        (("started", "started", "complete"), "duplicate_start", 2),
        (("started", "complete", "complete"), "unmatched_terminal", 2),
        (("started", "complete", "started", "complete"), "repeated_phase", 2),
    ],
)
def test_duplicate_and_repeated_callbacks_withhold_ambiguous_measurements(events, issue, count):
    async def run():
        observer = observer_at(*(index * 1_000_000 for index in range(len(events))))
        for state in events:
            await observer.trace(f"connection.connect_tcp.{state}", {})
        result = observer.finish()
        assert result.status == "partial"
        assert len(result.phases) == count
        assert issue in result.issues
        assert all(phase.duration_ms is None for phase in result.phases)

    asyncio.run(run())


def test_overlapping_callbacks_are_partial_without_summing_spans():
    async def run():
        observer = observer_at(0, 2_000_000, 5_000_000, 8_000_000)
        await observer.trace("connection.connect_tcp.started", {})
        await observer.trace("connection.start_tls.started", {})
        await observer.trace("connection.connect_tcp.complete", {})
        await observer.trace("connection.start_tls.complete", {})
        result = observer.finish()
        assert result.status == "partial"
        assert all("overlapping_events" in phase.issues for phase in result.phases)
        assert all(phase.duration_ms is None for phase in result.phases)

    asyncio.run(run())


def test_unknown_callback_names_are_excluded_and_do_not_consume_the_clock():
    async def run():
        observer = observer_at(0, 0)
        await observer.trace(
            "synthetic-private-host.example/password.started", {"secret": "synthetic-private"}
        )
        await observer.trace("http2.receive_response_headers.started", {})
        await pair(observer, PREFIXES[0])
        result = observer.finish()
        assert result.phases[0].duration_ms == "0"
        assert result.native_event_names == [
            "connection.connect_tcp.started",
            "connection.connect_tcp.complete",
        ]
        assert "unsupported_event" in result.issues
        assert "synthetic-private" not in result.model_dump_json()
        assert "http2" not in result.model_dump_json()

    asyncio.run(run())


def test_callback_flood_has_fixed_event_and_cycle_bounds_and_explicit_omissions():
    async def run():
        calls = 0

        def native():
            nonlocal calls
            calls += 1
            return calls * 1_000_000

        observer = NetworkPhaseObserver(monotonic_ns=native, wall_clock=lambda: AT)
        for _ in range(1000):
            await pair(observer, PREFIXES[0])
        result = observer.finish()
        assert calls == 64
        assert len(result.native_event_names) == 64
        assert len(result.phases) == 16
        assert result.status == "partial"
        assert {"event_limit", "cycle_limit"} <= set(result.issues)
        assert all(phase.duration_ms is None for phase in result.phases)

    asyncio.run(run())


@pytest.mark.parametrize(
    "outcome, status", [("completed", "incomplete"), ("failed", "incomplete"), ("cancelled", "cancelled")]
)
def test_missing_terminal_is_explicit_and_cannot_be_finished_by_projection(outcome, status):
    async def run():
        observer = observer_at(0)
        await observer.trace("http11.receive_response_body.started", {})
        result = observer.finish(
            outcome=outcome, error_class=ErrorClass.CANCELLED if outcome == "cancelled" else None
        )
        phase = result.phases[0]
        assert phase.status == status
        assert phase.finished_at is None
        assert phase.duration_ms is None
        assert "missing_terminal" in phase.issues
        assert result.status == "partial"
        await observer.trace("http11.receive_response_body.complete", {"secret": "synthetic-private"})
        assert observer.finish() is result
        assert phase.finished_at is None

    asyncio.run(run())


@pytest.mark.parametrize(
    "outcome, status, error",
    [("failed", "failed", ErrorClass.TIMEOUT), ("cancelled", "cancelled", ErrorClass.CANCELLED)],
)
def test_terminal_failure_classification_comes_only_from_the_caller(outcome, status, error):
    async def run():
        observer = observer_at(0, 3_000_000)
        await pair(observer, PREFIXES[5], "failed")
        result = observer.finish(outcome=outcome, error_class=error)
        assert result.phases[0].status == status
        assert result.phases[0].duration_ms == "3"
        assert result.phases[0].error_class == error
        assert result.error_class == error
        assert result.status == "partial"

    asyncio.run(run())


def test_unallowlisted_caller_failure_classification_is_unknown():
    async def run():
        observer = observer_at(0, 0)
        await pair(observer, PREFIXES[0], "failed")
        result = observer.finish(outcome="failed", error_class="synthetic-private-error")
        assert result.error_class is None
        assert result.phases[0].error_class is None
        assert "synthetic-private" not in result.model_dump_json()

    asyncio.run(run())


def test_actual_utc_timestamps_are_separate_from_native_timing_including_wall_reversal():
    async def run():
        local = timezone(timedelta(hours=2))
        begin = AT.astimezone(local)
        end = begin - timedelta(seconds=10)
        observer = observer_at(0, 5_000_000, wall_times=(begin, end))
        await pair(observer, PREFIXES[0])
        result = observer.finish()
        phase = result.phases[0]
        assert phase.started_at == AT
        assert phase.finished_at == AT - timedelta(seconds=10)
        assert phase.started_at.tzinfo is UTC and phase.finished_at.tzinfo is UTC
        assert phase.duration_ms == "5"
        assert "reversed_wall_clock" in phase.issues
        assert result.status == "partial"

    asyncio.run(run())


@pytest.mark.parametrize("native", [(1, 0), (0, ((2**63) * 1_000_000))])
def test_invalid_native_intervals_remain_unknown(native):
    async def run():
        observer = observer_at(*native)
        await pair(observer, PREFIXES[0])
        result = observer.finish()
        assert result.phases[0].duration_ms is None
        assert result.phases[0].status == "incomplete"
        assert "invalid_monotonic_interval" in result.phases[0].issues

    asyncio.run(run())


def test_invalid_wall_clock_does_not_replace_or_invent_native_measurement():
    async def run():
        observer = observer_at(0, 4_000_000, wall_times=(AT.replace(tzinfo=None), AT))
        await pair(observer, PREFIXES[0])
        result = observer.finish()
        assert result.phases[0].started_at is None
        assert result.phases[0].duration_ms == "4"
        assert "wall_clock_error" in result.phases[0].issues
        assert result.status == "partial"

    asyncio.run(run())


def test_owned_loopback_http_peer_proves_pinned_native_vocabulary_and_connection_reuse():
    async def run():
        assert httpcore.__version__ == "1.0.9"
        assert httpx.__version__ == "0.28.1"
        handlers: set[asyncio.Task] = set()
        connections = 0

        async def peer(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
            nonlocal connections
            connections += 1
            task = asyncio.current_task()
            handlers.add(task)
            try:
                for _ in range(2):
                    await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=3)
                    writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\n{}")
                    await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
                handlers.discard(task)

        server = await asyncio.start_server(peer, "127.0.0.1", 0, limit=8192)
        try:
            port = server.sockets[0].getsockname()[1]
            async with httpx.AsyncClient(trust_env=False, timeout=3, http2=False) as client:
                first, second = NetworkPhaseObserver(), NetworkPhaseObserver()
                for observer in (first, second):
                    response = await client.get(
                        f"http://127.0.0.1:{port}/owned-peer",
                        headers={"X-Esri-Authorization": "Bearer synthetic-private-callback-token"},
                        extensions={"trace": observer.trace},
                    )
                    assert response.content == b"{}"
                    assert response.status_code == 200
                fresh, reused = first.finish(), second.finish()
            assert connections == 1
            assert fresh.native_event_names == [
                f"{prefix}.{state}"
                for prefix in (PREFIXES[0], *PREFIXES[2:])
                for state in ("started", "complete")
            ]
            assert reused.native_event_names == [
                f"{prefix}.{state}" for prefix in PREFIXES[2:] for state in ("started", "complete")
            ]
            assert fresh.unobserved_phase_codes == [NetworkPhaseCode.TLS]
            assert reused.unobserved_phase_codes == [NetworkPhaseCode.CONNECT, NetworkPhaseCode.TLS]
            assert all(phase.duration_ms is not None for phase in fresh.phases + reused.phases)
            assert all(
                phase.started_at.tzinfo is UTC and phase.finished_at.tzinfo is UTC for phase in fresh.phases
            )
            assert "synthetic-private" not in fresh.model_dump_json() + reused.model_dump_json()
        finally:
            server.close()
            await server.wait_closed()
            for task in tuple(handlers):
                task.cancel()
            await asyncio.gather(*handlers, return_exceptions=True)

    asyncio.run(run())
