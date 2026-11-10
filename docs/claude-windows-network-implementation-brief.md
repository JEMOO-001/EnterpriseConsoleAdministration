# Claude delegation: Windows network counters

Prepared 2026-10-20. The human explicitly approved this scoped Claude implementation.
Phase A is authorized for the manifest below; Phase B follows Codex design review.
No implementation has started at dispatch preparation.

## Roles, task and stop condition

The human requests that Claude perform implementation, tests and feature
documentation today. Codex only prepares the assignment, reviews design/diffs,
independently validates the result and manages the review checkpoint. Send review
corrections back to the same Claude session; Codex must not implement them itself.
This authorizes ONE monitoring checkpoint, followed by a report and a human gate.
It does not resume the paused hourly automation or complete the overall roadmap.

Add read-only Windows network-interface counters through the existing granted
agent → Console → live/saved host evidence flow. CPU, memory and disk support
already exist; network metrics are a missing monitoring capability in the full
specification. Preserve all existing behavior and the user's SQL Server monitoring
target. Console persistence defaults to SQLite; no storage migration is requested.

Use exact model **claude-opus-5-5** with **high** effort for this native/security
boundary. Claude Code 2.1.291 is installed and `claude auth status` reports a
signed-in first-party Claude account. Exact model availability is not yet proved;
the dispatch must verify the actual init model, and stop on unavailable model,
authentication failure or quota exhaustion. Do not silently use another model,
API-key billing, additional credits, a reset or a paid fallback. For later simpler
tasks the human also permits Sonnet 5.5 High, but it is not this task's silent fallback.

## Two phases, one task

**Phase A: read-only design.** Use the delegation skill's `--read-only` profile.
Read only the approved manifest below. Compare at least two minimal native-source
and identity strategies, justify the chosen approach against the existing source,
and give exact DTO fields, time/counter/identity semantics, admission limits,
backward compatibility, touched paths and meaningful acceptance tests. Explain
how configured interface reads differ from automatic enumeration and how you
avoid exposing native identity or inventing continuity. Do not edit or run shell
commands. Return a concrete plan and wait for Codex's review delta.

**Phase B: implementation after design review.** Resume the same task with the
normal delegation profile. Claude owns all production/test/feature-doc changes.
Implement the reviewed design end to end, run focused gates, fix its own failures
and report the actual results. If additional existing source is needed outside
the approved manifest, name it and stop that dependent work; do not widen the
transfer scope yourself. New files are limited to the paths stated below.

## Acceptance conditions

- Read native cumulative received/sent bytes, receive/transmit errors and discards
  for explicitly configured interfaces, using documented Windows APIs. Prefer a
  small injected native boundary. Default to no configured interfaces; no automatic
  host enumeration or process/command execution is authorized by this task.
- Bound configured interfaces and output, reject duplicate/invalid selectors and
  preserve exact unsigned 64-bit counters through HTTP, retention and browser
  presentation. If current JSON number transport cannot preserve them, propose
  a compatibility-safe exact representation before implementation.
- Native interface names, descriptions, GUIDs, MACs, addresses, indexes and LUIDs
  are backend-only configuration/native evidence. Only configured opaque resource
  aliases cross the agent boundary. Do not manufacture persistent identity or
  continuity after an interface change or restart.
- Missing/unsupported/failed reads are unknown, never zero. A measured zero remains
  zero. Failures stay independent of CPU, memory, disks and IIS. Old agent payloads
  and retained snapshots without network evidence must continue to work.
- These are cumulative per-interface observations, not rates, saturation, packet
  loss percentages, a whole-host aggregate, alerts, health or root-cause findings.
  Show the sample time and configured scope. Do not sum overlapping interfaces.
- Reuse the one fixed authenticated agent GET, exact Portal/account/source grants,
  TLS verification, no-cookie forwarding, source/session revalidation, freshness,
  byte/concurrency/deadline bounds, safe errors and private retention. Add no new
  arbitrary command, URL, path, credential or destination selector.
- Carry the evidence through existing native host reads, current metric collectors,
  saved host collections and selected-hour capture views where Windows evidence
  is already displayed. Avoid a second persistence system or a new scheduler.
- Keep backend OOP/composition boundaries and small React components. Use existing
  styles/tokens, semantic accessible controls and explicit unavailable/empty states.
- Use synthetic native/API boundaries and temporary migrated storage. Test actual
  production composition, invalid counters/identities, oversized/duplicate data,
  legacy payloads, exact large integers, zeros, partial independent failures,
  authority, expiry/cancellation, saved evidence and hostile privacy sentinels.
  Do not weaken, skip or delete existing assertions to obtain green checks.

## Allowed source-transfer manifest

Only these existing project files, this brief, and the new task files listed below
may be read/sent to Anthropic. Paths are relative to the current workspace.

Guidance/context (read-only except the indicated feature documentation):

1. `AGENTS.md`
2. `DESIGN.md` (feature notes may be updated after implementation)
3. `docs/ai-guidance/Development-Instructions.md`
4. `docs/ai-guidance/Security-Checks.md` (append actual scoped verification only)
5. `docs/Data About Idea/portal-console-full-spec.md`
6. `docs/environment-profile.md`
7. `docs/agent-readers.md` (update only relevant network contract/setup guidance)
8. `docs/metric-capture-history.md`

Existing backend source:

