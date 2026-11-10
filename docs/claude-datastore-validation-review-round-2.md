# Data Store validation: final source-review corrections

Resume SAME session786bac44-25b6-4398-8294-41c952802e31, exact Opus5.5 High.
Round1 owned46198 TERMINALexit0, author523 backend/68.88s and251 frontend/~648ms,
quality gates pass except521.99kB main chunk. Source is frozen pending this rework;
Codex has not run independent gates. Your stdout report's middle was truncated by
the controller output limit; no forbidden artifact recovery is allowed. Return a
complete, concise final report at the end of this run with current exact gate facts.

Your JavaScript `$` rebuttal is ACCEPTED: Codex checked ECMAScript CompileAssertion,
non-multiline `$` requires the actual input end. Do not add redundant regex changes
or claim that suspicion as a fixed defect. String-coercion and strict timestamp
findings were separate valid fixes. Keep both current protections.

Claude remains sole product/test/runner/feature-doc author. All prior role/source/
native-action/credit/tool denials and approved broad boundary apply. No new human
approval gate, no .runtime access, no protected test_config.py, no live/native/host/
database/browser/server/fixture call or package install. Preserve older staged work.

## 1. Close the remaining storage boundary gaps with behavioral proof

Current claim() confirms before CAS but awaits UPDATE and _owned(), then exits the
transaction WITHOUT a final confirm before commit. Authority can end during those
awaits and still consume the preview. Add the current-authority check after the
last awaited SQL and immediately before commit. Preserve the pre-commit private
receipt and post-commit best-effort settlement semantics; don't return consent to
preview after a committed claim. Recheck wall/monotonic lifetime before commit too
so a blocked reservation cannot extend consent or manufacture a fresh claim time.

record_intent() rechecks after lock_admission but after its awaited UPDATE it only
confirms authority; it does not recheck monotonic/wall claim lifetime before commit.
A delayed UPDATE can outlive the claim and still commit intent. Recheck immediately
before commit; no native bytes if claim expired. Keep final send_fence and post-
response authority checks, all existing deadlines and receipt-based uncertainty.

The new test_claim_and_intent_recheck_authority_and_lifetime_after_their_storage_waits
changes behavior on the third confirm() call and advances time on the second call.
This mirrors the implementation's call count; it is NOT a held-storage behavioral
proof. Replace it with deterministic actual awaited boundaries around real isolated
SQLite work (or a minimal delegating wrapper), revoke grant/session/config during
the storage wait and verify rollback/state/no-send; separately let the UPDATE wait
outlive the monotonic claim. Cover the post-CAS/pre-commit gap, not just the initial
admission lock. Avoid sleeps, call-count assertions or a generic fake storage engine.
For this small rework, run the regression before fixing when practical and record
the actual failure; do not claim RED proof that was not run.

## 2. Close the options/preview race

load() publishes changed options and clears a present preview, but does not abort/
invalidate an already pending preview. The panel's preview button/target controls
also remain enabled during snapshot.loading. A history/options refresh can be in
flight, a preview starts with the old options, changed options arrive, then the late
old preview restores actionable consent. This remains after the original finding1.

Choose the smallest robust solution: serialize new preview/apply with options loading
and invalidate/drop pending preview work when options change, or an equivalently
bounded scope-generation fence. Keep saved-URL status reads and coalesced context
hydration working; never abort a sent apply as if cancellation proved no effect.
Drop consent synchronously on retarget/config change, preserve history and honest
unknown apply state. Add a deferred-promise controller regression for changed options
arriving before an old pending preview resolves, verify no apply request follows.
Review the JSX disabled/wiring as part of the fix. No mounted browser launch.

## 3. Safe trace recovery guidance

The reported remaining generic retry hint is in scope to fix now. RequestRecorder
_close currently chooses LOG_DEBUG_RECOVERY for fixed logging edits, otherwise
GUIDANCE[error_class][1]. The fixed Data Store POST failure steps can therefore tell
the operator a read-only request can be retried. These are governed actions whose
effects/completion can be unknown. Give both exact fixed Data Store POST templates
a safe fixed saved-status/no-replay recovery hint. Keep existing read/token exchange/
logging guidance unchanged; no broad user-supplied write classifier. Existing
catalog has the operation/template constants, reuse that pattern. Include meaningful
actual-route trace assertion for timeout/error/no retry and a preserved ordinary-read
hint, using existing synthetic fixtures. Do not weaken trace privacy or storage.

Minimal additional authorized source: backend/app/operations/traces.py (Codex read
its imports/_close), existing relevant backend/tests/test_traces.py read/reference
and narrowly necessary regression edits only. Catalog and the feature's API tests
are already scoped. Include any modified production file in the bounded runner
quality targets; existing test_traces.py is already in the slice. Explain any old
test edit in the report rather than changing unrelated assertions.

## 4. Avoid the new eager bundle regression

The accepted pre-feature federation checkpoint had a492.49kB main chunk. The new
eager DataValidationPanel import in App.tsx grows it to521.99kB and introduces Vite's
500kB warning. App.tsx already uses lazy/Suspense for LogsPage and UsageHistoryPage.
Use the same small established boundary for the Data Store workflow at its existing
route, with an accessible loading state and preserved session guard. No global
bundler config changes, arbitrary chunk limit increase or dependency install.
Build must show the actual chunk sizes and any remaining warnings. No static tests
that mirror an import string; source review plus build are sufficient here.

## Finish

Existing PhaseB/round1 manifests and exclusions remain; this is a narrow correction,
not additional native capability. Freeze all code/tests/runner before running the
approved bounded backend data-validation slice and frontend test/lint/format/build.
No full backend run now. Update feature docs only where changed behavior needs it;
controller/root status records remain Codex-owned. Do not stage/commit.

Return COMPLETE stdout report under2500 words: actual corrections and alternatives,
meaningful recorded RED/GREEN facts (or explicitly no RED), exact test counts/timings/
warnings/chunk sizes, all changed files including old test effects, privacy/no-live
proof, additive migration policy, exact remaining native/mounted/full-product limits
and explicit source/test/runner freeze for Codex's independent review. Avoid excessive
exploration; no artifact reads to reconstruct the previous report.
