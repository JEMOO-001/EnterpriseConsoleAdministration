"""Explicitly configured network interfaces; independent per-interface evidence with no continuity."""

import re
from dataclasses import dataclass, field
from uuid import UUID

from pydantic import TypeAdapter

from .models import U64_MAX, IssueCode, NetworkInterfaceMeasurement, OpaqueResourceId, issues
from .native_network import (
    InterfaceIdentityMismatch,
    NativeNetworkInterfaceDriver,
    NetworkInterfaceDriver,
    NetworkInterfaceUnsupported,
)

_GUID = re.compile(r"[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}")
_COUNTERS = (
    "received_bytes",
    "sent_bytes",
    "receive_error_packets",
    "transmit_error_packets",
    "receive_discard_packets",
    "transmit_discard_packets",
)


@dataclass(frozen=True)
class NetworkInterfaceSource:
    """An opaque exported alias for one backend-only interface GUID."""

    resource_id: str
    interface_guid: UUID | str = field(repr=False)

    def __post_init__(self) -> None:
        # Exactly a str alias: no bytes/bytearray/subclass coercion, so collision checks
        # compare the same value the agent emits.
        if type(self.resource_id) is not str:
            raise ValueError("A configured opaque network alias is required.")
        TypeAdapter(OpaqueResourceId).validate_python(self.resource_id, strict=True)
        value = self.interface_guid
        if isinstance(value, str):
            text = value[1:-1] if value.startswith("{") and value.endswith("}") else value
            # Errors never echo the configured GUID.
            if not text.isascii() or _GUID.fullmatch(text) is None:
                raise ValueError("A configured network interface GUID is required.")
            value = UUID(text)
        if not isinstance(value, UUID) or value.int == 0:
            raise ValueError("A configured network interface GUID is required.")
        object.__setattr__(self, "interface_guid", value)


def _counter(value: object) -> bool:
    return type(value) is int and 0 <= value <= U64_MAX


class NetworkInterfaceReader:
    MAX_INTERFACES = 8

    def __init__(
        self,
        sources: tuple[NetworkInterfaceSource, ...] = (),
        driver: NetworkInterfaceDriver | None = None,
    ) -> None:
        if (
            not isinstance(sources, tuple)
            or not all(isinstance(source, NetworkInterfaceSource) for source in sources)
            or len(sources) > self.MAX_INTERFACES
            or len({source.resource_id for source in sources}) != len(sources)
            or len({source.interface_guid for source in sources}) != len(sources)
        ):
            raise ValueError("At most eight distinct configured network interfaces are allowed.")
        self._sources = sources
        self._driver = driver or NativeNetworkInterfaceDriver()

    @property
    def resource_ids(self) -> frozenset[str]:
        return frozenset(source.resource_id for source in self._sources)

    def read(self) -> tuple[NetworkInterfaceMeasurement, ...]:
        if self._sources and not self._driver.supported:
            return tuple(
                self._unavailable(source, IssueCode.PLATFORM_UNSUPPORTED) for source in self._sources
            )
        return tuple(self._interface(source) for source in self._sources)

    @staticmethod
    def _unavailable(source: NetworkInterfaceSource, code: IssueCode) -> NetworkInterfaceMeasurement:
        return NetworkInterfaceMeasurement(
            resource_id=source.resource_id, completeness="unavailable", issues=issues(code)
        )

    def _interface(self, source: NetworkInterfaceSource) -> NetworkInterfaceMeasurement:
        try:
            counters = self._driver.interface_counters(source.interface_guid)
            values = {name: getattr(counters, name) for name in _COUNTERS}
        except NetworkInterfaceUnsupported:
            return self._unavailable(source, IssueCode.NETWORK_INTERFACE_UNSUPPORTED)
        except InterfaceIdentityMismatch:
            return self._unavailable(source, IssueCode.INVALID_NETWORK_SAMPLE)
        except Exception:
            return self._unavailable(source, IssueCode.SOURCE_UNAVAILABLE)
        if not all(_counter(value) for value in values.values()):
            return self._unavailable(source, IssueCode.INVALID_NETWORK_SAMPLE)
        # Raw observations only: no baseline, delta, rate or cross-interface total.
        return NetworkInterfaceMeasurement(
            resource_id=source.resource_id,
            completeness="complete",
            **{name: str(value) for name, value in values.items()},
        )