9. `backend/app/agent/__init__.py`
10. `backend/app/agent/app.py`
11. `backend/app/agent/http_boundary.py`
12. `backend/app/agent/iis.py`
13. `backend/app/agent/iis_parser.py`
14. `backend/app/agent/models.py`
15. `backend/app/agent/native_windows.py`
16. `backend/app/agent/reader.py`
17. `backend/app/agent/secure_files.py`
18. `backend/app/agent/windows.py`
19. `backend/app/monitoring/host_models.py`
20. `backend/app/monitoring/host_runtime.py`
21. `backend/app/api/host_metrics.py`
22. `backend/app/monitoring/metric_collector.py`
23. `backend/app/monitoring/metric_collector_models.py`
24. `backend/app/monitoring/metric_history_models.py`
25. `backend/app/monitoring/metric_history_storage.py`
26. `backend/app/monitoring/metric_schema.py`
27. `backend/app/monitoring/metric_storage.py`

Existing synthetic tests and runner:

28. `backend/tests/test_agent_app.py`
29. `backend/tests/test_agent_windows.py`
30. `backend/tests/test_host_metric_api.py`
31. `backend/tests/fixture_host_metrics.py`
32. `backend/tests/test_monitoring_metric_collector.py`
33. `backend/tests/test_metric_history_api.py`
34. `backend/tests/test_metric_history_storage.py`
35. `backend/tests/fixture_metric_history.py`
36. `scripts/backend.py` (only extend the bounded gate with relevant paths/patterns)

Existing frontend source, tests and package configuration:

37. `frontend/package.json`
38. `frontend/src/api/hosts.ts`
39. `frontend/src/api/session-read.ts` (read-only compatibility context)
40. `frontend/src/api/metric-collections.ts`
41. `frontend/src/api/metric-history.ts`
42. `frontend/src/api/metric-history-validation.ts`
43. `frontend/src/features/monitoring/HostPage.tsx`
44. `frontend/src/features/monitoring/WindowsResults.tsx`
45. `frontend/src/features/monitoring/MetricCaptureResults.tsx`
46. `frontend/src/features/monitoring/useMonitoringQuery.ts`
47. `frontend/tests/database-value.test.ts`
48. `frontend/tests/metric-history.test.ts`
49. `frontend/src/features/monitoring/database-value.ts` (read-only exact-counter presentation context)

Proposed new task files (names may be narrowed in the reviewed Phase A design):

- `backend/app/agent/network_models.py`
- `backend/app/agent/native_network.py`
- `backend/app/agent/network.py`
- `backend/tests/test_agent_network.py`
- `backend/tests/test_host_network.py`
- `frontend/src/api/host-network.ts`
- `frontend/src/features/monitoring/NetworkResults.tsx`
- `frontend/tests/host-network.test.ts`
- `docs/windows-network-metrics.md`

Do not read `.env` or other credential/settings files, real credentials, runtime
databases/logs, ignored runtime trees, browser/session data, local Claude transcripts,
app storage, unrelated repository files, or outside-workspace source. Do not invoke
other agents, sessions, MCP connectors, skills, nested CLIs or external notifications.
The standalone delegation relay handles normal Claude account authentication;
never print credentials or inspect its authentication storage.

## Development and execution constraints

The working tree contains earlier staged, verified work. Preserve it exactly.
Do not reset, clean, switch branches, stage, commit, push, install dependencies,
change host/security/service settings, sample the real host, deploy/start servers,
access the live Portal or SQL Server, read real logs, acquire credentials, or make
live mutations. Do not retry previously denied browser/server/direct-interpreter/
host/commit commands or use another tool as a bypass.

Prefer lean-ctx access. The read-only profile only supplies Read/Glob/Grep; no
shell or write tool is permitted in Phase A. In Phase B route authorized gate
output through the installed lean-ctx CLI and the fixed repository runner, without
invoking `.venv` interpreters or test tools directly. Preserve all existing safe
error, authority and data-minimization rules from the supplied project guidance.

Proposed focused gate commands, subject to the reviewed file scope:

```text
python scripts/backend.py format --slice agent
python scripts/backend.py check --slice agent
python scripts/backend.py check --slice hosts
python scripts/backend.py check --slice metric-history
python scripts/backend.py check --slice metric-collector
```

Use one bounded slice after extending the runner with any new source/test paths;
avoid repeatedly overlapping suites unnecessarily. From `frontend`, use existing
Prettier scripts for touched files, then `npm test`, `npm run lint`,
`npm run format:check` and `npm run build`. If the native Windows relay cannot run
a gate through the allowed tool profile, report the exact block without bypassing
permissions. Codex will independently run relevant gates as review, including one
consolidated backend check after all source changes stop. Mounted browser and real
native Windows acceptance remain pending under existing restrictions.

## Public primary references

- [GetIfEntry2: configured local interface read](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-getifentry2)
- [MIB_IF_ROW2: native field definitions and identity limitations](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/ns-netioapi-mib_if_row2)
- [GetIfTable2: enumeration, allocation and padding considerations](https://learn.microsoft.com/en-us/windows/win32/api/netioapi/nf-netioapi-getiftable2)

Prefer configured single-interface reads over new enumeration. These links are
supporting documentation, not permission for native sampling or host changes.

## Required closing report

For Phase A: alternatives, chosen design and evidence, touched paths, limits,
compatibility/security risks and exact tests. No implementation claim.

For Phase B: behavior implemented; files touched; actual gate commands/counts;
test changes and reasons; remaining native/visual acceptance; unexpected edits,
failures or scope gaps. Leave all edits uncommitted for Codex review. If Codex
finds an issue, implement the review delta in this same task and rerun the relevant
checks; Codex must remain the reviewer today.
