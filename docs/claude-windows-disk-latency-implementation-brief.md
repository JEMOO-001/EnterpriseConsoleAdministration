# Claude implementation task: Windows disk latency

Prepared 2026-10-20 after the human resumed all remaining work, requested no
approval gates between steps and reiterated that Claude implements while Codex
only guides/reviews/validates. This is a narrowly manifested task, not permission
to inspect arbitrary repository or runtime data. Do not transfer any excluded data.

SOURCE-TRANSFER STATUS: explicitly APPROVED by the human on 2026-10-20:
"Approve this scoped Claude implementation" in response to the exact manifested
transfer request for design, implementation and rework using Opus 5.5 High.
The earlier unapproved launch was rejected before any process or transfer; this
new authorization permits the scoped launch. All exclusions remain in force.
The human's no-per-step-approval instruction remains in effect for progression.

## Roles and stop conditions

Use the installed Claude Delegate relay and exact **claude-opus-5-5**, **high**
effort for this native/security boundary. Use the existing signed-in first-party
Claude Code account. No API-key billing, extra credits, resets, fallback models,
other agents, nested CLIs, MCP connectors or skills. If unavailable, stop and report.

**Phase A: read-only design.** Read only the manifest below and this brief; do not
edit, run shell commands or sample the host. Propose a concrete minimal design
against current source, compare at least two read-only native strategies, explain
why rejected alternatives fail, and identify exact DTO fields, state/units/time/
identity semantics, compatibility, bounds, touched paths and tests. Return the
design for Codex review; do not start implementation in this phase.

**Phase B: after Codex design review, in the same Claude session.** Claude owns all
production code, tests, runner and feature docs. Implement the reviewed design,
run focused gates and fix your failures. Codex will review and independently test;
send corrections back to this session rather than expecting Codex to implement.
Do not stage, commit, push, reset, clean, switch branches or change older work.

## Product result

Add optional Windows logical-volume disk read/write latency evidence through the
existing granted agent -> Console -> live/saved/selected-hour views. The full spec
requires disk latency; existing DiskMeasurement only observes capacity/free space.
Do not turn cumulative counters into an invented latency or health assessment.
The user's database is SQL Server; Console history defaults to SQLite. No migration,
database connection, new scheduler, dependency installation or new route is needed.

Acceptance:

- Default disabled. Read only explicitly configured bounded local volume instances;
  no wildcard, remote machine, arbitrary performance-counter string or enumeration.
  Keep native drive/volume identity and counter paths agent-local; opaque configured
  aliases only in Console evidence. Explain whether existing disk aliases are reused
  or a separate bounded namespace is necessary; preserve network alias guarantees.
- Use documented native performance reads without enabling counters or changing host
  settings. **Do not use IOCTL_DISK_PERFORMANCE**: Microsoft documents that it enables
  counters. Do not invoke diskperf, WMI scripts, PowerShell counters, a shell/process,
  registry writes, services or arbitrary commands as a fallback.
- Compare language-neutral PDH formatted two-sample reads with an alternative raw
  two-sample/native approach. Propose a supported minimal strategy before edits.
  Where two samples are required, honor native timing semantics and report the
  actual measurement interval. Check both function status and each counter CStatus;
  PDH query success alone does not establish each configured instance exists.
- Preserve unknown for unsupported/unavailable/invalid/no-I/O evidence. A genuine
  measured zero must remain zero. Do not label no completed operations as zero
  latency. Never average read/write values without valid operation weights.
- Bind both samples to the configured local volume scope; analyze disappearance,
  drive reassignment, resets, first sample, stale interval and restart behavior.
  Do not claim stable physical-disk identity or cross-sample continuity from an
  opaque alias alone. Explain how native identity change is detected or withheld.
- Reject booleans, negative/nonfinite/overflow numbers and malformed/native errors.
  Preserve exact raw integers where used; no JavaScript rounding. Keep latency
  units unambiguous. Close native queries/handles on all error paths. Lazy native
  loading must fail safely on unsupported platforms/ABI.
