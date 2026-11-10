"""Two fixed English APP_POOL_WAS counters for configured local pool names; no enumeration or action."""

import ctypes
import os
import platform as host_platform
import re
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from . import native_pdh

COUNTER_NAMES = ("Current Application Pool State", "Total Application Pool Recycles")
# Counter Types: PERF_COUNTER_RAWCOUNT, a DWORD shown without averaging. Nothing else is converted.
PERF_COUNTER_RAWCOUNT = 0x00010000
# PDH error codes: the only status that establishes that a requested instance was not reported.
PDH_CSTATUS_NO_INSTANCE = 0x800007D1
MAX_POOLS = 8
# Each pool adds both counters for its literal name and for a backend-built second-instance probe.
MAX_COUNTERS = MAX_POOLS * len(COUNTER_NAMES) * 2
MAX_SELECTOR = 64
# ASCII literal names only: no wildcard, parenthesis, index, separator, control or edge space.
_SELECTOR = re.compile(r"[A-Za-z0-9._-](?:[A-Za-z0-9 ._-]{0,62}[A-Za-z0-9._-])?")


def valid_selector(value: object) -> bool:
    return type(value) is str and _SELECTOR.fullmatch(value) is not None and value.casefold() != "_total"


def counter_path(pool: str, counter: str, *, second_instance: bool = False) -> str:
    """A local, language-neutral path from a validated literal name, a fixed counter and fixed #1."""
    if not valid_selector(pool) or counter not in COUNTER_NAMES or type(second_instance) is not bool:
        raise ValueError("Configured application pool rejected.")
    instance = f"{pool}#1" if second_instance else pool
    return f"\\APP_POOL_WAS({instance})\\{counter}"


class CounterFault(Enum):
    UNAVAILABLE = "unavailable"
    NOT_REPORTED = "not_reported"
    UNSUPPORTED = "unsupported"
    AMBIGUOUS = "ambiguous"
    AMBIGUITY_UNVERIFIED = "ambiguity_unverified"


@dataclass(frozen=True)
class PoolCounters:
    """Raw FirstValue of each fixed counter, or why it was withheld. No name or native time."""

    state: int | CounterFault
    recycles: int | CounterFault


@dataclass(frozen=True)
class PoolBatch:
    pools: tuple[PoolCounters, ...]


class IisPoolDriver(Protocol):
    @property
    def supported(self) -> bool: ...

    def sample(self, pools: tuple[str, ...]) -> PoolBatch: ...


class _Probe(Enum):
    ABSENT = "absent"  # ERROR_SUCCESS with raw CStatus PDH_CSTATUS_NO_INSTANCE.
    PRESENT = "present"  # ERROR_SUCCESS with a usable raw CStatus.
    UNKNOWN = "unknown"  # Anything else never proves absence.


