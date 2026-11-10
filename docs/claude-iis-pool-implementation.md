# IIS pool monitoring: implement the challenged contract

Resume SAME design session f3137f03-427b-4789-8236-060f0405b48b, exact Opus5.5 High,
NORMAL WRITER. Read-only design72696 TERMINAL0 returned the complete report. Data
Store writer and all independent gates had terminated BEFORE that design dispatch;
accepted559/305/257 proof is in checkpoint-2026-10-22-datastore-review.md.
Claude is sole product/test/runner/feature-doc author; Codex guides/reviews/verifies.
Human-approved remaining-roadmap source scope applies, no new progression gate.

Implement the design from your owned report, subject to these controller decisions.
If a correction is unsafe or unsupported, explain the concrete counterexample before
editing that part; do not silently substitute an assumption or fabricate evidence.

## Accepted and corrected design

1. Accept max8 explicit local ASCII literal selectors, opaque aliases and configured
friendly labels; fixed two English APP_POOL_WAS counters, root AgentTelemetry.iis_pools,
independent state/recycle evidence, pool-only configuration, no discovery/actions.
No pool name, raw path, native message or exception is projected. Display labels are
operator-controlled text, so do NOT promise that a label cannot contain sensitive
information. Do NOT add a label-versus-selector inequality check: it does not ensure
privacy and unnecessarily rejects deliberate labels. Alias uniqueness is required;
casefold selector and label uniqueness is acceptable. Document configuration bounds.

2. Accept bounded same-collection backend-built #1 probes, max32 counters total. A
usable probe on EITHER fixed counter makes the pool ambiguous and withholds BOTH
facts. A function error or unknown probe status never proves absence; only function
ERROR_SUCCESS with raw CStatus NO_INSTANCE does. Independent per-counter unknowns
are otherwise allowed. Never automatically fall back to assumed first-instance
association or enumerate anything if the target provider behaves differently.

Controller verified the exact primary contracts (documentation only):
https://learn.microsoft.com/en-us/windows/win32/perfctrs/pdh-error-codes
NO_INSTANCE=0x800007D1; ACCESS_DENIED=0xC0000BDB. A generic fixed unavailable reason
for denied reads is fine; do not invent more detailed diagnostics from other failures.
https://learn.microsoft.com/en-us/windows/win32/api/pdh/nf-pdh-pdhcollectquerydata
Multi-counter collection may return success when some instances are missing. Inspect
EVERY raw CStatus. PDH_NO_DATA is NOT proof that a configured instance is absent.
The other checked type/path/state references remain in iis-pool-design-notes.md.

3. REJECT the proposed unconditional association='configured_name_single_instance_checked'
on every IisPoolMeasurement: unknown/ambiguous/probe-failed readings cannot assert
that success. Use descriptive fixed METHOD metadata instead, e.g.
selection_semantics='configured_named_counters_with_duplicate_probe'. The actual
per-counter admission/result and fixed issue encode what was established. Do not
add an elaborate redundant association state machine just to repair this label.
Known state/value needs its usable primary AND missing second-instance probe;
duplicate probe overrides both observations. Unrecognized state code remains unknown.
Only raw type0x00010000 and strict uint32 values, no rate/delta/lifetime/reset/health/
HTTP availability/cause inference. Native FILETIME never becomes fabricated UTC.

4. Accept narrow common native_pdh.py ABI/constants/function-signature extraction
with TWO actual consumers. Preserve the old disk module's public/private imports
used by tests, monkeypatch seams, lazy System32 loading and existing behavior.
No generic counter/query executor or broad native framework. Existing disk-latency
test file must pass UNCHANGED. Synchronous native calls are not forcibly cancellable;
the existing one-read gate bounds workers, not native call duration. Close query
in finally on every acquired-query path; do not claim close success without evidence.

5. Closed models: configured1..8 pools, unique aliases, fixed issues/messages,
state/count completeness and whole-pool aggregate consistency, strict bool/float/
numeric-string refusal. Zero remains observed zero. None/absence is unreported,
never negative or proof that the reader is disabled. Root key omitted only when
disabled, preserving old windows/iis null keys and original wire order. Constructor
does not sample; disabled configuration creates no native read.

6. Cover ALL host flows: live, saved latest, selected-hour and stored revalidation.
Add pool timestamps to existing freshness/skew checks and preserve current/final
grants/session/config,10s/1MiB bounds. No growth of host/native timeouts. Pool-only
is usable with existing partial host availability. No configured mapping becomes
a verified Web Adaptor/application dependency. Do not change unrelated completeness.
Saved labels are captured, never recomputed from current configuration.

