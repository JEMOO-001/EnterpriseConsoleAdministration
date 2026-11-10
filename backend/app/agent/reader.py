"""Composition boundary for an optional agent, independent of Console sessions."""

from collections.abc import Callable
from datetime import datetime, timezone
from typing import Protocol

from .models import AgentTelemetry, IisPoolTelemetry, IisTelemetry, WindowsTelemetry


class AgentReader(Protocol):
    def read(self) -> AgentTelemetry: ...


class WindowsReader(Protocol):
    def read(self) -> WindowsTelemetry: ...


class IisReader(Protocol):
    def read(self) -> IisTelemetry: ...


class IisPoolReaderProtocol(Protocol):
    def read(self) -> IisPoolTelemetry: ...


class LocalAgentReader:
    def __init__(
        self,
        *,
        windows: WindowsReader | None = None,
        iis: IisReader | None = None,
        iis_pools: IisPoolReaderProtocol | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._windows = windows
        self._iis = iis
        # Optional and separate from W3C files; when absent no pool counter is read.
        self._iis_pools = iis_pools
        self._clock = clock

    def read(self) -> AgentTelemetry:
        return AgentTelemetry(
            checked_at=self._clock(),
            windows=self._windows.read() if self._windows is not None else None,
            iis=self._iis.read() if self._iis is not None else None,
            iis_pools=self._iis_pools.read() if self._iis_pools is not None else None,
        )
