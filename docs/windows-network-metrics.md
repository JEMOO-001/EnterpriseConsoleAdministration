# Windows network-interface counters

The optional standalone agent can now report read-only Windows network counters
for interfaces that are **explicitly configured** on the agent. It never discovers
host interfaces. If no interfaces are configured (the default), nothing is read
and the wire shape stays as it was before this feature.

These values are native cumulative counter observations. The reset time and
counter lifetime are unknown. They are not rates, packet-loss percentages,
utilization, a host-wide total, alerts, health or a cause.

## Configuration (agent-local, backend only)

```python
from pathlib import Path

from app.agent import (
    DiskSource, LocalAgentReader, NetworkInterfaceReader, NetworkInterfaceSource,
    WindowsMetricsReader,
)

# Operator-controlled configuration. `operator_interface_guid` must be supplied by
# the deployment: the approved interface's GUID as a uuid.UUID or canonical text.
reader = LocalAgentReader(
    windows=WindowsMetricsReader(
        disks=(DiskSource("resource-00000001", Path("D:/")),),
        network=NetworkInterfaceReader((
            NetworkInterfaceSource("resource-00000003", operator_interface_guid),
        )),
    ),
)
```

This is a configuration example only. It needs an operator-approved interface GUID,
supplied by the deployment before the reader is constructed; no GUID is shipped, and
a placeholder string would be refused by validation.

- `NetworkInterfaceSource(resource_id, interface_guid)` pairs one opaque exported
  alias (`resource-[0-9a-f]{8,32}`) with one interface GUID. The GUID may be a
  `uuid.UUID` or canonical `8-4-4-4-12` text, optionally in braces, in either case.
  Nil and malformed GUIDs are refused. The GUID is excluded from `repr`, and
  validation errors never echo it.
- `NetworkInterfaceReader(sources=(), driver=None)` accepts at most **eight**
  sources. Aliases and normalized GUIDs must both be unique. `WindowsMetricsReader`
  also refuses an alias that is already used by a configured disk.
- The operator gets the interface GUID out of band; for example, the
  `InterfaceGuid` that the host's administrative tooling reports. The agent never
  runs such a command. Pick the real interfaces you want to observe. Teamed,
  virtual-switch or filter interfaces can overlap, so don't sum them.

GUIDs, native aliases, descriptions, MAC addresses, interface indexes and LUIDs
never leave the agent process. Only the opaque alias crosses the HTTP boundary.

## Native boundary

`NativeNetworkInterfaceDriver` implements `NetworkInterfaceDriver`:

```python
class NetworkInterfaceDriver(Protocol):
    @property
    def supported(self) -> bool: ...
    def interface_counters(self, interface: UUID) -> InterfaceCounters: ...
```

- It is supported only on Windows x64 (`platform.machine() == "AMD64"`). Other
  platforms and architectures report `platform_unsupported` without loading any
  library.
- `iphlpapi.dll` loads lazily, only from System32
  (`LOAD_LIBRARY_SEARCH_SYSTEM32`).
- Before any call, the ctypes `MIB_IF_ROW2` mirror must match the documented x64
  layout: 1352 bytes, with pinned offsets for the identity and counter fields.
  The members are fixed-width, WCHAR arrays are `c_uint16[257]`, and enums are
  32-bit. A mismatch fails closed as `source_unavailable`.
- Each read:
  1. calls [`ConvertInterfaceGuidToLuid`](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-convertinterfaceguidtoluid)
     for the configured GUID; the LUID is never cached;
  2. calls [`GetIfEntry2`](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-getifentry2)
     with that LUID;
  3. requires the returned row's LUID and GUID to match, otherwise reports
     `invalid_network_sample`;
  4. refuses `IF_TYPE_SOFTWARE_LOOPBACK`, which reports
     `network_interface_unsupported`;
  5. returns only `InOctets`, `OutOctets`, `InErrors`, `OutErrors`, `InDiscards` and
     `OutDiscards` ([`MIB_IF_ROW2`](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/ns-netioapi-mib_if_row2)).
- There is no `GetIfTable2` enumeration, no process or command execution, and no
  host setting change.

## Contract

`WindowsTelemetry.network` is a tuple of at most eight `NetworkInterfaceMeasurement`
items, sampled at the Windows report's `checked_at` (the start of the synchronous
Windows read):

| Field | Meaning |
|---|---|
| `resource_id` | Configured opaque alias |
| `completeness` | `complete` or `unavailable` (never `partial`) |
| `issues` | Fixed typed codes; `complete` has none, `unavailable` has at least one |
| `received_bytes`, `sent_bytes` | `InOctets`, `OutOctets` |
| `receive_error_packets`, `transmit_error_packets` | `InErrors`, `OutErrors` |
| `receive_discard_packets`, `transmit_discard_packets` | `InDiscards`, `OutDiscards` |
| `counter_semantics` | Always `native_cumulative_counter` |

- **Counter format:** canonical unsigned 64-bit **decimal strings**: ASCII digits
  only, no sign, padding or leading zero, ≤ 18446744073709551615. The text format
  survives HTTP, retained JSON and browser display exactly, which JSON numbers
  cannot do above 2^53.
