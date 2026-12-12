"""Reusable synthetic UI sources through actual readers and the real host runtime."""

import ssl
from collections import namedtuple
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID

import httpx
from pydantic import SecretStr

from app.agent import (
    AverageTimerSample,
    CounterFault,
    DiskLatencyReader,
    DiskLatencySource,
    DiskSource,
    IisPoolReader,
    IisPoolSource,
    IisW3cParser,
    InterfaceCounters,
    LatencyBatch,
    NetworkInterfaceReader,
    NetworkInterfaceSource,
    PhysicalMemory,
    PoolBatch,
    PoolCounters,
    RegistryProbe,
    RestartIndicatorReader,
    SystemHandleReader,
    SystemTimes,
    VolumeIdentity,
    VolumeLatencyRaw,
    WindowsMetricsReader,
)
from app.agent.models import AgentTelemetry, IisTelemetry
from app.monitoring.hosts.host_models import (
    ConfiguredHostReadGrant,
    ConfiguredHostSource,
    HostConnectionSettings,
)
from app.monitoring.hosts.host_runtime import HostMetricRuntime

COMPLETE_SOURCE = "fixture-host-complete"
PARTIAL_SOURCE = "fixture-host-partial"
READ_KEY = "synthetic-fixture-agent-read-key-0000000000000000"
_ORIGINS = {
    COMPLETE_SOURCE: "https://complete-agent.fixture.test",
    PARTIAL_SOURCE: "https://partial-agent.fixture.test",
}
_DiskUsage = namedtuple("DiskUsage", "total used free")


def fixture_host_configuration(portal_origin: str):
    sources = tuple(
        ConfiguredHostSource(
            key=key, connection=HostConnectionSettings(base_url=origin, read_key=SecretStr(READ_KEY))
        )
        for key, origin in _ORIGINS.items()
    )
    grants = (
        ConfiguredHostReadGrant(source=COMPLETE_SOURCE, portal_url=portal_origin, username="fixture-owner"),
        ConfiguredHostReadGrant(source=PARTIAL_SOURCE, portal_url=portal_origin, username="fixture-owner"),
        ConfiguredHostReadGrant(source=PARTIAL_SOURCE, portal_url=portal_origin, username="fixture-reader"),
    )
    return sources, grants


class _SyntheticWindowsDriver:
    supported = True

    def __init__(self, partial: bool):
        self._partial = partial
        # Kernel includes idle; delta total=100, delta idle=64 gives actual synthetic 36%.
        self._samples = iter((SystemTimes(20, 100, 100), SystemTimes(84, 200, 100)))

    def system_times(self):
        return next(self._samples)

    def physical_memory(self):
        if self._partial:
            raise OSError("Synthetic memory source unavailable.")
        return PhysicalMemory(16 * 1024**3, 8 * 1024**3)


class _SyntheticNetworkDriver:
    """Opt-in synthetic counters; never resolves or reads a host interface."""

    supported = True

    def __init__(self, partial: bool):
        self._partial = partial

    def interface_counters(self, interface):
        if self._partial:
            raise OSError("Synthetic interface unavailable.")
        if interface == NETWORK_GUIDS[0]:
            return InterfaceCounters(2**64 - 1, 0, 0, 7, 0, 2**53 + 1)
        return InterfaceCounters(1024, 2048, 0, 0, 0, 0)


NETWORK_IDS = ("resource-f3000001", "resource-f3000002")
NETWORK_GUIDS = (
    UUID("6f1d3c5a-0000-4000-8000-00000000f301"),
    UUID("6f1d3c5a-0000-4000-8000-00000000f302"),
)


LATENCY_IDS = ("resource-f4000001", "resource-f4000002")
LATENCY_PRIVATE = (
    "\\\\?\\volume{6f1d3c5a-0000-4000-8000-00000000f401}\\",
    "\\\\?\\volume{6f1d3c5a-0000-4000-8000-00000000f402}\\",
    "\\Device\\HarddiskVolume41",
    "\\Device\\HarddiskVolume42",
)
_LATENCY_FREQUENCY = 10_000_000  # Synthetic 100 ns counter frequency.


