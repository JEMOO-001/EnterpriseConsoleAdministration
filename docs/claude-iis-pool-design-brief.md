# Prepared next task: IIS application-pool monitoring design

LATEST2026-10-21: direct Codex implementation/design is now authorized when Claude
is limited; exclusive-author/wait clauses below are historical and superseded.
Data Store focused gates now pass529backend/253frontend; its independent final-delta
review is separately prepared in claude-datastore-final-review-brief.md for ordinary
Claude availability. Current public-source research: iis-pool-design-notes.md.
No IIS production code or native call has been executed. Do not redo Data Store fixes.

NOT DISPATCHED. Finish and independently accept the current Data Store validation
checkpoint first. This is a controller assignment, not a feature implementation
or a claim that IIS pool monitoring is complete. Use a NEW read-only Claude session,
exact Opus5.5 High, only after the current writer has terminated and Git-visible
source is stable. Codex must review/challenge the design before implementation.

The human authorized all remaining work without per-step gates and approved
claude-remaining-roadmap-source-scope.md. Claude owns all later product/test/runner/
feature-doc changes; Codex only guides, reviews and independently verifies. Preserve
all older staged work; no commits or reset/clean. No duplicate implementation.

## Product gap and acceptance design

Specification section3.3 layer2 asks for IIS application-pool status and recycle
evidence. Current standalone agent has Windows telemetry and explicitly configured
IIS W3C file observations, but LocalAgentReader/AgentTelemetry expose no pool runtime
state/recycle component. Do not treat logs, worker absence, website state or uptime
alone as an authoritative pool/recycle verdict. Cover explicitly configured pools
with aliases, strict privacy, current/final host grant/session/config checks and the
existing live/saved/selected-hour flows. Disabled compatibility must remain exact.

Evaluate native read-only approaches, including current configured pool state and
documented cumulative recycle evidence or bounded recycle observations. Verify actual
API/counter/event contract and identity association; do not invent numeric state
codes by borrowing them from a different API. Distinguish native unknown state,
unsupported/missing/denied/failure, observed zero and absent older evidence. Explain
counter lifetime/reset/remapping limits and whether any delta/rate is justified.
If reliable recycle source semantics cannot be established from primary evidence,
identify the precise remaining gap rather than falsely closing the roadmap entry.

Compare reuse of the existing private native PDH adapter pattern versus a fixed
configured IIS runtime read; justify complexity, identity and security. Do not add
a generic shell, WMI query, executable/argument/URL or event query supplied by a
browser. Any future native calls must be lazily instantiated and exercised ONLY by
synthetic adapters in this workspace. No actual Windows/IIS/host read now, including
AppCmd, PowerShell, WMI, PDH, process listing or event/registry queries. No settings,
service lifecycle or recycle action. No runtime/browser/server/fixture launch.

Microsoft primary references checked by Codex on2026-10-21 (documentation only):

- https://learn.microsoft.com/en-us/iis/wmi-provider/applicationpool-getstate-method
  documents one WMI method's uint32 state mapping0–4. This mapping is specific to
  that method, not evidence of PDH or another API's numeric codes.
- https://learn.microsoft.com/en-us/iis/get-started/getting-started-with-iis/getting-started-with-appcmdexe
  documents fixed LIST of a named object, text/XML output and system executable
  location. This establishes command syntax only, not deployment/provider proof.
- https://learn.microsoft.com/en-us/dotnet/api/microsoft.web.administration.applicationpool.state?view=iis-dotnet
  and https://learn.microsoft.com/en-us/powershell/module/webadministration/get-webapppoolstate?view=win10-ps
  are additional runtime-state approaches to evaluate, not approved host execution.
- https://techcommunity.microsoft.com/blog/iis-support-blog/performance-counters-for-monitoring-iis/683389
  names APP_POOL_WAS state and uptime counters. It does not establish numeric state
  mapping or a recycle counter contract. Codex found no authoritative exact recycle
  counter contract in the bounded initial search; independently resolve this gap.

## Minimal READ ONLY manifest

- AGENTS.md, DESIGN.md, docs/ai-guidance/Development-Instructions.md, applicable
  docs/ai-guidance/Security-Checks.md sections, docs/completion-goal.md,
  docs/implementation-status.md, docs/roadmap.md and latest continuation header.
- docs/Data About Idea/portal-console-full-spec.md sections2–4 and Windows agent scope.
- backend/app/agent/{models,reader,app,http_boundary,windows,native_windows,
  native_disk_latency,disk_latency,native_handles,handles,iis,iis_parser}.py
- backend/app/monitoring/{host_models,host_runtime,host_clock_models,collector,
  history_storage,storage}.py and backend/app/api/monitoring.py.
- backend/tests/{test_agent_app,test_agent_disk_latency,test_agent_handles,
  test_agent_iis_files,test_agent_iis_parser,test_monitoring_hosts,
  test_monitoring_host_history,test_monitoring_host_clock}.py, where present,
  plus their task-necessary synthetic helpers. Never test_config.py.
- frontend/src/api/{hosts,host-disk-latency,host-handles,host-restart-indicators}.ts;
  frontend/src/features/monitoring/{HostPage,HostClockResults}.tsx;
  relevant small existing host rendering components/local styles found from imports;
  frontend/tests/{host-disk-latency,host-handles,host-restart-indicators}.test.ts.
- scripts/backend.py, frontend/package.json, relevant checked feature docs
  windows-disk-latency.md, windows-handles.md and host-clock-observations.md; RUN-DEV.md.

If a named path is absent, locate only the relevant same-tree source equivalent;
do not widen into ignored/protected/unrelated data. No real .env or secrets, native
exports/customer data, runtime DB/logs, .runtime, .git contents, installed packages,
browser/profile/session/auth storage, outside-workspace source, nested external
agents or unapproved transfers. Existing tool/command/commit/artifact denials bind.
This task does not need .env.example; controller checks precede any future transfer.

## Required report and stop condition

Return the complete design through owned stdout, no product/test/doc edits or gates.
Give documented native operations/types/identity/security/timeout/resource semantics,
rejected alternatives, closed wire contract/config/schema/finite caps, OOP module
boundaries and small UI, exact synthetic regressions and bounded runner slice,
compatibility/migration/native acceptance requirements and precise proposed edit
manifest. Bound exploration and return before the turn cap. No placeholders presented
as implemented behavior. Await Codex's internal design challenge/decision, not a new
human next-step/source approval within the approved boundary.