- Keep CPU/memory/disk-capacity/network/IIS evidence independent when latency fails.
  Reuse fixed authenticated agent GET, exact grants, TLS, no cookie forwarding,
  current session/source admission, safe errors, freshness, byte/concurrency/read
  deadlines and private retention. Analyze native blocking honestly: do not promise
  forced interruption of synchronous Win32 calls. Escalate a design conflict before
  violating existing bounds or spawning unbounded workers.
- Old agents and retained payloads without latency continue to work. Omit disabled
  optional wire fields where needed for legacy Console compatibility. Carry valid
  evidence through existing collections/captures without a new persistence system.
- Use small React components and existing styles/tokens/semantic tables. Show source
  scope, observation window and Unknown reasons. No whole-host totals, saturation,
  alert, health threshold or root-cause claim is in this task.
- Tests use synthetic native boundaries and temporary migrated storage only. Cover
  actual production composition, status/CStatus, invalid identities/values, first/
  idle/stale/reset/reassigned scope, partial independent failures, legacy payloads,
  exact integers, zero/unknown, saved reads, privacy sentinels and existing authority
  fences. Never weaken/delete/skip existing assertions to obtain a green gate.

## Exact source manifest

Only this brief and the following project files may be read/sent to Anthropic.
Paths are workspace-relative. No recursive/broad source scans are authorized.

Guidance and feature docs:

- `AGENTS.md`
- `DESIGN.md` (only relevant feature notes may change)
- `docs/ai-guidance/Development-Instructions.md`
- `docs/ai-guidance/Security-Checks.md` (only append actual scoped verification)
- `docs/Data About Idea/portal-console-full-spec.md`
- `docs/environment-profile.md`
- `docs/agent-readers.md` (only relevant setup/contract updates)
- `docs/metric-capture-history.md` (only relevant capture guidance)
- `docs/windows-network-metrics.md` (read-only compatibility context)

Backend source:

- `backend/app/agent/__init__.py`
- `backend/app/agent/app.py`
- `backend/app/agent/http_boundary.py`
- `backend/app/agent/models.py`
- `backend/app/agent/native_windows.py`
- `backend/app/agent/native_network.py` (read-only compatibility context)
- `backend/app/agent/network.py` (read-only compatibility context)
- `backend/app/agent/reader.py`
- `backend/app/agent/windows.py`
- `backend/app/monitoring/host_models.py`
- `backend/app/monitoring/host_runtime.py`
- `backend/app/api/host_metrics.py`
- `backend/app/monitoring/metric_collector.py`
- `backend/app/monitoring/metric_collector_models.py`
- `backend/app/monitoring/metric_history_models.py`
- `backend/app/monitoring/metric_history_storage.py`
- `backend/app/monitoring/metric_schema.py`
- `backend/app/monitoring/metric_storage.py`

Synthetic tests and runner:

- `backend/tests/test_agent_app.py`
- `backend/tests/test_agent_windows.py`
- `backend/tests/test_agent_network.py` (read-only compatibility context)
- `backend/tests/test_host_network.py` (read-only compatibility context)
- `backend/tests/test_host_metric_api.py`
- `backend/tests/fixture_host_metrics.py`
- `backend/tests/test_monitoring_metric_collector.py`
- `backend/tests/test_metric_history_api.py`
- `backend/tests/test_metric_history_storage.py`
- `backend/tests/fixture_metric_history.py`
- `scripts/backend.py` (only relevant bounded slice paths/test patterns)

Frontend source, tests and package context:

- `frontend/package.json` (read-only gate context)
- `frontend/src/api/hosts.ts`
- `frontend/src/api/host-network.ts` (read-only compatibility context)
- `frontend/src/api/session-read.ts` (read-only context)
- `frontend/src/api/metric-collections.ts`
- `frontend/src/api/metric-history.ts`
- `frontend/src/api/metric-history-validation.ts`
- `frontend/src/features/monitoring/HostPage.tsx`
- `frontend/src/features/monitoring/WindowsResults.tsx`
- `frontend/src/features/monitoring/NetworkResults.tsx` (read-only context)
- `frontend/src/features/monitoring/MetricCaptureResults.tsx`
- `frontend/src/features/monitoring/useMonitoringQuery.ts` (read-only context)
- `frontend/src/features/monitoring/database-value.ts` (read-only context)
- `frontend/tests/metric-history.test.ts`
- `frontend/tests/host-network.test.ts` (read-only compatibility context)

