# Windows logical-volume disk latency

The optional standalone agent can report read-only read and write latency for local
volumes that are **explicitly configured** on the agent. It never discovers volumes.
If no volume is configured (the default), nothing is read and the wire shape stays
as it was before this feature.

Each value is an **observed native counter-delta mean**: the change in accumulated
operation time divided by the change in completed operations between two agent
samples of the same configured volume. It is not guaranteed to cover every I/O in
the interval, and it is not a host total, saturation, alert, health verdict or
cause. The spec's disk-latency thresholds are deliberately not applied.

## Configuration (agent-local, backend only)

```python
from pathlib import Path

from app.agent import (
    DiskLatencyReader, DiskLatencySource, DiskSource, LocalAgentReader, WindowsMetricsReader,
)

reader = LocalAgentReader(
    windows=WindowsMetricsReader(
        disks=(DiskSource("resource-00000001", Path("D:/")),),
        disk_latency=DiskLatencyReader((DiskLatencySource("resource-00000005", "D:"),)),
    ),
)
```

- `DiskLatencySource(resource_id, drive)` pairs one opaque exported alias
  (`resource-[0-9a-f]{8,32}`) with one local drive selector: exactly one ASCII
  letter and a colon, optionally followed by one slash (`D:`, `d:/`, `D:\`). It is
  normalized to `D:`. Both values must be exactly `str`. The drive is excluded from
  `repr`, and validation errors never echo it.
- `DiskLatencyReader(sources=(), driver=None, *, max_interval_seconds=120)` accepts
  at most **eight** sources with unique aliases and unique drives. The interval
  limit must be greater than one second and at most 3600 seconds.
- **Separate alias namespace.** Latency aliases are not disk-capacity aliases:
  - a capacity root can be a non-drive path, while latency needs a drive-letter
    counter instance;
  - capacity is an instantaneous path read, while latency is a windowed delta;
  - selected-hour captures deliberately never project disk-capacity IDs.

  `WindowsMetricsReader` refuses a latency alias already used by a disk or network
  source, and the Console requires all three sets to be disjoint. Network alias
  guarantees are unchanged.

Drive letters, volume GUID paths, NT device names and counter paths never leave
the agent process. Only the opaque alias crosses the HTTP boundary.

## Native boundary

`NativeDiskLatencyDriver` implements `DiskLatencyDriver`:
`supported` plus `sample(drives) -> LatencyBatch(collected_at, volumes)`.

- **Supported platform:** Windows x64 only. `pdh.dll` and `kernel32.dll` load lazily
  and only from System32 (`LOAD_LIBRARY_SEARCH_SYSTEM32`). First the `PDH_RAW_COUNTER`
  layout must be verified: 40 bytes, offsets CStatus 0, TimeStamp 4, FirstValue 16,
  SecondValue 24, MultiCount 32. Other platforms report `platform_unsupported`
  without loading anything.
- **One batch per existing agent read**, with one query that is always closed:
  1. **Identity before.** For each configured drive the driver reads an agent-local
     identity:
     - the existing admission rule, `NativeLocalVolumeAdmission.device()`:
       `DRIVE_FIXED` and a direct `\Device\HarddiskVolumeN` mapping;
     - [`GetVolumeNameForVolumeMountPointW`](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-getvolumenameforvolumemountpointw),
       which must return a `\\?\Volume{GUID}\` path.

     Unadmitted volumes get no counter.
  2. **Open and add.** `PdhOpenQueryW(NULL, …)` opens local real-time data only.
     `PdhAddEnglishCounterW` then adds `\LogicalDisk(X:)\Avg. Disk sec/Read` and
     `…/Write`. Paths are built only from the validated letter, with no machine
     name, wildcard or caller string.
  3. **Collect.** Exactly one `PdhCollectQueryData`. The agent monotonic time is
     taken immediately after it returns.
  4. **Read raw values.** For each counter,
     [`PdhGetRawCounterValue`](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetrawcountervalue)
     must return success **and** the counter `CStatus` must be valid or new data.
     Function success with `PDH_CSTATUS_NO_INSTANCE` is unavailable. The returned
     counter type must be `PERF_AVERAGE_TIMER` (decimal 805438464), and
     [`PdhGetCounterTimeBase`](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetcountertimebase)
     must succeed.
  5. **Identity after.** The identity is read again. If it differs from the
     identity before the collection, the volume is unavailable with
     `volume_identity_changed`.
  6. **Close.** `PdhCloseQuery` runs in `finally` on every path after a successful
     open. A failed open or collect fails the whole batch.
- **Not used:** `IOCTL_DISK_PERFORMANCE` (documented to enable counters), diskperf,
  WMI, PowerShell, registry writes, services, processes or setting changes. No
  enumeration.
- **Blocking (honest limit).** PDH and kernel32 calls are synchronous and nothing
  here can interrupt them.
  - The Console's existing 10-second read deadline stops the *Console* waiting; it
    is not a native-call timeout.
  - The agent's existing single non-blocking read gate keeps at most one worker
    blocked; overlapping reads get `agent_busy`.
  - No thread, worker, collector or sleep is added. The first collection may be
    slower while Windows loads its disk performance provider.

## Calculation, state and time semantics

[Calculating Counter Values](https://learn.microsoft.com/en-us/windows/win32/perfctrs/calculating-counter-values)
documents: mean seconds = Δnumerator / frequency / Δoperation base. The agent
computes `Δticks × 1000 / (frequency × Δoperations)` milliseconds. This is real
division of exact Python integers, with no floor division and no truncated
intermediate ratio. Completed-operation deltas are exported as exact unsigned-64
decimal text.

The reader keeps a private baseline per alias, in memory only. Per volume and per
read, the rules are evaluated in this order:

| Condition | Result | Baseline |
|---|---|---|
| Driver unsupported / batch failed / malformed batch | `unavailable`: `platform_unsupported`, `source_unavailable` or `invalid_disk_latency_sample` | all cleared |
| Native fault for this volume | `unavailable`: `source_unavailable`, `disk_latency_unsupported` or `volume_identity_changed` | dropped |
| Invalid raw values: not exactly `int` (`bool` refused), negative, numerator or base above 2⁶³−1, frequency ≤ 0, timestamp 0, read and write timestamps differ | `unavailable / invalid_disk_latency_sample` | dropped |
| No baseline yet (first read, restart, reappearance) | `partial / first_disk_latency_sample` | stored |
| Interval non-finite, zero or negative (backwards clock) | `unavailable / invalid_disk_latency_sample` | dropped, never reused |
| Volume GUID path, device name or frequency changed | `partial / volume_identity_changed` | replaced |
| Interval above the limit | `partial / stale_disk_latency_sample` | replaced |
| Negative numerator or operation delta, or time without operations | `partial / disk_latency_counter_reset` | replaced |
| Provider timestamp did not advance | `partial / disk_latency_timing_incoherent` | replaced |
| Positive interval below one second | `partial / short_disk_latency_interval` | **earlier baseline kept** |
| Mean non-finite, above 3,600,000 ms, or positive time yielding zero | `unavailable / invalid_disk_latency_sample` | dropped |
| Otherwise | `complete`, or `partial` with `no_completed_reads` / `no_completed_writes` for each idle direction | replaced |

Identity, type, frequency, reset and impossible tick/count checks all run before a
baseline is retained or reused.

- **Zero and unknown.**
  - A direction with completed operations and no added time is a genuine measured
    `0.0`.
  - A direction with no completed operations has a null mean and a fixed reason.
    It is never zero latency.
  - A tiny positive mean stays positive. The UI shows `Less than 0.001 ms
    (positive)` rather than rounding it to zero.
- **Window.** `window_seconds` is the agent monotonic interval between the two
  collections. It is at least 1 second (Microsoft's documented minimum) and at most
  `max_interval_seconds`. The window ends during the synchronous Windows read that
  began at `WindowsTelemetry.checked_at`. No separate wall-clock start time is
  claimed.
- **Native timestamp.** The raw `PDH_RAW_COUNTER.TimeStamp` is documented as local
  time. It is never interpreted as UTC, exported or used for the window length,
  because local wall time can move with clock or daylight-saving changes. It is
  used only for coherence:
  - read and write timestamps must match within one collection;
  - a timestamp that does not advance relative to the baseline is incoherent.
- **Read and write** are never averaged together, and volumes are never totalled.
- **Identity limit (always explicit).** Volume GUID path plus NT device name detect
  drive-letter reassignment and device re-arrival. Negative deltas detect resets to
  lower values. Neither can exclude a hidden reset, or an A-B-A remapping, whose
  counters already passed the old baseline. The stale limit does not detect that
  case either. No physical-disk identity or lifetime is claimed from an alias.
- **What the states mean.**
  - `complete` means validated numeric evidence for both directions. It does not
    mean coverage of all I/O, health or cause.
  - `partial` means incomplete evidence, not unhealthy.

## Contract

`WindowsTelemetry.disk_latency` holds at most eight `DiskLatencyMeasurement` items:

| Field | Meaning |
|---|---|
| `resource_id` | Configured opaque alias |
| `completeness` / `issues` | One closed state; see below |
| `window_seconds` | Monotonic interval, 1–3600 s, or null |
| `completed_reads`, `completed_writes` | Exact unsigned-64 decimal text of Δoperations, or null |
| `read_latency_ms`, `write_latency_ms` | Mean in milliseconds, 0–3,600,000, or null |
| `unit` | Always `milliseconds` |
| `latency_semantics` | Always `native_counter_delta_mean` |

The DTO accepts only these closed states. It is enforced by the agent model, the
Console parser, retained-snapshot reopening and the browser parser:

- **No data:** `partial` or `unavailable` with every numeric field null and exactly
  one reason compatible with that state.
  - `partial` reasons: first, stale, short, reset, timing incoherent, identity changed.
  - `unavailable` reasons: platform unsupported, source unavailable, invalid,
    unsupported, identity changed.
- **Windowed partial:** a window plus both counts. Exactly the zero-count directions
  carry their matching `no_completed_*` reasons, in read-then-write order, and have
  null means. Positive counts require a mean.
- **Complete:** a window, both counts positive, both means present, and no issues.

Any other combination, extra reason or foreign issue code is refused.

**Wire compatibility.** The `disk_latency` key is omitted when no volume is
configured, so an older Console keeps accepting the agent. Once volumes are
enabled, an older Console refuses the response as `INVALID_RESPONSE`. **Upgrade
the Console before enabling latency volumes on an agent.**

## Console, retention and browser

- **Console checks.** The transport validates fixed issue messages, strictly
  revalidates the DTO, and requires disk, network and latency aliases to be unique
  across all three sets.
- **Availability.** Latency states count toward host completeness. Idle, first,
  stale or unavailable latency makes the host result `partial`. This does not
  discard CPU, memory, disk, network or IIS evidence, and `partial` is not
  unhealthy.
- **Collector outcome.** The existing metric-collection job status policy is
  unchanged. A volume with an idle read or write direction, or a first or stale
  sample, produces partial host evidence. The job can then finish `failed` with
  "incomplete source evidence", while still saving the snapshot with its usable
  CPU, memory, network and latency values. This is an evidence-completeness
  outcome, not an unhealthy host or a failed latency read.
- **Interpretation.** A fixed latency note is inserted before the network note.
  Retained snapshots with three or four notes stay valid.
- **Retention and saved reads.** Latency sits under the Windows report:
  - the existing freshness checks and expiry sanitizer apply, so an expired
    Windows sample drops its latency;
  - collector snapshots carry it with no new persistence, scheduler or migration.
- **Selected-hour captures** project latency items beside network items. Older
  snapshots project an empty list. Disk-capacity IDs remain unprojected.
- **Browser.** The parser copies only allowlisted fields and checks fixed code and
  message pairs, the closed states and three-way alias uniqueness. A missing list
  means `[]`.
- **Display.** Counts use `BigInt` grouping and null shows `Unknown`. The Windows &
  IIS page shows:
  - the sample time and returned scope;
  - a captioned table with alias, observed window, reads, mean read latency,
    writes, mean write latency and per-row reasons;
  - an explicit empty state;
  - the identity, coverage and partial ≠ unhealthy limits.

  The caption says Unknown covers idle, first, stale, short, reset, changed,
  unavailable and unsupported evidence. Retained captures list each volume.

## Verification

- **Backend:** `python scripts/backend.py check --slice host-disk-latency` (16
  explicit Ruff targets, 10 test modules). Claude's runs on 2026-10-21:
  - Initial: Ruff lint and 16-file formatting clear; 525 passed with one existing
    TestClient/httpx deprecation warning.
  - After the review round 1 fix (fixed, input-free alias error): Ruff lint and
    16-file formatting clear; 532 passed with the same single warning.
- **Frontend:** `npm test` passed 210 tests. Lint (oxlint exit 0, no findings),
  Prettier check, and the TypeScript/production build pass.
- **Synthetic coverage:**
  - Native boundary:
    - pinned struct layout, with a fail-closed mismatch before any call;
    - exact local English paths and the NULL data source; one collect;
      exactly-once close on collect failure and unexpected exceptions;
    - per-counter add, function and `CStatus` failures, including NO_INSTANCE with
      function success; wrong counter type; frequency failure;
    - identity changes across the collection; unadmitted volumes; selector
      refusal; unsupported platforms and architectures.
  - Domain:
    - first, valid, measured zero, sub-microsecond positive and idle directions;
    - stale, short (baseline kept), non-advancing or backwards timing, resets,
      reassignment, frequency change, provider timestamp regression and split
      timestamps;
    - disappearance and reappearance, batch failures, invalid raw values,
      out-of-bound means, restart.
  - Configuration bounds and collisions; privacy sentinels, including invalid string
    aliases holding volume GUID, device, drive or counter-path text, which fail with
    one fixed message and no cause, context or rendered input; independence from
    CPU, memory, disks and network; legacy wire shapes; production agent-app
    composition.
  - Closed-state model acceptance and refusal.
  - Console route acceptance and rejections, grant denial before contact,
    sign-out during a held read, retention and legacy reopening.
  - Saved collector snapshots through actual readers (opt-in fixture flag) and
    the selected-hour API and storage projection.
- **Frontend synthetic coverage:** parser and display tests
  (`tests/host-disk-latency.test.ts`) and a capture projection test.
  - The browser parser discards unapproved extra fields through allowlist
    projection.
  - It rejects invalid values, inconsistent states, foreign or extra reasons,
    mismatched fixed messages, duplicate or colliding aliases and oversized lists.
  - Extra-field *refusal* belongs to the agent and Console DTOs.

### Independent bounded proof (Codex)

- **Backend `host-disk-latency` slice:** 532 passed in 48.57 s, with the one
  existing TestClient/httpx warning; Ruff and 16-file formatting clear.
- **Frozen frontend:** 210 tests passed in 584.1571 ms; lint, Prettier, TypeScript
  and the production build clear (main 475.06 kB, history 95.50 kB).
- No product, test or frontend code changed during or after those gates.
- Independent source review found no remaining implementation blocker.
- Full consolidated backend/product verification has **not** run. It remains a
  later final-handoff requirement.

### Still pending

- **Real Windows native acceptance.** Synthetic tests cannot prove:
  - configured `LogicalDisk` provider compatibility on the deployment host: that
    raw `SecondValue` is the accumulated operation base and `FirstValue` uses the
    `PdhGetCounterTimeBase` frequency;
  - instance naming and missing-instance behaviour;
  - whether read and write raw timestamps are identical within one collection;
  - permissions, policy-disabled counters and first-collection blocking time.
- **Mounted, keyboard and responsive browser proof.**
- **The `ui_fixture.py` seed,** which was outside this task's scope.
