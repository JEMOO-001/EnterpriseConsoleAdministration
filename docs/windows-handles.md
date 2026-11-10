# Windows system handle count

The optional standalone agent can report one read-only **system-wide open-handle
count** for its own host. If the handle reader is not passed to
`WindowsMetricsReader` (the default), nothing is read and the agent wire shape stays
as it was before this feature.

The value is a **point observation**: the native `HandleCount` from one
`GetPerformanceInfo` call made during an agent read. It is not a rate, window,
baseline, capacity limit, per-process attribution, leak verdict, alert, health
state or cause, and it is never totalled across hosts.

## Native strategy

Primary references:
[GetPerformanceInfo](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getperformanceinfo)
documents the `BOOL` result, the output buffer and its byte size, and dynamic
`Psapi.dll` loading.
[PERFORMANCE_INFORMATION](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-performance_information)
defines `DWORD HandleCount` as the current open-handle count. These documents do not
prove deployment behaviour; real Windows acceptance is pending.

| Option | What it counts | Used |
|---|---|---|
| `GetPerformanceInfo` → `PERFORMANCE_INFORMATION.HandleCount` | Open handles across the whole system | Yes |
| `GetProcessHandleCount(GetCurrentProcess())` | Handles held by the agent process only | No — it answers a different question and cannot be labelled system-wide |

`NativeSystemHandleDriver` (`backend/app/agent/native_handles.py`):

- Supported only when `os.name == "nt"` and the machine is `AMD64`. Unsupported
  platforms never load a library.
- Before loading, `layout_verified()` checks the ctypes structure against the
  published x64 layout. `PERFORMANCE_INFORMATION` is one `DWORD cb`, then **ten**
  `SIZE_T` members (`CommitTotal`, `CommitLimit`, `CommitPeak`, `PhysicalTotal`,
  `PhysicalAvailable`, `SystemCache`, `KernelTotal`, `KernelPaged`,
  `KernelNonpaged`, `PageSize`), then three `DWORD` counts (`HandleCount`,
  `ProcessCount`, `ThreadCount`). The check requires an 8-byte `SIZE_T`, `sizeof`
  104, every member offset (`PageSize` 80, `HandleCount` 88, `ThreadCount` 96) and
  member sizes. A 32-bit interpreter on an AMD64 host still reports `AMD64`, but its
  56-byte structure fails this check, so the read fails closed.
- `psapi.dll` is loaded lazily, once, with `LOAD_LIBRARY_SEARCH_SYSTEM32` only, and
  `GetPerformanceInfo` is declared as `BOOL(PPERFORMANCE_INFORMATION, DWORD)`. There
  is no `K32GetPerformanceInfo` fallback.
- Each read zeroes the structure, sets `cb = 104`, and makes exactly one call with
  size 104. A zero `BOOL` or a returned `cb` other than 104 raises a fixed `OSError`.
  Only `HandleCount` is converted and returned; the other members, `GetLastError`,
  process IDs and names are never read out, exported or logged.
- No enumeration, process or handle listing, WMI, PowerShell, registry, service,
  command or host setting change.
- The call is synchronous and cannot be interrupted. The Console's ten-second
  deadline only bounds the Console's wait for the agent response; it does not
  cancel or bound native execution. The existing single agent read gate only limits
  concurrent readers.

## Reader and evidence contract

`SystemHandleReader(driver=None).read()` returns `SystemHandleMeasurement`:

| Field | Value |
|---|---|
| `completeness` | `complete` or `unavailable` (no `partial`) |
| `issues` | none when complete; exactly one fixed reason when unavailable |
| `handle_count` | strict integer `0..4294967295` when complete, otherwise `null` |
| `scope` | `system` |
| `unit` | `handles` |
| `count_semantics` | `native_point_observation` |

Unavailable reasons: `platform_unsupported` (driver unsupported),
`source_unavailable` (any driver exception, including layout, load, `BOOL` or `cb`
failure) and `invalid_handle_sample` (the driver returned anything other than an
exact `int` in range — booleans, floats, int subclasses, negatives and `2**32` are
refused). A genuine zero is complete with `0`. There is no stored baseline:
each read stands alone, so no first-sample or interval state exists.

`WindowsMetricsReader(..., handles=SystemHandleReader())` calls the reader on every
read, including when the Windows CPU/memory driver is unsupported. Handle failure
never changes CPU, memory, disk, network, disk-latency or IIS evidence, and the
reverse. `WindowsTelemetry.handles` is omitted from the agent JSON when `None`.

## Console, retention and history

- The existing fixed authenticated agent GET, exact read grants, verified TLS,
  freshness and byte limits are reused; there is no new route, scheduler, worker,
  dependency or migration.
- An absent or explicit `null` `handles` is accepted as unreported. It is not a
  configured source state, so it does not change availability. Absent or null does
  not establish that the reader is disabled.
