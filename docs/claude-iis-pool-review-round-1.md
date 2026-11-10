# IIS pool review round1: stored namespace and readable UI

Resume SAME f3137f03-427b-4789-8236-060f0405b48b, exact Opus5.5 High, normal writer.
Owned14486 TERMINAL0 returned a complete report. Author1029 backend/272 frontend
plus quality gates are prior-tree proof, not independent acceptance. Codex reviewed
native driver/ABI/reader, closed models, integration and new source/test sections.
No author/check is active now. Original scope/exclusions remain unchanged; no
runtime artifacts, protected test_config.py, real/native connections, startup,
package install, stage/commit, API/reset/paid workaround or competing writer.

## P2: stored namespace invariant is missing

Confirmed source path: HostMetricRuntime._validate_measurements rejects pool aliases
colliding with Windows disk/network/latency or IIS-file aliases, but that guard is
only called on live reads. StoredMetricCollection.model_validate_json and
MetricCollectionRepository.retained validate HostMetricResult; its pool validator
checks timing only. AgentTelemetry currently has no cross-namespace validator.
MetricCaptureHistoryStorage then drops Windows disks and IIS files before exposing
pools. A corrupted retained payload can therefore have a pool alias equal to a disk/
file alias and survive into selected-hour evidence after the contradicting carrier
has been projected away. This contradicts the closed namespace/retained revalidation
contract. The current corrupt-row tests do not exercise this case.

First add a meaningful isolated-storage regression demonstrating the behavior,
then fix at the shared MODEL boundary: AgentTelemetry should enforce pool aliases
disjoint from any reported Windows disks/network/disk_latency and IIS files whenever
pools are present. Existing pre-pool behavior stays unchanged. Its existing always-
revalidate policy should protect live parse, agent output and retained JSON alike.
Remove the now-redundant new pool-only check from HostMetricRuntime rather than
duplicating the rule or importing runtime services into storage/models. Keep all
older Windows/IIS validation untouched.

For the narrower MetricCaptureSnapshot enforce what it can still represent: pool
aliases disjoint from projected windows.network/disk_latency aliases. Apply the
same represented invariant in frontend metric-history-validation.ts. Do NOT expose
withheld disk/file identities solely to check this. A small task-specific predicate
may be shared by actual consumers; no generic validator framework or dependency.

Proof: persisted synthetic JSON with pool-versus-disk and pool-versus-IIS-file
collisions is refused BEFORE projection and cannot be reopened through saved-latest
or selected-hour routes. Direct snapshots with pool-versus-network/latency collisions
are refused by backend/frontend, even with a null clock. Keep exact grant/owner,
privacy/unknown/source-time and ordinary zero/legacy compatibility cases. Report an
actual RED only if executed; do not present source reasoning as test execution.

## P3: keep the new UI readable and mixed-direction labels isolated

The user wants a console easier to use than the native Portal. IisPoolNote currently
puts provider-duplicate mechanics and pending native acceptance into permanent
product text; the table repeats method details and raw completeness enum values.
Keep detailed native contracts/acceptance in feature docs and this review record.

Keep visible pool label, reported state, recycle total and a concise unknown reason.
Use plain source-evidence labels such as Both values reported / Some values unknown /
Values not verified, rather than bare enum words. Wrap configured labels in bdi in
both live and capture rows. Keep friendly Unicode labels and exact selector binding.
Use a short visible scope/limitation sentence; detailed reading guidance can be in a
semantic details/summary disclosure (keyboard accessible, existing DESIGN classes).
Explain that pool state does not prove the web application works, totals can reset
and unknown values were not verified. Do not display fixed method metadata or a
hard-coded developer acceptance checklist as the operator's data.

HostPage already displays the long interpretation list above results. It may be
placed under a clearly labelled Scope and limits disclosure, preserving ALL notes
and leaving actual evidence, failures, session/grant state and unknown reasons
visible. Do not redesign unrelated pages. Keep per-cell reasons useful; if shortening
them use fixed human-readable labels, never raw exceptions. No mounted proof is
claimed; the existing browser/server-start denial remains binding.

## Finish

Only task files from the implementation manifest plus these already-used shared
model/parser sections are needed; no new external transfer scope. Keep existing
test files unchanged, add cases to the new feature test modules. Do not relax raw
type/status/probe/ambiguity or timestamp rules. Update feature docs/security scoped
report and run the host-iis-pools/backend and frontend tests/lint/format:check/build.
Format only exact changed paths. Ensure no new chunk warning. Return COMPLETE owned
stdout findings disposition, actual tests, edited files and any remaining concern;
freeze product/tests/runner after green author gates for Codex independent checks.