class _SyntheticLatencyDriver:
    """Opt-in synthetic raw counters; never opens PDH or inspects a host volume."""

    supported = True

    def __init__(self, partial: bool):
        self._partial = partial
        self._collections = iter((10.0, 14.0))

    @staticmethod
    def _volume(index, read, write, stamp):
        identity = VolumeIdentity(LATENCY_PRIVATE[index], LATENCY_PRIVATE[index + 2])
        return VolumeLatencyRaw(
            identity,
            AverageTimerSample(*read, _LATENCY_FREQUENCY, stamp),
            AverageTimerSample(*write, _LATENCY_FREQUENCY, stamp),
        )

    def sample(self, drives):
        collected_at = next(self._collections)
        if self._partial:
            raise OSError("Synthetic latency source unavailable.")
        second = collected_at > 10.0
        stamp = 2_000_000_000 if second else 1_000_000_000
        exact = 2**53 + 1
        # Volume one: 4 reads over 100 000 ticks (2.5 ms); 2**53 + 1 writes at 0.0001 ms each.
        # Volume two: 1 read with zero added ticks (measured 0 ms) and no completed writes.
        return LatencyBatch(
            collected_at,
            (
                self._volume(
                    0, (100_000, 4) if second else (0, 0), (exact, exact) if second else (0, 0), stamp
                ),
                self._volume(1, (500, 8 if second else 7), (900, 3), stamp),
            ),
        )


HANDLE_COUNT = 2**32 - 1  # Synthetic unsigned DWORD boundary; never a native sample.


class _SyntheticHandleDriver:
    """Opt-in synthetic system count; never loads psapi or samples the host."""

    supported = True

    def __init__(self, partial: bool):
        self._partial = partial

    def handle_count(self):
        if self._partial:
            raise OSError("Synthetic handle source unavailable.")
        return HANDLE_COUNT


class _SyntheticRestartDriver:
    """Opt-in synthetic presence outcomes; never loads advapi32 or reads the registry."""

    supported = True

    def __init__(self, partial: bool):
        self._partial = partial

    def probe(self, indicator):
        if not self._partial:
            # Complete: one observed and two not observed; each is known evidence.
            return RegistryProbe.PRESENT if indicator == "component_servicing" else RegistryProbe.ABSENT
        if indicator == "windows_update":
            return RegistryProbe.DENIED
        if indicator == "delayed_file_operations":
            raise OSError("Synthetic restart indicator unavailable.")
        return RegistryProbe.PRESENT


POOL_IDS = ("resource-f5000001", "resource-f5000002")
POOL_LABELS = ("Portal gateway pool", "Server gateway pool")
POOL_PRIVATE = ("FixturePrivatePortalPool", "FixturePrivateServerPool")


class _SyntheticPoolDriver:
    """Opt-in synthetic counters; never loads PDH or reads a host pool."""

    supported = True

    def __init__(self, partial: bool):
        self._partial = partial

    def sample(self, pools):
        if self._partial:
            # One reported second instance withholds both facts; the other pool's name is not reported.
            return PoolBatch(
                (
                    PoolCounters(CounterFault.AMBIGUOUS, CounterFault.AMBIGUOUS),
                    PoolCounters(CounterFault.NOT_REPORTED, 4),
                )
            )
        # Running with an observed zero recycle total, and disabled with twelve.
        return PoolBatch((PoolCounters(3, 0), PoolCounters(5, 12)))


