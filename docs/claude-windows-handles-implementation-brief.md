# Queued Claude task: Windows system handle count

Status: DISPATCHED. The human explicitly approved the remaining-work
source boundary on 2026-10-21. This minimal task manifest is inside that boundary.
No further source-transfer or progression question is needed for this task. All
exclusions and recorded tool denials remain in force.

Phase A completed in Claude session00404b76-bd67-43dd-abba-360d2e5d95f4 with
readOnlyViolation false. Phase B is running in that same session under
docs/claude-windows-handles-phase-b-review.md. Do not start a duplicate task.

## Roles, task and phases

Claude implements all code, tests, runners and feature docs. Codex only guides,
challenges, reviews, requests same-session corrections and independently verifies.
Use exact Opus 5.5 High through the signed-in first-party Claude Code account, with
the installed Claude Delegate workflow. No API-key/reset/credit/model fallback.
Use a new task session, not the finished disk-latency session.

The full spec lists OS handle metrics; current Windows telemetry has CPU, memory,
capacity, network and disk latency but no system handle count. Add optional
read-only **system-wide open-handle count** through the existing agent -> Console
-> live/saved/selected-hour capture flow. Do not add process/thread counts merely
because the native structure also contains them. SQL Server remains the monitored
database; Console history defaults to SQLite. No database migration is requested.

Phase A (read-only): inspect the minimal affected source, compare documented native
strategies (system count versus current-process count), propose fields/states,
default/legacy behavior, native layout/types/call limits, UI, exact touched paths
and meaningful tests. No shell, writes or native sampling. Return a concise design
to Codex; it reviews the design and resumes the same task for implementation.

Phase B: implement the reviewed design, run one bounded backend slice and frontend
gates, fix your own failures and return actual proof. Do not stage or commit.

## Requirements

- Prefer GetPerformanceInfo/PERFORMANCE_INFORMATION.HandleCount for the documented
  system count; GetProcessHandleCount would answer a different question and cannot
  be labelled system-wide. No process/handle enumeration, process IDs or names,
  shell/WMI/registry/service access, commands or host settings changes.
- Native API loads lazily and safely from System32, with explicit fixed-width and
  pointer-sized ctypes fields. Fail closed on unsupported architecture/layout.
  Verify the BOOL result and buffer/layout contract before reading HandleCount.
  Export only the count, never the unused native structure or process metadata.
- Validate the unsigned DWORD count exactly (0..2**32-1, bool/noninteger refused).
  This range is exactly representable in JavaScript numbers. Genuine zero is zero;
  unsupported/failed/invalid evidence is unknown with fixed safe reasons.
- Use closed meaningful evidence states: complete requires count and no issues;
  unavailable requires null count and a compatible fixed reason. Do not introduce
  first-sample/interval/rate/threshold/health meanings for a point observation.
- Default disabled/omitted if needed to preserve older agent/Console payloads.
  Old payloads and retained snapshots must remain readable; new optional data must
  be strictly revalidated on agent, Console, retention and browser boundaries.
- Reuse fixed authenticated agent GET, exact grants, verified TLS, freshness,
  account/source revalidation, safe errors, private retention and current resource/
  byte/deadline/read-gate limits. No new route, scheduler, worker, sleep or dependency.
  Do not promise forced cancellation of synchronous Win32 calls.
- Keep failures independent of CPU/memory/capacity/network/latency/IIS evidence.
  Carry the optional data through existing saved collections/hour captures. Source
  completeness does not establish host health or comprehensive monitoring coverage.
- Use a small typed React presentation within current tokens/semantic UI. Show
  system scope/sample time and explicit unreported/unknown states. No inferred
  leak, process ownership, utilization, total across hosts or root-cause verdict.
- Synthetic tests only: native failure/layout/unsupported platform and exact field
  read, 0/boundary/bool/negative/malformed counts, meaningful state contradictions,
  privacy sentinels, independent other fields, actual agent-to-Console composition,
  grant/sign-out boundaries, legacy wire, retained expiry and selected-hour reads.
  Do not weaken or remove older assertions or touch protected test_config.py.

