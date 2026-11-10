# Implement private resumable item-ID reverse references

Resume SAME design sessionc3f9a879-22c2-4638-9a7a-bb151c37e4b3, exact Opus5.5 High
through the authorized signed-in first-party ordinary account. Codex reviewed the
complete original63-turn report (owned35142 TERMINAL0) and revised7-turn contract
(owned58939 TERMINAL0). The revised private operator-resumed design is approved
for implementation with the concrete decisions and constraints below. No human
progression/source approval is required inside the approved remaining-work scope.

Claude owns production code, tests, runner and feature docs. Codex guides/reviews/
independently verifies and writes controller records. No competing writer. Do not
commit, stage other checkpoints, erase prior staged changes or edit controller
continuation/completion/roadmap/status/review briefs. Read AGENTS and current
Development/Security/DESIGN instructions before code. OOP cohesive services, thin
routes and small React components; no dependency/package install or new framework.

Minimal source manifest: the task-relevant existing files listed in
claude-reverse-reference-design.md and its challenge; new
backend/app/dependencies/reverse_{models,store,index,lookup}.py (split a module by
actual responsibility if needed, no artificial file count), api/reverse_references.py,
schema metadata and one actual next Alembic revision (currently0012_data_validation_labels
is head), necessary auth/connections + api/dependencies + operations/runtime/catalog
and router wiring; targeted synthetic reverse API/domain/storage tests and existing
content/access/storage/session/trace regressions. Frontend new lazy reverse panel,
API/types/controller/small progress and result components, existing DependenciesPage
mount and private session-cache purge tests. scripts/backend.py scoped slice,
docs/reverse-references.md and necessary DESIGN feature note are feature docs.
No unrelated refactor, settings/env/dependency changes or broad source dump.

Exclusions remain absolute: protected backend/tests/test_config.py; real env,
secrets/credentials/runtime/customer/databases/logs/browser/session/profile/auth/
ignored/outside-workspace data and runtime artifacts. Receive/report via owned
stdout only. No live Portal/Server/DataStore/SQL/Windows/registry/host connection
or mutation, browser/server/fixture startup, deployment/notifications, denied
commands/commits, nested agents/transfers, paid/reset/API/extra credits or account/
model/billing changes. Native behavior is tested only with synthetic HTTP peers
and temporary isolated SQLite. Never recover a report from .runtime artifacts.

Codex decisions on your revised contract:
1. Accept full URL/hash/root/layer matching deferral for this first item-ID index.
   Clearly expose that limitation; it remains roadmap work, not complete impact.
2. Accept10 source candidates per lookup (<=21 native GETs including target),20s.
3. Accept one explicit Start/Continue batch per click as the bounded first workflow.
   No auto-continue, hidden native fetch on mount or endless idle activity refresh.
4. Retain hidden historical candidates privately until rebuild/prune, but disclose
   only a fixed withheld/partial indicator, no hidden ID/title/path/exact totals.
5. States walking/walk_finished/blocked are acceptable; NEVER complete organization
   index. Historical counts do not imply current visibility or exact eligibility.

Implementation contract and remaining corrections:
- Build a genuinely reusable per-actor durable index, not a per-target newest20
  scan. Key all SQL by canonical Portal + EXACT verified Actor key, case-sensitive.
  Store only IDs, closed type/state codes and times/counts: no raw paths/keys, titles,
  subjects, bodies, search text, URLs/digests, tokens or session references.
- Add an explicit Start route (the earlier batch contract needed run_id before a
  run existed). Backend generates run_id/revision; strict empty/start body, never
  accepts identity/cursor/counts. Rebuild/Delete bind current run_id + revision and
  explicit confirmation, CAS and owner scope; no replay/stale destructive action.
- Reuse the existing transactional admission gate pattern (new references gate),
  serialize capacity/head changes and prune/rebuild/delete races across processes
  to the supported database guarantee. <=16 retained operator indexes,20000 sources,
  100000 unique ID edges, <=200 edges/source. Refuse safely at capacity with clear
  next action. Never mark parsed or advance if target edges were silently dropped
  at a cap. Bounds must hold under concurrent starts/batches, not only one process.
- Each explicit batch: <=1 validated created-ascending search page of50 + <=50
  source detail calls (<=101 native GETs),20s, no retry. Factory-owned traversal/
  request gates are shared across requests, including lookup, not route-local.
