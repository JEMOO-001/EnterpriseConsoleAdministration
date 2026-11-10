# Next monitoring task: Windows restart indicators (Phase A only)

This is a new task after host-clock acceptance, not a request to modify active
clock work. Use a NEW Claude session, exact claude-opus-5-5 High, read-only profile.
The human approved the remaining-work source boundary on2026-10-21 and wants Claude
to implement all remaining work while Codex guides/reviews only. No progression or
source-transfer question is needed inside that boundary. First challenge the design;
do not implement until Codex returns its Phase B decision in this same session.

## Product gap and bounded outcome

The full spec lines186-198 includes Pending Reboot from Windows registry. Agent
coverage has CPU, memory, configured capacity/network/latency, system handles and
reported host-clock observations; it has no restart-indicator reader. Preserve all
accepted slices. SQL Server is the monitored database; persistence defaults SQLite.

Design a real optional/default-disabled local read-only restart-indicator reader,
agent -> current Console host read -> saved collection -> selected-hour capture ->
small React display. Reuse existing grants/auth/TLS/freshness/retention and narrow
source state patterns. No new route, dependency, migration, worker or scheduler.

Compare two concrete alternatives and justify the smallest defensible source:
1. Fixed local HKLM64 key-presence checks for Component Based Servicing/RebootPending
   and WindowsUpdate/Auto Update/RebootRequired, with per-indicator observed/not-
   observed/unknown states. Do not enumerate keys or read file names/value payloads.
2. A narrowly bounded addition for PendingFileRenameOperations, only if it can be
   supported, bounded and kept private without broad enumeration, unbounded value
   materialization or new COM/shell/WMI dependencies. Otherwise leave it explicitly
   uncovered in the docs and interpretation; do not pretend the selected keys cover
   all restart requirements.

Codex checked Microsoft primary references:
https://devblogs.microsoft.com/scripting/determine-pending-reboot-statuspowershell-style-part-2//
This archived2013 Microsoft-hosted guest article documents the CBS and WindowsUpdate
key names and PendingFileRenameOperations, but is NOT a universal/current support or
exhaustive reboot-state contract. Do not copy its remote registry/WMI/enumeration/
return-file-names approach. WUA's ISystemInformation.get_RebootRequired is documented
for update installation/removal only, also not universal:
https://learn.microsoft.com/en-us/windows/win32/api/wuapi/nn-wuapi-isysteminformation
Use these limits explicitly; propose an alternative with source evidence if better.

Requirements to resolve in Phase A:
- Only fixed agent-local HKLM paths, explicit64-bit view, read-only least access;
  no remote registry, caller-selected path, shell/PowerShell, enumeration, privilege
  elevation, write/delete/flush/restart, scanning or auto-remediation.
- Lazy platform/native access; imports/tests on non-Windows do not touch registry.
  No native/host call while designing/testing. Synthetic fake driver/module only.
- Strict per-indicator presence/absence/unknown distinctions. Access denied and
  failed/unsupported reads are unknown; key-not-found means only not observed for
  that specific selected path/view at that instant. No blanket reboot-not-required,
  healthy, complete-Windows coverage, urgency or causal claim. A present flag is
  observed evidence, not proof of a required/beneficial restart or an instruction
  to restart. Explain stale/third-party/unsupported-version limits.
- Individual failure must preserve other evidence and CPU/memory/disk/network/
  latency/handles/clock/IIS. Explain completeness aggregation without counting
  unknown as negative. Avoid false all-sources completeness on an empty check set.
- Bound count, object/value shape, issues and time interpretation. No raw key names,
  computer/user/file names, native errors or registry payloads in returned/logged/
  stored/browser data. Fixed human-readable method labels are okay; source paths
  belong only in developer guidance. Use containing sample timestamp honestly.
- Disabled old wire and stored compatibility, None/null unreported handling,
  strict DTO states, actual mutable-carrier validation, selected-hour projection,
  unknown retention/freshness and source/session/grant isolation must hold.
- Small components/current DESIGN tokens, useful neutral wording, no new CSS or
  framework unless justified. No controls implying a live restart was authorized.
- Native calls are synchronous and not forcibly cancelled; do not claim a hard
  native deadline from a Console HTTP deadline. Existing gates bound concurrency.

## Minimal task-specific read manifest

Guidance: AGENTS.md; docs/ai-guidance/Development-Instructions.md; applicable
Security-Checks.md sections1/2/3/5/14/15/19; DESIGN.md monitoring sections; full-spec
infrastructure lines170-208; this brief and approved source-boundary document.

Agent source: backend/app/agent/{__init__,models,reader,windows,native_windows,
handles,native_handles,app,http_boundary,clock_protocol}.py.
Console source: backend/app/monitoring/{host_models,host_runtime,host_clock_models,
metric_models,metric_storage,metric_history_models,metric_history_storage}.py.
Read-only relevant consumer if necessary: backend/app/monitoring/log_center.py.
Runner: scripts/backend.py; dependency declarations only if compatibility matters.
Synthetic tests: backend/tests/{test_agent_windows,test_agent_handles,test_host_api,
test_host_handles,test_metric_history_api,test_metric_history_storage,
fixture_host_metrics,conftest}.py; related helpers imported by these only when
necessary, never protected test_config.py. Do not dump unrelated test trees.
Frontend: frontend/src/api/{hosts,host-handles,metric-collections,metric-history,
metric-history-validation}.ts; frontend/src/features/monitoring/{HandleResults,
HostClockResults,HostPage,MetricCaptureResults}.tsx; frontend/tests/host-handles.test.ts;
frontend/package.json and tsconfig declarations only as needed.
Feature guidance: docs/{agent-readers,windows-handles,host-clock-observations,
metric-capture-history}.md. Proposed cohesive new restart-indicator modules/tests/
feature doc in these same trees are allowed at Phase B only.

First identify actual path/name differences rather than assuming a manifest file
exists. If another task-necessary source file within the approved boundary is
needed, name it and why in the Phase A report. No broader source dump.

## Non-negotiable execution and role boundaries

Never read/send real .env, credentials, databases/logs/customer/browser/session
data; .runtime/.git/.venv/node_modules/ignored outputs; profile/auth/app storage,
outside-workspace source or backend/tests/test_config.py. No live host/Portal/SQL,
external notification, deployment, host/security/service/settings changes, browser/
server/fixture startup, nested agent/CLI, API-key/paid/reset/credit/model fallback,
stage/commit or denied-command workaround. Native Windows restricted tools do not
provide OS isolation. Codex owns controller records; do not edit them or any file
in this read-only design phase. Existing staged work must remain intact.

For Phase B propose one bounded fixed runner slice and relevant existing agent/
host/history/clock/IIS regressions, not full backend each increment. Shell commands
must use installed lean-ctx CLI when allowed, not direct .venv/python-c/Ruff/Node-e.

## Phase A deliverable and stop condition

Report actual existing integration points; alternatives and selected native method;
precise closed states/invariants/privacy/resource/platform semantics; every needed
read/edit/new path; meaningful synthetic regressions; smallest gate commands and
uncovered real-environment proof. Challenge any Codex assumption. Do not edit or
run commands in Phase A. Stop for Codex review; this is an internal controller
handoff, not a human approval gate.
