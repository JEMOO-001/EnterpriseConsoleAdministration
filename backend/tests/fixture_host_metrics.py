"""Reusable synthetic UI sources through actual readers and the real host runtime."""

import ssl
from collections import namedtuple
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from pydantic import SecretStr

from app.agent import DiskSource, IisW3cParser, PhysicalMemory, SystemTimes, WindowsMetricsReader
from app.agent.models import AgentTelemetry, IisTelemetry
from app.monitoring.host_models import ConfiguredHostReadGrant, ConfiguredHostSource, HostConnectionSettings
from app.monitoring.host_runtime import HostMetricRuntime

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


def fixture_telemetry(*, partial: bool = False) -> AgentTelemetry:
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
    return AgentTelemetry(checked_at=checked_at, windows=report, iis=iis)


class _FixtureResponseStream(httpx.AsyncByteStream):
    def __init__(self, body: bytes):
        self._body = body

    async def __aiter__(self):
        yield self._body


class FixtureAgentHandler:
    """Only configured synthetic origins and the fixed authenticated telemetry GET."""

    def __init__(self):
        self.contacts: list[httpx.Request] = []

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
        body = fixture_telemetry(partial=source == PARTIAL_SOURCE).model_dump_json().encode()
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