- Validate raw created-ms candidates privately; PortalItem currently drops created.
  Do not broaden the public ContentPage/ItemDetail merely to smuggle private cursor
  fields. Missing/malformed/decreasing/out-of-range created, duplicate IDs within a
  page, unexpected page shapes or non-forward nextStart block without cursor skip.
  Quote exact CONFIG_TYPES and use only fixed search syntax; search defaults for
  existing browse callers stay unchanged. Native total may cap at10000 and query
  range totals change: do not expose them as whole-index/remaining/omitted counts.
- Revised (created C, same-ms offset O) cursor advances only for a fully processed
  page. Partial completed-source progress may commit atomically with cursor held,
  and the next explicit batch skips sources already stored in this run. Tie order,
  late/hidden/unindexed/migrated/edited items remain unknown coverage. Reaching the
  native retrievable tie limit blocks; do not pretend paging bypasses it. Never
  invent exact missing counts; show fixed uncertainty and the true scan basis/time.
- Source configuration completeness needs structured internal evidence. Do not
  classify extractor truncation by parsing human notes text. Preserve existing
  ReferenceExtractor.extract and ContentService.detail public behavior, metadata
  review and dependency output; a small private typed extraction/detail seam is
  preferable to duplicating the parser or changing every existing caller. Test the
  existing public detail projection remains equivalent.
- Lookup first reads the selected target metadata through the same live client;
  target not visible yields safe404 with no index counts. Then re-read candidate
  source metadata AND configuration. confirmed_now requires a current recognized
  item-ID match; only its freshly extracted <=3 paths may be shown. Parse/data/
  unsupported/limited gaps remain unknown; a parsed absent match is explicitly a
  past candidate not observed now, never no-dependency/non-use/delete-safe proof.
  Decreasing/missing/equal modified times do not establish current reference state.
  Sources with metadata not visible or timed out are withheld entirely, even IDs.
- Check lease inside the atomic transaction before writes and as the last operation
  before commit, plus final response confirmation after any durable trace/storage
  waits. Cancellation/lost response can occur at commit: progress may be saved
  with response withheld. UI must show outcome unknown and Check status, never
  auto-resend. Storage-only status uses Reader/activity=False and makes no native
  call. Start/Continue/rebuild/delete are explicit CSRF/origin-protected operations.
  No persisted credential; restart requires fresh login before resume. Clock rewind
  refuses progress, owner/run/revision drift409 has honest recovery.
- UI is a small lazy "Where is this item used?" panel in Dependencies; browse/select
  existing items, no requirement to type IDs. Mount only reads status. Native lookup
  needs explicit action, one10-row page with current evidence/provenance/freshness,
  missing/partial/withheld/error states and clear next action. Match response target,
  run and context; use strict bounded parsers and existing session-read/mutation
  helpers. Extend actual QueryClient purge/cancellation proof for any new family.
  Main499.79kB has almost no headroom: use a logical lazy route boundary if needed,
  never increase bundle warning limits. No claimed mounted/browser proof.

Focused proof, using only fixed project runners:
- Add reverse-references to scripts/backend.py check/format choices and the exact
  changed-source list; run synthetic reverse domain/API/storage/migration tests,
  actual SessionStore revocation/case-sensitive owner isolation, CSRF/no-store,
  current config edits, malformed/partial/tie paging, caps/CAS/races/retention/
  clock/commit cancellation/no-replay privacy regressions. Preserve test_config.py.
  Include meaningful existing content/dependency/access/auth/storage/shielding/
  trace checks. Do not weaken old assertions or add implementation-mirroring bloat.
- python scripts/backend.py format --slice reverse-references
- python scripts/backend.py check --slice reverse-references
- frontend npm test, npm run lint, npm run format:check, npm run build (types included).
  Existing formatter may be used, but inspect unrelated file changes.
- No full repeated backend suite after each slice; consolidated whole-product
  verification is owed after remaining implementation. Codex independently checks
  frozen source after complete diff/test review and corrections.

Stop at this real bounded capability with honest unimplemented URL/registered/
collector/transitive/rescan/delete-safety/full-validation/matrix/native/mounted
scope. Return COMPLETE owned stdout report before the cap: design decisions,
files changed, preserved existing-test expectations, exact gates/outcomes, privacy/
authority/cancel/coverage semantics and remaining limits. If time/turn/account
limit prevents completion, save exact unfinished state and report it; do not claim
completion, buy/reset credits, silently change models or leave competing jobs.
