# Selected Windows restart indicators

The optional standalone agent can report the **presence** of three fixed local
registry locations that some Windows components use to record restart-related
state. If the reader is not passed to `WindowsMetricsReader` (the default), nothing
is read and the agent wire shape stays as it was before this feature.

This covers the full specification's "Pending Reboot / Registry" check only
partially and conservatively. It is evidence that selected locations existed,
**not** a pending-reboot verdict. The specification's "Warning: present" threshold
is **not implemented**: there are no alerts, rules or incidents yet.

## What is checked

| Indicator (wire name) | Browser label | Native check |
|---|---|---|
| `component_servicing` | Component servicing restart key | Key presence: `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending` |
| `windows_update` | Windows Update restart key | Key presence: `HKLM\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired` |
| `delayed_file_operations` | Delayed file operation registry value | Value existence only: `PendingFileRenameOperations` under `HKLM\SYSTEM\CurrentControlSet\Control\Session Manager` |

These paths are developer guidance only. They are private constants in
`backend/app/agent/native_restart_indicators.py`. No caller can select a path.

The three fixed indicator literals (`component_servicing`, `windows_update`,
`delayed_file_operations`) are intentionally public contract values. The raw
registry key and value names are never serialized, returned, stored or logged, and
neither are native statuses or exception text. That covers the measurement, the
agent and Console responses, retained snapshots, selected-hour projections and logs.

### Sources and their limits

- The two key names come from an archived 2013 Microsoft-hosted guest article
  ("Determine Pending Reboot Status—PowerShell Style! Part 2"). That article is
  **not** a current, supported or exhaustive reboot-state contract. Its remote
  registry, WMI, enumeration and file-name approaches are deliberately not used.
- [MoveFileExW](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw)
  remarks identify `PendingFileRenameOperations` as the value that records delayed
  moves. This feature never calls `MoveFileEx`; the reference only supports the
  observation's interpretation.
- [RegQueryValueExW](https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regqueryvalueexw):
  `lpReserved` must be NULL. `lpType` and `lpData` may be NULL, and `lpcbData` may
  be NULL when `lpData` is NULL. An absent named value returns
  `ERROR_FILE_NOT_FOUND`.