Proposed new task paths; may be narrowed after Phase A:

- `backend/app/agent/native_disk_latency.py`
- `backend/app/agent/disk_latency.py`
- `backend/tests/test_agent_disk_latency.py`
- `backend/tests/test_host_disk_latency.py`
- `frontend/src/api/host-disk-latency.ts`
- `frontend/src/features/monitoring/DiskLatencyResults.tsx`
- `frontend/tests/host-disk-latency.test.ts`
- `docs/windows-disk-latency.md`

If more existing files or different new paths are necessary, name them and explain
the dependency to Codex before reading/editing them. Do not widen scope yourself.

Exclude .env/settings/credential files, real credentials, runtime databases/logs,
ignored runtime trees, browser/session data, local Claude transcripts, app/auth
storage, unrelated repository source and outside-workspace data. Do not inspect
credential storage; the relay owns normal first-party authentication. Do not send
application runtime artifacts for debugging.

## Project constraints and gates

Follow supplied development/security guidance: organized OOP services and injected
native/client/repository boundaries; routes/pages orchestrate. Small typed React
components/hooks; loading/empty/error/unknown/success states; semantic keyboard-
accessible UI and current DESIGN tokens. Preserve old behavior and exact privacy/
authority boundaries. Do not mark missing setup or synthetic proof as live success.

Native Windows relay tools are not an OS sandbox. Stay within the manifest and
local synthetic task. Never access Portal/SQL Server/real host/logs, launch servers/
browsers, deploy, acquire credentials, change host/service/security settings or
send notifications. Preserve all staged prior work. Respect existing denials for
Git commit, browser/server startup, direct .venv interpreters/test tools, inline
Node execution and broad ignored-tree scans; do not retry or bypass them.

Phase A uses Read/Glob/Grep only. Phase B should route gate commands through the
installed lean-ctx CLI and the fixed repository runner. Extend one bounded backend
slice (e.g. host-disk-latency) with only affected files and meaningful test patterns,
then run `python scripts/backend.py check --slice host-disk-latency`. Format only
the same slice with the runner when needed. Do not run overlapping full suites
repeatedly. From frontend, use existing formatting scripts for touched paths and
run `npm test`, `npm run lint`, `npm run format:check`, `npm run build`. Report exact
blocks without bypasses. Codex independently runs focused checks and consolidated
verification after implementation settles. Mounted UI and native Windows acceptance
remain pending until their execution is authorized/available.

## Primary public references reviewed by Codex

- [Collecting Performance Data](https://learn.microsoft.com/en-us/windows/win32/perfctrs/collecting-performance-data): many counters require two samples; documented minimum interval is one second.
- [PdhAddEnglishCounterW](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhaddenglishcounterw): language-neutral counter paths.
- [PdhCollectQueryData](https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhcollectquerydata): query success is insufficient to prove every instance exists; inspect counter status.
- [IOCTL_DISK_PERFORMANCE](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-ioctl_disk_performance): enables counters, therefore excluded from this read-only task.

These reference facts are context, not proof of a finished implementation. Do not
invent unsupported APIs/fields. If essential details cannot be proved from the
approved source/context, return an explicit design question to Codex.

## Closing report

Phase A: alternatives, chosen design with evidence, schema/state/identity/time
semantics, exact paths, risks, tests and unresolved native questions. No edits.
Phase B: actual behavior and touched paths, tests changed and why, real gate output,
unexpected changes/failures, pending native/browser acceptance and any scope gap.
Leave changes uncommitted and unstaged for Codex review; rework in this session.