def fixture_telemetry(
    *,
    partial: bool = False,
    network: bool = False,
    disk_latency: bool = False,
    handles: bool = False,
    restart_indicators: bool = False,
    iis_pools: bool = False,
) -> AgentTelemetry:
    checked_at = datetime.now(UTC)
    ticks = iter((10.0, 14.0))

    def disk_usage(_):
        if partial:
            raise OSError("Synthetic disk source unavailable.")
        return _DiskUsage(300 * 1024**3, 150 * 1024**3, 150 * 1024**3)

    windows = WindowsMetricsReader(
        _SyntheticWindowsDriver(partial),
        disks=(DiskSource("resource-f1000001", Path(Path(__file__).anchor)),),
        disk_usage=disk_usage,
        local_volume=lambda _: None,  # Explicit synthetic admission; never inspect the host volume.
        monotonic=lambda: next(ticks),
        clock=lambda: checked_at,
        network=NetworkInterfaceReader(
            tuple(NetworkInterfaceSource(*pair) for pair in zip(NETWORK_IDS, NETWORK_GUIDS, strict=True)),
            _SyntheticNetworkDriver(partial),
        )
        if network
        else None,
        disk_latency=DiskLatencyReader(
            tuple(
                DiskLatencySource(alias, drive)
                for alias, drive in zip(LATENCY_IDS, ("D:", "E:"), strict=True)
            ),
            _SyntheticLatencyDriver(partial),
        )
        if disk_latency
        else None,
        handles=SystemHandleReader(_SyntheticHandleDriver(partial)) if handles else None,
        restart_indicators=RestartIndicatorReader(_SyntheticRestartDriver(partial))
        if restart_indicators
        else None,
    )
    windows.read()  # Baseline only; synthetic time is injected and no OS sample occurs.
    report = windows.read()
    # Existing file events precede the capture; bounded historical log queries can observe them.
    event_at = checked_at - timedelta(minutes=5)
    date, time = event_at.strftime("%Y-%m-%d"), event_at.strftime("%H:%M:%S")
    data = (
        "#Fields: date time time-taken sc-status sc-substatus sc-win32-status cs-uri-stem cs-uri-query cs-username c-ip\n"
        f"{date} {time} 0 200 0 0 /fixture-private token=fixture-private fixture-user 10.0.0.1\n"
        f"{date} {time} 0 403 0 0 /fixture-private token=fixture-private fixture-user 10.0.0.1\n"
        f"{date} {time} 1500 500 0 64 /fixture-private token=fixture-private fixture-user 10.0.0.1\n"
    ).encode()
    iis = IisTelemetry(checked_at=checked_at, files=(IisW3cParser().parse(data, "resource-f2000001"),))
    pools = (
        IisPoolReader(
            tuple(IisPoolSource(*item) for item in zip(POOL_IDS, POOL_LABELS, POOL_PRIVATE, strict=True)),
            _SyntheticPoolDriver(partial),
            clock=lambda: checked_at,
        ).read()
        if iis_pools
        else None
    )
    return AgentTelemetry(checked_at=checked_at, windows=report, iis=iis, iis_pools=pools)


class _FixtureResponseStream(httpx.AsyncByteStream):
    def __init__(self, body: bytes):
        self._body = body

    async def __aiter__(self):
        yield self._body


class FixtureAgentHandler:
    """Only configured synthetic origins and the fixed authenticated telemetry GET."""

    def __init__(
        self,
        *,
        network: bool = False,
        disk_latency: bool = False,
        handles: bool = False,
        restart_indicators: bool = False,
        iis_pools: bool = False,
    ):
        self.contacts: list[httpx.Request] = []
        self._network = network
        self._disk_latency = disk_latency
        self._handles = handles
        self._restart_indicators = restart_indicators
        self._iis_pools = iis_pools

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        self.contacts.append(request)
        source = next(
            (key for key, origin in _ORIGINS.items() if str(request.url) == origin + "/v1/telemetry"), None
        )
        if source is None or request.method != "GET" or request.url.query:
            return httpx.Response(
                404, stream=_FixtureResponseStream(b"{}"), headers={"content-type": "application/json"}
            )
        if request.headers.get("x-agent-read-key") != READ_KEY or any(
            header in request.headers for header in ("cookie", "origin", "authorization")
        ):
            return httpx.Response(
                401, stream=_FixtureResponseStream(b"{}"), headers={"content-type": "application/json"}
            )
        body = (
            fixture_telemetry(
                partial=source == PARTIAL_SOURCE,
                network=self._network,
                disk_latency=self._disk_latency,
                handles=self._handles,
                restart_indicators=self._restart_indicators,
                iis_pools=self._iis_pools,
            )
            .model_dump_json()
            .encode()
        )
        return httpx.Response(
            200, stream=_FixtureResponseStream(body), headers={"content-type": "application/json"}
        )


@asynccontextmanager
async def fixture_host_runtime(portal_origin: str, console_origin: str, gate):
    sources, grants = fixture_host_configuration(portal_origin)
    # MockTransport performs no TLS connection or native host source read. This
    # client/context pair preserves the production runtime's verification contract.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(FixtureAgentHandler()),
        base_url=console_origin,
        verify=context,
        follow_redirects=False,
    ) as client:
        yield HostMetricRuntime(sources, grants, client, gate, tls_context=context)