- Any present object is strictly revalidated: the Console verifies each wire issue
  message against its fixed code, then parses `AgentTelemetry` in strict JSON mode.
  Booleans, floats, strings, out-of-range counts, extra fields (for example
  `process_count`), foreign or multiple reasons and contradictory states yield the
  fixed `INVALID_RESPONSE` result without the count.
- An unavailable count makes the result `partial`; other evidence is kept.
- `HostMetricResult.interpretation` adds `HANDLE_INTERPRETATION` before the
  disk-latency and network notes. Earlier retained results with three to five notes
  still validate.
- Saved collections retain the measurement inside the Windows report. It expires with
  that report under the existing retention rules. Retained records without the key or
  with `null` reopen as unreported; corrupt counts are refused.
- Selected-hour captures project `windows.handles` (null for legacy captures).

## Browser

`frontend/src/api/host-handles.ts` verifies live results, the latest saved result and
selected-hour captures. It copies only allowlisted fields, so unapproved extra
fields are **discarded, not refused**. It refuses non-integer, boolean, string,
negative or out-of-range counts, unknown codes, mismatched fixed messages, wrong
scope/unit/semantics and contradictory states. Absent or null is unreported.

`HandleResults` shows the count after the disk-latency section with the containing
Windows sample time and system-wide scope. That time labels the agent sample, not an
exact native call time. When the count is not reported, the page says so and notes
that reporting may require enabling the optional reader or an updated agent, without
asserting either cause. Retained captures show one line per capture.

## Configuration example (agent-local)

```python
from app.agent import LocalAgentReader, SystemHandleReader, WindowsMetricsReader

reader = LocalAgentReader(windows=WindowsMetricsReader(handles=SystemHandleReader()))
```

Upgrade the Console before enabling the reader on an agent: an older Console forbids
the extra `handles` field.

## Verification

Synthetic only; no native sample was taken.

Author proof (Claude):

- `python scripts/backend.py check --slice host-handles`: Ruff lint and 15-file
  formatting clear; 637 passed with one existing TestClient/httpx warning. The same
  count passed again after the Codex round 1 test/doc corrections. The slice
  includes the earlier agent, host, network, latency, collector and metric-history
  suites. New cases, counted from source with parametrization:
  - `tests/test_agent_handles.py` (59): structure order, member types and offsets, a
    32-bit/miscounted layout, System32 lazy load, the exact field read with
    privacy sentinels in `ProcessCount`, `ThreadCount`, `CommitTotal` and
    `PhysicalTotal` (other unused members are excluded by source inspection only), a
    false `BOOL`, a changed `cb`, an
    unsupported platform/architecture, an unverified layout, reader validation,
    closed states on the Python and strict JSON paths, Windows independence, the
    legacy wire shape and the production agent app.
  - `tests/test_host_handles.py` (39): exact counts through the Console route,
    unknown counts making the result partial while complete CPU, memory, disk,
    network, disk-latency and IIS evidence from the actual synthetic readers is kept
    (with an all-complete control), absent and null, 22 malformed or disclosing wire
    mutations, grant denial before contact, bounded in-flight sign-out,
    actual reader composition, retention and expiry, legacy/null/corrupt retained
    records, a real collector run and current grant for the latest saved result, and
    selected-hour projection, grant and in-flight sign-out.
- Frontend: 217 tests (7 new in `tests/host-handles.test.ts`), oxlint, Prettier
  check and TypeScript/production build pass.

Independent proof (Codex), on frozen source:

- Backend `host-handles` fixed runner (owned 63835): terminal exit 0, 637 passed in
  61.80 s, with the one existing Starlette TestClient/httpx deprecation warning;
  Ruff lint and 15-file formatting clear.
- Frontend: 217 passed, 0 failed or skipped, in 575.9476 ms; oxlint, Prettier,
  TypeScript and the production build clear (main 477.81 kB, history 95.59 kB).
- Each freeze is scoped to its own gate:
  - Frontend source, tests and config stayed frozen during and after the
    independent frontend gates. The backend test/doc-only round 1 corrections could
    run concurrently with those frontend gates, so no global freeze of every
    repository test file is claimed for that period.
  - After round 1 finished, backend production source and tests stayed frozen
    during and after the independent backend gate.
  - No source changed after its respective successful independent gate.
- Codex reviewed:
  - the complete implementation, all new tests and the additive helper changes to
    existing tests;
  - the native ABI, privacy and closed states;
  - the authority, session, grant, retention and capture paths;
  - the round 1 corrections, which it accepted.
- No remaining implementation blocker was found in this slice.

Full consolidated backend/product verification has **not** run for this increment;
it remains a final full-product handoff task. This bounded local checkpoint does not
complete the roadmap.

Pending: real Windows acceptance (actual `GetPerformanceInfo` behaviour, call
latency and permissions on the deployment host) and mounted browser, keyboard and
responsive proof. No real host, Portal or SQL Server connection or mutation,
deployment, or host, security or service change occurred.
