# Queued Claude task: reported host clock differences

Status: SOURCE-AUTHORIZED, Phase A launch prepared. The human approved
docs/claude-remaining-roadmap-source-scope.md on 2026-10-21. This is a controller
assignment for the next real monitoring gap, after the handle-count checkpoint
is frozen, reviewed and independently verified. Do not run concurrently with it.

The handles checkpoint is now independently verified, documented and saved/staged.
Before duplicating this task, inspect its controller-process metadata and result
under .runtime/claude-host-clock-design-20261021-a/ (controller only; Claude must
not read runtime artifacts). Keep Git-visible files frozen during Phase A.

## Roles and first phase

Claude writes production code, tests, runners and feature docs. Codex only prepares
briefs, challenges designs, reviews diffs and independently verifies. Use the
signed-in first-party Claude Code account, exact Opus 5.5 High, no API/reset/credit
or model fallback. One task per new Claude session; rework stays in that session.

Phase A is read-only: inspect the minimal relevant source, compare alternatives
and return a concrete bounded design, touched paths, meaningful tests and open
semantic questions. Do not implement until Codex reviews the design. No shell,
edits, native sampling or external contact in Phase A.

## Product gap and intended result

The full specification's infrastructure layer requires comparing machine clocks.
Current host reads validate timestamp freshness but do not expose clock-difference
observations; source associations explicitly leave synchronization unknown.

Design a usable read-only observation/comparison of a configured agent's reported
UTC clock against the Console request interval. Preserve transmission/processing
uncertainty. Do not call this verified NTP synchronization or infer token errors,
health or root cause. SQL Server is the monitored database; Console persistence
defaults to SQLite. No persistence migration is requested.

## Questions that the design must resolve

1. Inspect when LocalAgentReader sets AgentTelemetry.checked_at and how the fixed
   authenticated GET is produced. Can this existing point timestamp support a
   clearly conditional reported-clock difference interval, or is an additive
   explicit observation contract needed? Compare both, name assumptions and
   choose the smallest honest usable result. Do not silently alter old timestamps.
2. One remote timestamp does not establish symmetric network delays. Avoid a
   falsely precise midpoint offset. Consider conservative lower/upper bounds from
   Console send/receive UTC times, with a monotonic duration check. Explain time
   axis, local clock jumps, negative/nonfinite intervals, scheduling uncertainty,
   sample age, cached/older sources and the limits of detecting clock steps.
3. Preserve existing authentication, exact current/final grants, TLS, fixed origin,
   no-cookie/redirect policy, bounds, session revalidation and deadlines. Clock
   diagnostics must never make stale or invalid metrics acceptable. If a validly
   shaped remote timestamp is outside freshness bounds, discuss whether a narrow
   separately labeled clock observation can survive while all native metrics stay
   withheld. Reject unvalidated response bodies and unknown clock evidence safely.
4. Define closed typed outcomes, bounded safe values, source/sample/Console times,
   units, fixed interpretation and safe reasons. Missing/invalid evidence is not
   zero. No health thresholds, drift rate, continuous monitoring, causation or
   automatic time-setting behavior. Keep native infrastructure observations
   independent and legacy agents/retained snapshots readable.
5. Propose a concrete UI that lets an operator inspect the interval and understand
   why a useful comparison may be unknown. Address how two granted source readings
   can or cannot be compared without claiming simultaneous samples or continuous
   clock stability. Prefer existing host reads and retained-capture UI; justify a
   new route before adding one. Do not add automatic polling or native probes.
6. Cover live, saved and selected-hour capture paths only where semantics remain
   valid. Explicitly separate Console capture time, agent point time and request
   bracket. Preserve all owner/source identity, expiry, caps and final-authority
   checks. Do not rewrite historical records or fabricate clock data for them.

## Minimal source manifest

- This brief; AGENTS.md; DESIGN.md; docs/ai-guidance/Development-Instructions.md;
  relevant Security-Checks.md sections; docs/environment-profile.md;
  docs/agent-readers.md; docs/metric-capture-history.md;
  docs/Data About Idea/portal-console-full-spec.md infrastructure layer only.
- Backend read context: backend/app/agent/{reader,app,models,http_boundary}.py;
  backend/app/core/clock.py; backend/app/api/{host_metrics,metric_history}.py;
  backend/app/monitoring/{host_models,host_runtime,metric_collector_models,
  metric_history_models,metric_history_storage,metric_storage}.py.
- Synthetic tests: backend/tests/{fixture_host_metrics,test_host_metric_api,
  test_host_handles,test_metric_history_api,test_metric_history_storage,
  test_monitoring_metric_collector,fixture_metric_history}.py; scripts/backend.py.
- Frontend: frontend/package.json;
  frontend/src/api/{hosts,host-handles,metric-collections,metric-history,
  metric-history-validation,session-read}.ts;
  frontend/src/features/monitoring/{HostPage,MetricCaptureResults,
  HandleResults,WindowsResults}.tsx; useMonitoringQuery.ts;
  frontend/tests/{host-handles,metric-history}.test.ts.
- Likely new paths, subject to design: backend/app/monitoring/host_clock.py and
  host_clock_models.py; backend/tests/test_host_clock.py;
  frontend/src/api/host-clock.ts;
  frontend/src/features/monitoring/HostClockResults.tsx;
  frontend/tests/host-clock.test.ts; docs/host-clock-observations.md.

Start with timestamps and transport/admission contracts, not every historical
test. Name a necessary additional path before reading/editing it; Codex checks
relevance and the approved boundary. Protected backend/tests/test_config.py,
all real environment/credential files, runtime databases/logs/customer data,
.runtime, browser/session state, ignored/profile/auth stores and outside-workspace
source remain excluded. Do not read the preceding Claude runtime artifacts.

## Implementation and verification boundaries

After design review, keep OOP services and narrow typed transformations with small
React presentation components. Preserve incumbent tokens, semantic layout, focus
and responsive behavior. No placeholder success, native DLL calls merely to get a
time value already reported, NTP/registry/shell time queries, new dependencies,
workers, scheduler, arbitrary destination or host setting changes.

All testing is synthetic and isolated. Exercise actual transport-to-Console
composition, malformed and contradictory states, meaningful zero/difference
bounds, delay/asymmetric-interval cases, clock discontinuities and unavailable
observations, old snapshots, expiry and selected-hour reads, sign-out/current/final
grants, privacy and independent other measurements. Do not weaken existing tests.

Use lean-ctx and the fixed backend runner; add a bounded host-clock slice only
after the reviewed design. Run its check, then frontend npm test/lint/format:check/
build. Codex independently verifies frozen source. Full consolidated product
verification belongs to final handoff. No native/Portal/SQL Server connections,
host/security/service changes, deployment, browser/server startup, installation,
notifications, nested external agents, staging or commits. Do not retry or bypass
prior tool denials. Report exact paths, test edits and actual gates; keep real
environment and mounted acceptance pending unless separately authorized/proved.

If MCP tools are not exposed, use the installed lean-ctx CLI for commands:
`C:/Users/RTX/AppData/Roaming/npm/node_modules/lean-ctx-bin/bin/lean-ctx.exe -c "<fixed command>"`.
Missing MCP availability does not authorize bypassing the lean-ctx command path.