- **Zero and unknown:** a measured zero is `"0"`. When a read fails, is invalid or
  is unsupported, all six counters are `null`.
- **Independence:** each interface is read on its own. Failures are independent of
  each other and of CPU, memory, disks and IIS.
- **No continuity:** the reader keeps no baseline. After a restart, reset or
  interface change it reports the new raw value, with no delta and no continuity
  claim.

**Wire compatibility:** when no interfaces are configured, the `network` key is
omitted from the serialized `windows` object, through a Pydantic `model_serializer`
wrap. The output is therefore the pre-network shape, and an older Console, whose
models forbid extra fields, keeps accepting the agent. Once interfaces are
enabled, an older Console refuses the response as `INVALID_RESPONSE`. **Upgrade the
Console before enabling interfaces on an agent.** A new Console treats a missing
`network` key (old agent or retained snapshot) as an empty tuple.

## Console, retention and browser

- **Console checks:** the transport validates each network item's issue messages
  against fixed codes, then strictly revalidates the DTO. It also requires disk and
  network aliases to be unique across both sets.
- **Availability:** a configured interface that is unavailable makes the host result
  `partial`. It does not discard CPU/memory/disk/IIS evidence.
- **Interpretation:** a fourth fixed interpretation note covers network values.
  Retained snapshots with the earlier three notes stay valid.
- **Retention:** the network list sits under the Windows report, so the existing
  freshness checks and retention sanitizer apply unchanged; an expired Windows
  sample drops its counters. There is no new persistence, scheduler or migration.
- **Selected-hour captures** (`docs/metric-capture-history.md`) project the
  interface list beside CPU/memory.
- **Browser parser:** copies only allowlisted fields. Issue codes must come from a
  fixed list and messages must match them. A missing list means `[]`. Display uses
  `BigInt` grouping and shows `Unknown` for null.
- **UI:** Windows & IIS shows the sample time, configured scope, a captioned
  contained table and an explicit empty state.

## Verification

- **Backend:** `python scripts/backend.py check --slice host-network` (explicit file
  targets) passed Ruff lint/15-file formatting and **309 tests**, with one existing
  TestClient/httpx deprecation warning.
- **Synthetic tests cover:**
  - row size and offsets, and a fail-closed layout mismatch before any native call;
  - GUID-to-LUID resolution on every read;
  - native failure statuses, GUID/LUID mismatch and loopback;
  - unsupported platforms and architectures;
  - exact maximum and zero values, and invalid counters;
  - independent failures, and the absence of any continuity claim;
  - configuration bounds, duplicate and colliding aliases, invalid and nil GUIDs;
  - privacy sentinels, and the disabled-network legacy wire shape;
  - production agent-app composition;
  - Console route behaviour: availability, rejections, legacy payloads, grant denial
    and sign-out during a held read;
  - retention and legacy reopening;
  - saved collector snapshots and the selected-hour API.
- **Native boundary in tests:** only the loaded DLL object or the driver is
  replaced; no host DLL or interface is touched.
- **Frontend:** 203 tests, lint, Prettier and the TypeScript/production build pass.
  Parser regressions cover newline, CRLF, CR, U+2028/2029/0085 and whitespace
  around counters and aliases (refused), plus the exact maximum and measured zero.
- **Alias type:** aliases must be exactly `str`; bytes, bytearray and str subclasses
  are refused at construction.
- **Empty display:** an empty or omitted network list says scope and evidence were
  not reported; it never asserts zero configured interfaces.

### Independent review and consolidated proof (2026-10-20)

Claude wrote all production, test, runner and feature-doc changes. Codex wrote only
the assignment, review and controller records, and ran the gates below
independently. Codex reviewed the implementation, the existing and new test
changes, the strict-alias and empty-scope fixes, and the setup-example correction.

Codex had claimed the JavaScript anchors accepted a final line terminator. That
claim was disproved: the original parser already refused those inputs. The
regression test was kept and the parser left unchanged.

No source or test blocker remains.

| Gate | Result |
|---|---|
| Backend focused `host-network` (owned 80254) | Exit 0; 309 passed in 42.35 s; one existing TestClient/httpx warning; Ruff/15-file formatting clear |
| Frontend | 203 tests passed in 579.26 ms; lint 0 warnings/errors; format check, TypeScript and production build pass (main 467.62 kB, history 95.35 kB) |
| Consolidated backend (owned 64610) | Exit 0; 4021 passed, 13 environment skips, one existing TestClient/httpx deprecation warning, in 510.11 s; Ruff/381-file formatting clear |

No product or test file changed during the consolidated run.

**This local checkpoint is verified.** That does not complete step 6, step 7, the
security checklist, deployment or the Console.

**Pending:**
- Real Windows native acceptance: DLL load, struct layout and counter behaviour on
  the deployment host, and operator GUID provisioning.
- Mounted, keyboard and responsive browser proof.
- A synthetic UI-fixture network seed (`ui_fixture.py` was outside this task's
  scope).
