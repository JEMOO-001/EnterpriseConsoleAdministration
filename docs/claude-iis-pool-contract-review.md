# Next IIS pool contract: bounded internal design review

PREPARED, not dispatched or implemented. Start only after the active Data Store
writer and its independent gates terminate. NEW read-only Claude Delegate session,
exact Opus5.5 High. Return a decision report within20 turns; no edits or gates.
The human approved the remaining-work source boundary and progression. No new
human approval is needed. Normally Claude implements/Codex reviews; Codex fallback
is authorized on ordinary Claude limits, without paid/reset/API/model substitution.

Read docs/iis-pool-design-notes.md first for checked primary sources and caveats.
Avoid broad exploration: resolve the native contract and integration decisions,
not a new full-product audit. Read only the necessary sections of:

- AGENTS.md, DESIGN.md, Development-Instructions.md and applicable Security-Checks.md
  under docs/ai-guidance; product spec3.3 layer2 only.
- backend/app/agent/{native_disk_latency,models,reader,iis,app}.py.
- backend/app/monitoring/{host_models,host_runtime,metric_history_storage}.py.
- frontend/src/api/{hosts,host-restart-indicators,metric-collections}.ts and relevant
  selected-hour host parser imports; frontend/src/features/monitoring/HostPage.tsx.
- scripts/backend.py slice definitions; docs/agent-readers.md configured composition.
- Only relevant fake-PDH test sections in backend/tests/test_agent_disk_latency.py,
  host fixture/helper import definitions; no unrelated/protected test source.

No outside source beyond cited public docs, .runtime/.git/ignored trees, real env,
auth/session/browser/customer/runtime/native data, test_config.py, packages, nested
agents or notifications. No Windows/IIS/PDH/registry/process/host/SQL/Portal calls,
browser/server/fixture launch, command execution, settings/service/recycle actions,
staging or commit. Read-only report via owned stdout only.

Proposed direction to CHALLENGE, not accept blindly:

1. Two fixed English APP_POOL_WAS counters: Current Application Pool State and
Total Application Pool Recycles. Max8 explicit local literal pool names, private
selectors, opaque resource aliases and distinct configured friendly labels. No
enumeration, wildcard, remote target, generic counter or operator-supplied # index.
Use lazy System32 x64 PDH only, pure injected fake API for tests. Preserve existing
disk adapter behavior/imports; narrow common raw ABI extraction only if worthwhile.

2. Explicit accepted raw policy PERF_COUNTER_RAWCOUNT0x00010000, usable CStatus0/1,
strict DWORD0..2^32-1, otherwise unknown/unsupported. Microsoft defines that numeric
type, but current target provider type still needs native acceptance. Seven state
codes are corroborated by IBM and current windows_exporter primary sources; outside
codes stay unknown. No borrowed WMI GetState0..4 mapping, native UTC from FILETIME,
delta/rate/window/reset time/uptime/health/cause/HTTP availability inferred.

3. Literal names without # select the first same-named instance, NOT proof of
uniqueness. Evaluate a fixed backend-built #1 probe for the selected literal name
and each fixed counter; only documented NO_INSTANCE may establish its absence.
Any duplicate or unverifiable ambiguity withholds associated facts. This is bounded
selected-name ambiguity checking, not wildcard discovery. If impractical, propose
a safer supported alternative and name assumptions; do not assert uniqueness just
because operator configuration rejects duplicate names. Reject _Total and path
syntax/control characters, trim/casefold collisions and overlong selectors.

4. Keep pool runtime reads separate from W3C files. Consider optional root-level
AgentTelemetry.iis_pools with LocalAgentReader(iis_pools=...) versus combining into
IisTelemetry; justify smallest cohesive boundary. Disabled omission must preserve
old exact wires. Default-disabled means no new native read. Pool-only configuration
must be usable. Closed per-state/count evidence with independent failures, observed
zero versus unreported older payload, configured labels captured in saved evidence.
Agent sample time is a containing read label, not exact/atomic native sample time.

5. Integrate existing host current/final grant/session/config checks,10s/1MiB limits,
response-time consistency, retained snapshots/collector/hour captures and EVERY
frontend host parsing path. New small accessible pool results component in live,
saved and selected-hour contexts. Do not turn configured mapping into a verified
Web Adaptor/application dependency. Sync PDH is not forcibly interruptible: existing
single-read gate bounds worker count, not a guaranteed native-call duration.

Report: chosen native read/identity/resource contract, uncertainty and compatibility,
exact minimal proposed edit manifest, OOP models/driver/reader/frontend boundaries,
meaningful synthetic ABI/missing/denied/type/zero/duplicate/privacy/history/late-session
regressions and a bounded runner slice. State remaining native/mounted acceptance.
Stop after the design; Codex will challenge it internally before implementation.