class NativeIisPoolDriver:
    """Load pdh.dll lazily from System32; constructing a reader does not sample the host.

    Every native call is synchronous. Nothing here can interrupt a blocked PDH call; the
    caller's existing single read gate bounds blocked workers, not native call duration.
    """

    def __init__(self, *, platform: str | None = None, machine: str | None = None) -> None:
        system = os.name if platform is None else platform
        architecture = host_platform.machine() if machine is None else machine
        # Only the shared x64 raw-counter layout is interpreted; other architectures are unsupported.
        self._supported = system == "nt" and architecture.upper() == "AMD64"
        self._pdh = None

    @property
    def supported(self) -> bool:
        return self._supported

    def _api(self):
        if not self._supported:
            raise OSError("Native application pool counters are unavailable.")
        if not native_pdh.raw_layout_verified():
            raise OSError("Native application pool counter layout is unverified.")
        if self._pdh is None:
            self._pdh = native_pdh.load_system_pdh()
        return self._pdh

    def sample(self, pools: tuple[str, ...]) -> PoolBatch:
        if (
            not isinstance(pools, tuple)
            or not 1 <= len(pools) <= MAX_POOLS
            or not all(valid_selector(pool) for pool in pools)
            or len({pool.casefold() for pool in pools}) != len(pools)
        ):
            raise OSError("Configured application pools rejected.")
        pdh = self._api()
        query = ctypes.c_void_p()
        if pdh.PdhOpenQueryW(None, 0, ctypes.byref(query)) != native_pdh.ERROR_SUCCESS or not query.value:
            raise OSError("Native application pool query was not opened.")
        try:
            # Keyed by (pool index, counter index, second-instance probe); None was not admitted.
            handles: dict[tuple[int, int, bool], ctypes.c_void_p | None] = {}
            for index, pool in enumerate(pools):
                for position, name in enumerate(COUNTER_NAMES):
                    for probe in (False, True):
                        counter = ctypes.c_void_p()
                        status = pdh.PdhAddEnglishCounterW(
                            query, counter_path(pool, name, second_instance=probe), 0, ctypes.byref(counter)
                        )
                        admitted = status == native_pdh.ERROR_SUCCESS and counter.value
                        handles[(index, position, probe)] = counter if admitted else None
            if not any(handle is not None for handle in handles.values()):
                unavailable = PoolCounters(CounterFault.UNAVAILABLE, CounterFault.UNAVAILABLE)
                return PoolBatch(tuple(unavailable for _ in pools))
            # Success here does not mean every instance exists; each raw CStatus is inspected below.
            if pdh.PdhCollectQueryData(query) != native_pdh.ERROR_SUCCESS:
                raise OSError("Native application pool counters were not collected.")
            return PoolBatch(tuple(self._pool(pdh, handles, index) for index in range(len(pools))))
        finally:
            # Closing the query also releases every counter added to it; its status is not reported.
            pdh.PdhCloseQuery(query)

    @staticmethod
    def _raw(pdh, handle) -> tuple[int, int, native_pdh.PdhRawCounter]:
        counter_type, raw = ctypes.c_uint32(0), native_pdh.PdhRawCounter()
        status = pdh.PdhGetRawCounterValue(handle, ctypes.byref(counter_type), ctypes.byref(raw))
        return (status, counter_type.value, raw)

    def _probe(self, pdh, handle) -> _Probe:
        if handle is None:
            return _Probe.UNKNOWN
        status, _, raw = self._raw(pdh, handle)
        if status != native_pdh.ERROR_SUCCESS:
            return _Probe.UNKNOWN
        if raw.CStatus == PDH_CSTATUS_NO_INSTANCE:
            return _Probe.ABSENT
        return _Probe.PRESENT if raw.CStatus in native_pdh.USABLE_STATUS else _Probe.UNKNOWN

    def _primary(self, pdh, handle) -> int | CounterFault:
        if handle is None:
            return CounterFault.UNAVAILABLE
        status, counter_type, raw = self._raw(pdh, handle)
        if status != native_pdh.ERROR_SUCCESS:
            return CounterFault.UNAVAILABLE
        if raw.CStatus == PDH_CSTATUS_NO_INSTANCE:
            return CounterFault.NOT_REPORTED
        if raw.CStatus not in native_pdh.USABLE_STATUS:
            return CounterFault.UNAVAILABLE
        if counter_type != PERF_COUNTER_RAWCOUNT:
            return CounterFault.UNSUPPORTED
        # Raw FirstValue only; the native FILETIME is local time and is never interpreted.
        return raw.FirstValue

    def _pool(self, pdh, handles, index: int) -> PoolCounters:
        values, probes = [], []
        for position in range(len(COUNTER_NAMES)):
            values.append(self._primary(pdh, handles[(index, position, False)]))
            probes.append(self._probe(pdh, handles[(index, position, True)]))
        if _Probe.PRESENT in probes:
            # A reported second instance on either counter makes the name ambiguous for both facts.
            return PoolCounters(CounterFault.AMBIGUOUS, CounterFault.AMBIGUOUS)
        admitted = [
            value
            if isinstance(value, CounterFault) or probe is _Probe.ABSENT
            else CounterFault.AMBIGUITY_UNVERIFIED
            for value, probe in zip(values, probes, strict=True)
        ]
        return PoolCounters(*admitted)