7. Root capture field must be HOST ONLY even when clock is null: reject a database
capture containing pools at the outer-kind boundary, including no database metrics
and absent clock. No-validated-response/rejected-clock carriers contain no pool
facts. Native pool sample labels must fit the containing sample/read timing policy
in live and retained projections; do not bypass consistency on saved re-open.
Pre-feature host rows project to null without backfill. Update all three frontend
parsers; refuse malformed or mismatched data before rendering, preserving existing
session expiry/cache purge behavior. No invented source completeness or coverage.

8. Small semantic accessible IisPoolResults component + capture list/note, existing
DESIGN tokens/classes, neutral unknowns and text states. Mount in HostPage live/
saved and MetricCaptureResults selected-hour. Pools must still render when windows
is absent and alongside Windows evidence; avoid a misleading whole-capture empty
state in a pool-only result. No raw backend/native identifiers shown as labels.
No new dependencies or test framework. This repo uses node tests, NOT Vitest.
Use pure parser/format/request boundary tests plus source review; actual mounted
keyboard/responsive/Back/Forward proof remains pending because startup is forbidden.
Do not invent mounted proof, compile JSX via inline interpreters or add a runner
merely for superficial component tests.

## Minimal concrete source/edit manifest

Read guidance as needed: AGENTS.md, DESIGN.md, Development-Instructions.md and
applicable Security-Checks.md under docs/ai-guidance, spec3.3 layer2,
docs/{agent-readers,iis-pool-design-notes,windows-disk-latency}.md.

New production: backend/app/agent/{native_pdh,native_iis_pools,iis_pools}.py;
frontend/src/api/host-iis-pools.ts;
frontend/src/features/monitoring/IisPoolResults.tsx; any small task-specific label
helper genuinely needed by that component/tests.
Existing production edits: backend/app/agent/{__init__,models,reader,native_disk_latency}.py;
backend/app/monitoring/{host_runtime,host_models,metric_history_models,metric_history_storage}.py;
frontend/src/api/{hosts,metric-collections,metric-history,metric-history-validation}.ts;
frontend/src/features/monitoring/{HostPage,MetricCaptureResults}.tsx.
Read existing task-necessary host/metric storage and agent app/http_boundary imports.

New tests: backend/tests/{test_agent_iis_pools,test_host_iis_pools}.py;
frontend/tests/host-iis-pools.test.ts. Relevant synthetic helper only:
backend/tests/fixture_host_metrics.py; read named existing disk/agent/host/history
tests and their direct synthetic helpers to reuse fixtures; NEVER test_config.py.
Prefer all new feature proof in the new test modules. No old test removal/relaxation.
Runner scripts/backend.py: new host-iis-pools slice containing the exact changed
backend modules and relevant existing disk/agent/host/history/collector regressions
from your proposed report; retain existing slice behavior. ASGI test fixtures in
fixed runners are allowed; launching a fixture/server/browser process is forbidden.
Feature docs: new docs/iis-pool-monitoring.md and relevant agent-readers.md sections,
security scoped execution report. Codex owns design/review/status/continuation and
checkpoint records; do not edit those. No .env.example or dependency files needed.

Exclusions: no .runtime/.git/ignored/outside-workspace/auth/profile/browser/session/
real-env/credentials/customer/runtime/native response/database/log data, protected
test_config.py or nested external agent. No live Windows/PDH/registry/process/IIS/
host/SQL/Portal connection, mutation/settings/service action, deployment, notifications,
browser/server/fixture startup, package install, staging/commit or tool-denial bypass.
No paid/reset/API/account/model fallback. All native calls ONLY through injected
synthetic peers in tests; never instantiate a real reader to prove it works here.

## Required proof and finish

Use real fake-native ABI/path/resource tests, strict models, independent counter
failures, zero/unreported/unsupported/ambiguous/probe-failed cases, duplicate alias/
label/privacy checks, exact disabled compatibility and pool-only composition.
Prove grants/session revocation outrank late evidence, timing/body limits, retained
labels and host-only/no-clock/missing-old-field capture invariants. Front tests must
exercise actual live/saved/hour parsers and cancellation with representative safe
fixtures, not mirror source strings or assert import paths. Keep state mappings as
an explicit documented Console policy with native acceptance pending.

Run approved python scripts/backend.py check --slice host-iis-pools; frontend tests,
lint, format:check and build. Format ONLY exact changed files. Return COMPLETE owned
stdout report with design-challenge dispositions, exact files/old-test changes,
actual gate results, limitations and remaining native/mounted/full-product acceptance.
Freeze code/tests/runner when gates pass, then Codex reviews/independently verifies.
If incomplete near the turn cap, report precise remaining work before stopping;
do not burn all turns on exploration or leave no final report.
