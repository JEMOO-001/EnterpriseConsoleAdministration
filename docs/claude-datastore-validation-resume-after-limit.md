# Resume Data Store validation after the ordinary Claude session reset

LATEST HUMAN OVERRIDE2026-10-21: Codex is now explicitly authorized to finish this
technical scope directly while Claude is limited. Exclusive-author/wait clauses
below are historical and superseded for the Codex fallback. Normally Claude writes
and Codex reviews when available; never run competing writers or bypass usage,
source/privacy/live-action/tool restrictions. Follow current continuation notes.

WAIT for ordinary signed-in account availability. Owned6088 ended TERMINALexit1 at
the Claude session limit, final text only: reset12am Africa/Cairo, observed2026-10-21
20:33 local. Do not run another dispatch before reported midnight2026-10-22. Never
use paid/API/reset/extra credits, account changes, model substitution or any bypass.
After ordinary availability, resume SAME786bac44-25b6-4398-8294-41c952802e31, exact
Opus5.5 High, normal scoped writer. No new source/progression approval within the
approved remaining-work boundary. Claude implements; Codex only reviews/validates.

## Current saved state

Initial implementation51304 hit its turn cap without report. Round146198 completed
and reported523 backend/68.88s,251 frontend/~648ms, Ruff/22-file format/lint/Prettier/
types/build, with main521.99kB warning. That is prior AUTHOR proof, not independent
or proof of the current partial tree. Its middle stdout was truncated by the
controller output budget; do not inspect .runtime to reconstruct it.

Round26088 partially changed store pre-commit guards, replaced the brittle confirm-
call-count test with real-SQL-UPDATE callback regressions, and added fixed Data Store
trace recovery guidance. It has NO completed report or confirmed new gate results.
Frontend options/preview race and eager bundle fix remain visibly unfinished.
Resume the exact round2 brief; verify existing partial corrections, don't restart
design, duplicate settled work, or assume all round2 tasks/tests/docs are finished.

## Finish these required corrections

1. Complete all four items in claude-datastore-validation-review-round-2.md. Preserve
the final current-authority and wall/monotonic checks immediately before commit,
receipt-based best-effort settlement, meaningful rollback/no-send tests, safe exact
native-POST trace hints, coalesced status hydration and single-use consent. Finish
the pending-options/old-preview race and small existing-pattern lazy/Suspense panel
boundary. No generic lock/shell framework or bundler warning-threshold increase.

2. Fix the newly confirmed transport timeout mismatch. main.py's AsyncClient uses
configuration.probe_timeout_seconds(default8, allowed1–30). InventoryClient._transfer
wraps the two validation POSTs with asyncio60s, but stream() has no per-request
timeout override; a real HTTPX response still inherits the shorter probe timeout.
MockTransport does not enforce that default, so existing delay tests missed it.
Provide the fixed request-local60s HTTPX timeout ONLY for the two fixed validation
POSTs, with the existing whole60s async gate/intent/body deadline. Preserve ordinary
reads, exchanges and logging timeouts/defaults, TLS/cookie/redirect/gate/response caps.
Do not mutate the shared client or expose a generic browser timeout/URL option.
Add a synthetic HTTPX request-extension assertion with a deliberately shorter shared
client timeout: both fixed POST requests carry60s transport phases; a later ordinary
read/exchange retains its original client defaults. Keep real elapsed-deadline tests
and no native/network/server contact. Record actual RED proof before the small fix
where practical; no invented failing-run claim.

3. Correct timing/dispatch wording narrowly. describeOutcome timeout currently says
the Console stopped waiting after60s, although a shorter inherited HTTPX timeout,
connect/read timeout or outer route cancellation can stop it earlier. Use honest
generic timeout wording; show measured duration only when actually recorded. The
observing label says waiting for Server response even though intent alone does not
prove request bytes left. Describe saved intent with no outcome yet, not assumed
dispatch. Preview/no-intent wording should describe a validation request, not imply
that native authority reads/token exchanges never occurred. Avoid implementation
details in the main flow; keep exact limits/acceptance caveats in feature docs.

4. Reconcile feature/setup/security docs with final implementation. Native observation
time remains distinct from storage time; labels are immutable,0012 additive nullable
labels never backfills today's config. Describe60s validation bound versus existing
inventory12s async bound and preserved transport defaults accurately, not "all Console
requests always12s". Graph/Object fixtures remain representative common-shape inputs,
not native acceptance. All five Windows kinds, owner-private saved reads and honest
native/mounted limitations persist. No unrelated docs rewriting.

## Source and execution boundary

All earlier Data Store PhaseB/round1/round2 manifests remain in force, including exact
new data_validation_* source/tests, composition/config/shared inventory client,
operations/catalog.py and traces.py,0011/0012 migrations/schema/runner, frontend
API/controller/hook/panel/preview/status/labels/tests/App/styles, placeholder-only
.env.example section, RUN-DEV.md and feature/security append. main.py/config.py are
already authorized task-necessary source; preserve current common client setup.
Read only necessary relevant parts. No broad upload, protected test_config.py,
real env/secrets/native/customer data, .runtime/.git internals/installed packages,
runtime databases/logs, profiles/auth/browser/session data or outside-workspace source.

Do not edit controller files: completion-goal.md, continuation.md, roadmap.md,
implementation-status.md, data-store-validation-review.md, checkpoint or claude-*
briefs. No live/native/Portal/Server/SQL/Windows/registry contact or mutation,
deployment, notification, browser/server/fixture launch, package install, commit,
staging, nested external agent or command/artifact-denial retry/bypass. Preserve ALL
older staged checkpoints. All current feature changes are saved as UNFINISHED.

## Freeze, bounded gates and complete stdout handoff

Review the whole partial task, including existing-test effects, finish scoped
regressions and freeze source/tests/runner. Run approved fixed runner only:
`python scripts/backend.py check --slice data-validation`, frontend npm test/lint/
format:check/build. Include new modified production files in quality targets; no
full backend suite now. Do not claim independent verification. No artifact reads
to obtain prior results. Don't stage or commit.

Return a COMPLETE concise stdout report before turn cap (under2500 words), including
all changes/rebuttals, actual RED/GREEN or explicit no RED, exact counts/timings/
warnings/chunk sizes, changed paths and old-test effects, additive migration policy,
privacy/no-live proof and exact native/mounted/full-product limitations. State code/
tests/runner frozen for Codex's independent diff/test review and bounded verification.
IIS pool design is only a later prepared task, not part of this implementation.