- [Registry key security and access rights](https://learn.microsoft.com/en-us/windows/win32/sysinfo/registry-key-security-and-access-rights)
  and [accessing an alternate registry view](https://learn.microsoft.com/en-us/windows/win32/winprog64/accessing-an-alternate-registry-view)
  justify `KEY_QUERY_VALUE | KEY_WOW64_64KEY`.
- WUA `ISystemInformation.RebootRequired` covers update installation and removal
  only, and it needs COM. It is not used.

### Not covered

These are not checked, and their absence from this result says nothing about them:

- Computer-rename comparisons, which would require reading name payloads.
- Domain-join keys, `UpdateExeVolatile`, servicing package queues.
- Configuration Manager or WMI client-utility states.
- Any alternate rename value.
- Application-specific restart requirements.

A result in which every selected check is "not observed" is **not** a statement
that no restart is required.

## Native strategy

`NativeRestartIndicatorDriver` (`backend/app/agent/native_restart_indicators.py`):

- **Support:** only when `os.name == "nt"`, the machine is `AMD64` and pointers are
  8 bytes. The 64-bit-view observation is claimed only under this implemented
  Windows AMD64 / 8-byte-pointer policy.
  - `KEY_WOW64_64KEY` is ignored on 32-bit Windows, so no other ABI is treated as
    establishing that view.
  - Other platforms, architectures and pointer widths are unsupported and never load
    a library.
  - There is no alternate-view or other fallback.
- **Loading:** `advapi32.dll` is loaded lazily, once, from System32 only
  (`LOAD_LIBRARY_SEARCH_SYSTEM32`). Constructing a driver or reader loads nothing.
- **Declared signatures** (fixed width):
  - `RegOpenKeyExW(HKEY, LPCWSTR, DWORD, REGSAM, PHKEY) -> LSTATUS`
  - `RegQueryValueExW(HKEY, LPCWSTR, LPDWORD, LPDWORD, LPBYTE, LPDWORD) -> LSTATUS`
  - `RegCloseKey(HKEY) -> LSTATUS`

  `LSTATUS` is a 32-bit `c_int32`; `DWORD`/`REGSAM` are `c_uint32`; handles and
  NULL outputs are `c_void_p`.
- **Root and access:** the root is the predefined `HKEY_LOCAL_MACHINE`, sign-extended
  to pointer width (`0xFFFFFFFF80000002` on x64). Opens use `ulOptions = 0` and
  `samDesired = KEY_QUERY_VALUE | KEY_WOW64_64KEY` (`0x0101`).
- **Value check:** `RegQueryValueExW(handle, name, NULL, NULL, NULL, NULL)`. No
  value payload, type or size is requested or copied. The call's status is used
  only to observe whether the selected value exists.
- **Status mapping:**
  - `ERROR_SUCCESS` → present.
  - `ERROR_FILE_NOT_FOUND` on a selected key or the selected value → absent.
  - `ERROR_ACCESS_DENIED` → denied.
  - Any other status, a non-integer status, success with a NULL handle, or a
    failed close → a fixed `OSError`.
  - A missing Session Manager parent key is deliberately **unknown**, never absent.
    Under this conservative policy, a parent that cannot be opened is not enough to
    establish that the selected value is absent.
- **Handles:** every successfully opened non-null handle is closed exactly once,
  including after a query error.
- **Call budget:** at most seven calls per read (three opens, one query, three
  closes), with no retry or loop.
- **Never used:** remote registry (`RegConnectRegistry`), enumeration, set, delete,
  flush, notify, `RegGetValue`, privilege acquisition, restart, shell, PowerShell,
  WMI or COM.
- **Not independently verified:** registry redirection and registry symbolic-link
  resolution.
- **Timing:** the calls are synchronous and cannot be interrupted. The Console's
  ten-second deadline bounds only the Console's wait. The agent's single read gate
  and the `WindowsMetricsReader` lock bound concurrency, not native execution time.

## Reader and evidence contract

`RestartIndicatorReader(driver=None).read()` checks the fixed indicators
sequentially and independently, and keeps no state. It returns
`RestartIndicatorMeasurement`:

| Field | Value |
|---|---|
| `indicators` | exactly `component_servicing`, `windows_update`, `delayed_file_operations`, in that order |
| `completeness` | recomputed: `complete` when all are known, `unavailable` when none are, otherwise `partial` |
| `issues` | always empty; reasons live on each indicator |
| `scope` | `agent_host_fixed_local_registry` |
| `coverage` | `selected_indicators_only` |
| `presence_semantics` | `sequential_native_presence_checks` |

Each `RestartIndicatorObservation` has `indicator`, `state` and `completeness`:

- `observed`: the selected key or value existed. `completeness` is `complete` with
  no issue.
- `not_observed`: the selected location was absent in that view at that read.
  `completeness` is `complete` with no issue.
- `unknown`: `completeness` is `unavailable`, with exactly one of these reasons:
  - `platform_unsupported`
  - `source_unavailable` (any driver error, including the missing parent)
  - `restart_indicator_access_denied`
  - `invalid_restart_indicator_sample` (a driver result that is not exactly a
    `RegistryProbe` member; strings, booleans and numbers are refused)

Validation rules:

- An observed flag is known evidence, never a failure.
- Unknown is never counted as negative or known.
- An empty, subset, duplicate, reordered or extra indicator set is refused, so no
  empty check set can claim completeness.
- Extra fields (paths, values, names) are forbidden.

Time and meaning:

- The checks are separate observations made one after another. The only time is the
  containing Windows sample `checked_at`, taken before the reads.
- It is not an atomic registry snapshot or a per-check native time.
- Value type, contents, nonemptiness and valid scheduled operations are **not**
  examined. An empty or malformed delayed-operation value can still be observed.
- Observed is not proof that a restart is required or beneficial, and not an
  instruction to restart.
- Any location can be stale or written by other software.
- No urgency, health or cause is inferred.

`WindowsMetricsReader(..., restart_indicators=RestartIndicatorReader())` calls the
reader on every read, including when the CPU/memory driver is unsupported. Its
failure never changes CPU, memory, disk, network, disk-latency, handle, clock or
IIS evidence, and the reverse also holds. `WindowsTelemetry.restart_indicators` is
omitted from the agent JSON when `None`.

## Console, retention and history

- The existing fixed authenticated agent GET, exact grants, verified TLS,
  session revalidation, freshness, byte, concurrency and deadline limits are reused.
  There is no new route, scheduler, worker, dependency or migration.
- **Absent or null** `restart_indicators` is unreported. It is not a configured
  source state and does not establish that the reader is disabled.
- **Present objects** are strictly revalidated. Issue messages are checked against
  their fixed codes on the measurement and on every indicator, then `AgentTelemetry`
  is parsed in strict JSON mode. Malformed, contradictory or disclosing objects give
  the fixed `INVALID_RESPONSE` without telemetry.
- **Host availability:** the measurement feeds the existing `_states` rule.
  - If every configured source is unavailable, the result stays unavailable.
  - Any incomplete source makes the result partial.
  - `available` still needs complete evidence from every source, including IIS files.
- **Interpretation note:** `RESTART_INDICATOR_INTERPRETATION` is added to
  `HostMetricResult.interpretation` **only** when restart evidence is present. It is
  inserted once, before the final network note. Default and failure results keep
  their earlier notes and bounded size; the existing failure-response test, which
  requires fewer than 2048 bytes, is unchanged.
- **Saved collections:** the measurement is retained inside the Windows report and
  expires with it. Retained records without the key, or with `null`, reopen as
  unreported. Corrupt records are refused.
- **Selected-hour captures:** these project `windows.restart_indicators` (`null`
  for legacy captures). The capture view adds the fixed restart note once when any
  capture carries indicators, because captures do not include the full host notes.

## Browser

`frontend/src/api/host-restart-indicators.ts` verifies live results, the latest
saved result and selected-hour captures:

- It copies allowlisted fields only.
- It requires the fixed order and count and recomputes completeness.
- It refuses unknown codes, mismatched messages and foreign states.
- It treats absent or `null` as unreported.

`RestartIndicatorResults` follows the handle section. It lists each fixed label with
a neutral state text, the selected-scope completeness and the fixed note.

Each retained capture shows a native `details`/`summary` disclosure:

- **Summary:** the counts of observed, not-observed and unknown checks, plus the
  selected-scope completeness.
- **Expanded:** the same shared list used for live results. It shows that capture's
  own three named checks, each with its state and any fixed unknown reason.

Two captures with equal counts therefore remain distinguishable, and no current read
is substituted for historical evidence. There is no control that could imply a
restart was authorized.

## Configuration example (agent-local)

```python
from app.agent import LocalAgentReader, RestartIndicatorReader, WindowsMetricsReader

reader = LocalAgentReader(windows=WindowsMetricsReader(restart_indicators=RestartIndicatorReader()))
```

Upgrade the Console before enabling the reader on an agent: an older Console forbids
the extra `restart_indicators` field. The agent's service identity needs only
ordinary read access to the three locations. Denied access is reported as unknown,
and nothing elevates privileges.

## Verification

Synthetic only. No registry was read and no native sample was taken. Every native
peer in tests is a fake `WinDLL`/advapi32 or a synthetic driver.

Author proof (Claude), through the lean-ctx CLI:

- `python scripts/backend.py check --slice host-restart`: Ruff lint clear and
  13-file formatting clear. **935 passed in 92.70 s**, with the one existing
  Starlette TestClient/httpx deprecation warning. The slice also runs the host-clock,
  agent, host, handle, network, latency, collector, metric-history, IIS-log,
  log-center and monitoring API regressions.
- After the Codex review round 1 corrections, the same slice passed again: **935
  passed in 95.83 s**, with the same single warning.
- New backend cases, counted with parametrization: 124 in total, 81 agent and 43
  Console. The `host-clock` slice recorded 811, and 811 + 124 = 935.
  - Both held-read tests now settle their request task in `finally` through a
    bounded helper. It cancels the task if needed, waits at most 3 s with
    `asyncio.wait`, and retrieves a finished task's exception. It neither raises the
    task's exception nor swallows the caller's cancellation.
  - An unsettled task fails the test after a passing body, so it never masks an
    earlier failure.
  - Limitation: a task that ignores cancellation is reported, not killed. The
    enclosing `asyncio.run` shutdown can still wait on it.
- New backend cases:
  - `tests/test_agent_restart_indicators.py` covers:
    - The access mask and sign-extended root.
    - That default-disabled composition loads nothing.
    - The lazy System32 load and exact signatures.
    - Exactly seven fixed calls, with NULL value outputs, exact paths and close order.
    - Absent and denied keys and value; the denied and missing parent.
    - Other and non-integer statuses; query exceptions; close failures; a NULL handle.
    - That caller-selected locations and other entry points are refused.
    - Unsupported platform, architecture and pointer ABI.
    - Substituted probe values and independent failures.
    - Closed states on both validation paths.
    - Windows composition and legacy wire shape.
    - The production agent app → Console parser path.
  - `tests/test_host_restart_indicators.py` covers:
    - Known, mixed and unknown states through the actual route, with all other
      evidence kept.
    - The existing host status rules, including all-unavailable and no-IIS cases.
    - Absent and `null` evidence, with no note added.
    - 24 private wire mutations, each staying under the 2048-byte budget.
    - Denial before contact and sign-out during a held read.
    - The note insertion helper.
    - Retention and expiry; legacy, `null` and corrupt stored records.
    - A real collector run behind the current grant.
    - Selected-hour projection, grant and in-flight sign-out.
- Frontend: 235 tests, 8 of them new in `tests/host-restart-indicators.test.ts`.
  These include two captures with equal summary counts but different named checks
  and reasons, which keep their own projected evidence and sample times. oxlint (no
  warnings), the Prettier check, TypeScript and the production build pass.
- The capture disclosure itself was checked through types and the build only. It
  has not been mounted, so its rendering, keyboard behaviour and responsive layout
  remain unverified.

Independent proof (Codex), on the frozen round 1 source and tests:

- **Backend:** the `host-restart` fixed runner through the lean-ctx CLI (owned
  46266) reached terminal exit 0.
  - `python scripts/backend.py check --slice host-restart`: Ruff lint clear and 13
    files formatted.
  - 935 passed in 95.95 s, with the one existing Starlette TestClient/httpx
    deprecation warning.
- **Frontend:**
  - `npm test`: 235 passed, with none failed, skipped or cancelled, in 673.261 ms.
  - `npm run lint`: no warnings or errors.
  - `npm run format:check`: clear.
  - `npm run build` (TypeScript, then Vite): passes, with a main bundle of 491.19 kB
    and `UsageHistoryPage` at 96.04 kB.
- The Git unstaged whitespace check is clear.
- **Review:** Codex reviewed and accepted every source and test change, including the
  bounded settlement and the shared named historical-evidence disclosure.
- **Not run:** no real registry, native, host, Portal or SQL Server check, no mounted
  or browser check, no deployment and no full consolidated product acceptance.

Full consolidated backend/product verification has **not** run for this increment.
This bounded checkpoint does not complete the Console or the roadmap.

Pending real-environment proof:

- Real Windows acceptance on the deployment host:
  - actual `RegOpenKeyExW`/`RegQueryValueExW` results;
  - ACLs for the agent service identity;
  - presence and volatility of these locations on the deployed Windows Server version;
  - redirection and symbolic-link behaviour;
  - call latency.
- Mounted browser, keyboard and responsive proof.

No host, registry, Portal or SQL Server connection or mutation, deployment, or host,
security or service change occurred.