## Task-specific source manifest (after authorization)

Guidance: this brief; AGENTS.md; DESIGN.md;
docs/ai-guidance/Development-Instructions.md; applicable sections of
docs/ai-guidance/Security-Checks.md; docs/environment-profile.md;
docs/agent-readers.md; docs/metric-capture-history.md;
docs/Data About Idea/portal-console-full-spec.md (OS metrics/infrastructure scope).

Backend: backend/app/agent/{__init__,app,http_boundary,models,native_windows,windows,
reader}.py; backend/app/agent/{native_network,native_disk_latency}.py (read-only
ABI/compatibility examples); backend/app/monitoring/{host_models,host_runtime,
metric_collector_models,metric_history_models,metric_history_storage,metric_storage}.py;
backend/app/api/host_metrics.py (read-only authority context).

Synthetic tests/runner: backend/tests/{fixture_host_metrics,test_agent_app,
test_agent_windows,test_agent_network,test_agent_disk_latency,test_host_metric_api,
test_host_network,test_host_disk_latency,test_monitoring_metric_collector,
test_metric_history_api,test_metric_history_storage,fixture_metric_history}.py;
scripts/backend.py (bounded slice extension only).

Frontend: frontend/package.json; frontend/src/api/{hosts,host-network,
host-disk-latency,session-read,metric-collections,metric-history,
metric-history-validation}.ts; frontend/src/features/monitoring/{HostPage,
WindowsResults,MetricCaptureResults,DiskLatencyResults}.tsx;
frontend/src/features/monitoring/useMonitoringQuery.ts;
frontend/tests/{metric-history,host-disk-latency}.test.ts.

Proposed new files: backend/app/agent/{native_handles,handles}.py;
backend/tests/{test_agent_handles,test_host_handles}.py;
frontend/src/api/host-handles.ts;
frontend/src/features/monitoring/HandleResults.tsx;
frontend/tests/host-handles.test.ts; docs/windows-handles.md.

For Phase A start with relevant guidance and models/native_windows/windows,
host_runtime/host_models, hosts/WindowsResults and synthetic fixture contracts;
do not read every full historical test or unrelated spec section by default.
Name any necessary additional source before reading or editing it; the controller
checks the approved broader boundary and relevance. Never expand into excluded data.

## Public primary native references

- [GetPerformanceInfo](https://learn.microsoft.com/en-us/windows/win32/api/psapi/nf-psapi-getperformanceinfo)
  documents a BOOL result, a PERFORMANCE_INFORMATION output buffer and its byte size;
  dynamic Psapi.dll loading is documented, with K32GetPerformanceInfo on newer OSs.
- [PERFORMANCE_INFORMATION](https://learn.microsoft.com/en-us/windows/win32/api/psapi/ns-psapi-performance_information)
  defines DWORD HandleCount as the current open-handle count. Its other fields are
  not permission to export additional metrics in this task.

These facts do not prove deployment behavior. Real Windows and mounted UI
acceptance remain pending unless separately authorized and actually performed.

## Execution and verification

Preserve all earlier staged work. Respect AGENTS/development/security/design rules,
OOP boundaries and small components. No .env/secret/real credentials/runtime DB/log/
browser/session/user-profile or outside-workspace reads; no unrelated source
transfer, nested agents/CLIs/connectors, host/Portal/SQL connections, host/service/
security changes, deployment/server/browser startup, installation or notifications.
Do not retry/bypass recorded tool denials, including Git commit and direct .venv or
inline Node commands. Route gates through lean-ctx and the fixed repository runner.

Add one bounded host-handles slice covering only affected source/tests; run
`python scripts/backend.py check --slice host-handles`, with slice formatting as
needed. From frontend run npm test, npm run lint, npm run format:check, npm run build.
No overlapping full backend runs while building. Codex independently verifies
stable source; consolidated product checks belong to final handoff. Feature docs
record actual behavior/counts and pending native/visual proof. Report exact touched
paths, existing-test changes/reasons, gates, unresolved questions and any disagreement
with Codex's design review. Leave code unstaged for review and same-session rework.
