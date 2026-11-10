# Windows disk-latency task: controller review

## Current state — locally implemented and independently checked

Claude Opus 5.5 High authored all production code, tests, runner and feature docs.
Codex prepared the briefs, challenged the design, reviewed every existing-test
diff and new/changed production/test path, requested rework and independently
verified the result. No implementation blocker remains. All owned author and
test processes are terminal, including documentation closeout24330, exit0.

Independent backend:532 tests/48.57s, one existing TestClient/httpx warning,
Ruff/16-file formatting clear. Independent frontend:210 tests/584.1571ms,
lint/Prettier/TypeScript/build clear (main475.06kB/history95.50kB). No source or
test changed during or after those gates; the final author run changed only three
approved documentation paths, which Codex reviewed.

Real Windows provider/permissions/timestamp compatibility, mounted keyboard/
responsive UI and fixture seeding remain pending. Full consolidated product
verification remains a later final-handoff requirement; it has not run for this
increment. The product roadmap is still unfinished. SQL Server remains the target.

The initial unapproved transfer was rejected before any process or source transfer;
the human then explicitly approved this exact scope. The successful runs used only
that manifest, the signed-in first-party account and the requested model/effort.
No live host/Portal/SQL Server action, deployment or commit retry occurred.

## Preflight evidence and design challenges

- The specification requires disk latency separately from disk free space.
  Existing `DiskMeasurement`/Windows reader capacity evidence does not satisfy it.
- Current `NativeLocalVolumeAdmission` rejects remote drives and redirected
  aliases. This admission alone is not a before/after volume-identity binding.
  Claude must explain its measurement scope, remapping/reset handling and limits.
- Microsoft documents that `IOCTL_DISK_PERFORMANCE` enables performance counters.
  It conflicts with this task's read-only boundary and is explicitly excluded.
- PDH collection/function success does not establish each counter's data validity.
  Check per-counter CStatus and exact units/type; absent instances stay unknown.
- A formatted zero alone cannot prove completed I/O with zero latency. Require
  valid operation-count/base evidence, or withhold no-I/O results as unknown.
- Compare a bounded two-sample read with retained raw samples across existing
  reads. Do not introduce unconditional delays, unbounded native workers or a
  hidden collector merely to produce a value. Analyze actual synchronous native
  call limits and handle ownership instead of promising forced cancellation.
- First/stale/reset/reassigned/unsupported samples and failed counter reads must
  not poison independent CPU/memory/capacity/network/IIS evidence.
- Old agent responses and saved snapshots must remain compatible; private native
  drive identity must never appear in Console responses, retained payloads or UI.

These are review requirements and alternatives for Claude, not a preselected
implementation or verified native behavior. Review the actual design and code.

## Design review and validation

Phase A has completed successfully, owned36934/session
b660db4d-90fc-4ba5-8e97-201a233bdab8. Actual Opus 5.5, requested high,
readOnlyViolation=false. Complete plan was reviewed. Codex accepted one raw
collection per existing read and required closed DTO states, real division,
nonzero tiny-value presentation, explicit continuity/freshness limits and safe
volume admission. Same-session Phase B62676, rework77627 and docs24330 all exited0.
See exact design/review artifacts in continuation.md.

1. Receive a read-only design from exact Opus 5.5 High, verifying actual model and
   read-only tripwire. Challenge identity, count/zero, timing, cleanup and compatibility.
2. Resume the same Claude task for implementation only after resolving the design.
3. Inspect existing-test diffs first, then every new/changed production and test
   path, including staged/untracked content. Return fixes to that Claude session.
4. Independently run the bounded affected backend slice and frontend checks after
   the author gates settle. Broaden consolidated verification only when needed
   before the final handoff; do not repeatedly run unrelated overlapping suites.
5. Record actual proof and pending real Windows/mounted UI acceptance separately.
   No live sampling, host configuration change, Portal/SQL Server action or commit
   retry is authorized by this task.

## Findings and resolution

- Complete evidence with a null window: Claude's new invalid-state matrix exposed
  the gap; its production correction was reviewed and independently passes.
- Invalid alias errors exposed TypeAdapter input: Codex requested a fixed safe
  configuration error. Claude added a boolean validation boundary and seven
  rendered-error/privacy regressions; the final error has no cause or context.
- Existing tests: only opt-in fixture extensions and added integration assertions;
  no earlier assertion was removed, weakened or skipped.
- Idle collector outcome: existing incomplete-job behavior remains. Usable evidence
  is retained; the feature guide explains this does not mean an unhealthy host.
- Docs: Claude corrected browser allowlist dropping versus DTO extra-field refusal,
  and distinguished omitted disk-capacity IDs from projected latency aliases.
- Accepted native limits: strict provider timestamp equality can withhold evidence;
  synchronous native calls cannot be forcibly cancelled; matching identity and
  increasing counters cannot exclude hidden resets or ABA remapping. The UI/docs
  preserve those limits, complete/partial meanings and zero/unknown distinctions.

Codex made no product, test, runner or feature-documentation changes.

## Public primary references (source proof)

- [Collecting Performance Data](https://learn.microsoft.com/en-us/windows/win32/perfctrs/collecting-performance-data)
- [PdhCollectQueryData](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhcollectquerydata)
- [PdhGetRawCounterValue](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetrawcountervalue)
- [PdhGetCounterTimeBase](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhgetcountertimebase)
- [Counter data status codes](https://learn.microsoft.com/en-us/windows/win32/perfctrs/checking-pdh-interface-return-values)
- [IOCTL_DISK_PERFORMANCE](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-ioctl_disk_performance)
