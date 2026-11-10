# Bounded private alert archive — CODEX direct implementation

CURRENT2026-10-24 15:25UTC: private incidents are now implemented in
private-incidents.md. Current combined shared ticket duties bound is<=243000
including incidents; the earlier142000 (and122000) derivations below describe
their historical component scopes.0017 preserves these earlier duties and refuses
their downgrade before its first DDL. Latest combined195backend/104.58s/Ruff28,
372frontend/1866.4037ms/quality/build; native/mounted/independent acceptance pending.

CURRENT2026-10-24 14:35UTC: maintenance is now integrated in alerts-maintenance.md.
Archive witnesses include the private configuration state, so maintenance edits
invalidate old archive previews without altering event payloads. Combined shared
ticket duties now bound at<=142000 including maintenance; the<=122000 derivation
below is the earlier evaluation/archive-only component, not current total tickets.
0016 additionally refuses older active/archive duties before its first downgrade
DDL, preserving the guarded chain. Final combined180backend/97.75s/Ruff21 and
365frontend/1885.6238ms/quality/build; no independent/native/mounted acceptance.
Original archive proof/history below remains preserved.

CURRENT2026-10-24 13:06UTC: implemented and locally verified under the human
NO CLAUDE instruction. Independent acceptance remains pending; no Claude was
launched. The older design below is historical where superseded by this record.

The operator explicitly previews older evaluations, reviews the exact selected
IDs/counts and confirms once. Apply moves membership to archived history without
rewriting any evaluation payload. It atomically adds an owned archive audit,
increments the monotonic policy revision and saves the original ticket result.
The active opening and latest processed evaluation stay in recent history;
head active evidence, last evaluation and dedup high-water stay unchanged.
Archiving neither recovers an alert nor establishes backup or external delivery.

Bounds:100 recent ordinary evaluations plus one existing-active recovery reserve;
at most100 moved per batch,1000 archived evaluations per policy,10000 globally.
At full archive capacity, the active alert can still use the dedicated101st
recent recovery event. No automatic deletion, unarchive, counter/revision reset
or unbounded retention. Revisions are separate from retained counts and use the
signed SQL Integer bound2,147,483,647; the last evaluation revision is reserved
for existing recovery. Archive refuses before consuming that revision. Recent
history uses20-row pages/start<=200; archived history uses20/start<=2000,
bound to an explicit recent/archived selector and exact owner.

The two-minute half-open preview is private and same-session. It binds exact
policy/revision/counts/protected IDs and a private selected-payload witness.
Both operations hold shared admission and recheck capacity, state, selection,
clock and current/final session authority. New evaluation/archive races admit one
revision transition. Current time cannot precede either last evaluation or last
archive audit, including when a new preview is requested after clock rollback.
Archive tickets and evaluation tickets cannot substitute for one another.
POSTs use existing strict origin/CSRF/closed body/literaltrue controls.

A lost reply stays unknown: no automatic POST replay, no404 noncommit inference,
no restored consent. Explicit same-session receipt or exact owned durable archive
record can resolve a matching commit. Result must bind original ID, policy,
revision+1, selected IDs/order, moved/after counts and original time window.
Nonterminal/expired/mismatched replies preserve uncertainty. The durable record
survives preview cleanup and is readable by the same owner in a new session.
The current UI only inspects the reference already held in its page; persistence,
a cross-session reference picker and durable reconciliation of unresolved actions
remain unfinished. Account teardown aborts/clears private state and withholds late
replies; a new status read invalidates unused archive consent.

Migration0015 adds nullable event archive membership, ticket kind defaulting to
evaluation, and an owned archive audit table/index. It preserves0014 heads,
event payloads and pending/applied ticket fields, plus the earlier0013 reverse
index. Downgrade refuses before DDL for active alerts, any archive audit or
membership, or archive ticket; offline downgrade refuses. Empty downgrade and
fresh SQLite metadata equality are exercised by the fixed storage slice.
No live migration or optional PostgreSQL runtime acceptance was performed.

The actual1000-event lifecycle exposed a former1000-total-ticket admission
limit stranding future previews despite completed receipts. Admission now caps
1000 PENDING tickets globally and8 per owner; existing expired-unused cleanup
and at-least-one-day applied receipt retention stay unchanged. Applied receipts
remain bounded by domain duties: <=1000 heads *101 recent events +10000 archived
events =111000 evaluation receipts; <=10000 nonempty immutable archive batches,
plus1000 pending => <=122000 tickets before existing expiry cleanup. This is an
explicit storage-bound change, not a claim of1000 total rows or a reason to
discard receipts. No active duties/events/audit are pruned to admit work.

Concrete EDIT manifest: backend/app/alerts/{models,service,store}.py and NEW
archive.py/archive_models.py/archive_store.py; backend/app/api/alerts.py;
storage/schema.py; NEW migrations/versions/0015_alert_archive.py;
tests/test_saved_health_alerts.py and NEW test_alert_archives.py; scripts/backend.py
only fixed alerts targets/patterns. Frontend api/alerts.ts and NEW
alert-archive-contract.ts; features/alerts/AlertsPage.tsx/AlertHistory.tsx/
alerts-controller.ts and NEW AlertArchivePreview.tsx; tests/alerts.test.ts and
NEW alert-archives.test.ts; DESIGN/feature/security/roadmap/controller records.
READ only actual transaction/admission/auth/session/runtime and synthetic helpers
within the approved source manifest. No protected test_config.py SOURCE, real
env/secrets/runtime/customer/DB/log/browser/session/profile/auth data, ignored/
outside/unrelated source, runtime artifact recovery or external/nested transfer.

Actual development proof: first archive gate52170 terminal0:156/50.14s.
New real lifecycle36463 terminal1:1failed/157passed/75.97s at PREVIEW_CAPACITY;
pending-only correction then69581 terminal0:159/79.16s. A failed-format and
missing test import stopped lint before behavior tests; not regression proof.
New rollback cases32657 terminal1:2failed/159passed/79.33s showed a fresh
evaluation accepted after archive-time rollback and an archive mislabeled
capacity; last-archive guards corrected these. These are actual counterexamples
in the developing new feature, not an old-tree red claim for the entire archive.
One later tool result was unavailable after context truncation; no proof or
artifact recovery is claimed from it. A new owned final gate was run.

Pre-final owned74597 terminal0/chunk6dc732:162backend/87.98s/Ruff16.
Final source review added the missing explicit durable recovery proof after
receipt cleanup and same-owner new session. Formatterb9fba9 passed before FINAL
owned48633 terminal0/chunk7b81dc:163backend/84.39s/Ruff16 and format clear.
The new actual route case advances beyond a day, signs in again, invokes an
explicit new preview to clean old receipts, obtains the exact immutable archive
audit result despite old receipt404, refuses another owner's read and leaves all
event payloads/audit unchanged. This added case has final-green proof only.
Actual ASGI fills100 evaluations, preserves all immutable payloads/receipts,
protects active/latest, races apply/evaluation, refuses old anchor replay, reopens
capacity and walks1000 archived evaluations plus active recovery. Separate10000
global-cap and1000 pending-cap fixtures are direct synthetic count boundaries,
not10000/1000 public action lifecycles. Real SessionStore expiry after SQL save
rolls back membership/head/audit/receipt; cancellation drains and a matching
receipt/record confirms commit without resend. Migration old columns compare
exactly before/after. Prior reverse467/82.52s retained, no settled rerun; slices
overlap and must never be summed.

FINAL frontend07f72b terminal0:357/1752.2131ms; lintd644ec,
format960964, types/buildedaa19 clear; main497.04kB/lazyAlerts26.99kB/
reverse28.12kB, no warning. Formatter5449c1 completed before checks.
Closed archive DTO projection, exact reply binding, no replay, count/revision
separation, history selection, account/request disposal and late reply withholding
are exercised. Node does NOT mount JSX or prove checkbox/focus/keyboard/StrictMode/
responsive behavior. Only two old assertions intentionally change: current
migration head0014->0015 and invalid client revision101->MAX, because revision
is no longer the retained-history count. All other old assertions retained;
complete production/new-file/old-test diffs reviewed by CODEX, not independently.

Step9 remains PARTIAL: maintenance, incidents/notes/timeline, broader rule sources,
scheduling, synthetic notification adapters, dependency-aware dedup and durable
unknown reconciliation/full ordinary-alert DTO parsing remain unfinished. No
independent, mounted, native, consolidated, full-product or deployment acceptance.

## Historical preimplementation design (superseded above)


CODEX direct under the2026-10-24 human NO CLAUDE instruction. Reserved recovery
is implemented/local-green in alerts-settlement-reserve.md; this document adds
NO archive code, migration, API, UI, proof or acceptance. Continue without another
source/progression question inside the approved boundary.

Chosen candidate: preserve every immutable evaluation payload in alert_events,
mark selected rows with an archive ID instead of deleting them, and keep an
owned immutable archive audit batch. Separate ordinary retained-event count
from monotonic policy revision; archive increments revision, never resets it.
Retain active opening and latest processed event/evidence in current history,
preserve head.last_evaluation/dedup high-water and ticket result payloads exactly.
Archived evidence remains directly readable through bounded owned history;
archive does not establish health recovery or successful external delivery.
Do not infer a backup/export was saved.

Bounds proposed for source/test challenge:100 recent ordinary evaluations plus
one existing-obligation recovery reserve;100 archived rows/batch,1000 archived
events/policy and10000 globally. Each nonempty batch consumes archive capacity.
No archive auto-prune/delete/retention expansion. At archive capacity ordinary
new evaluations refuse while active recovery still has its dedicated extra
retained slot. Policy revision must be independent of these counts, bounded
within signed SQL Integer/JavaScript exact range; counts queried/maintained only
under existing shared admission. No revision reset or old-anchor re-evaluation.

A two-minute same-session/private archive preview selects exact eligible oldest
IDs, current policy revision/counts/protected active/latest IDs and a private
selection witness. Apply accepts only preview ID+literaltrue, holds admission,
recomputes exact candidate/witness/capacity/current-final lease and atomically
marks those rows, records archive audit, advances revision and writes receipt.
Concurrent evaluation/archive or repeated apply allows one transition; stale
tickets refuse. Reuse existing shielded short transaction/receipt semantics.
A lost reply can accompany commit: explicit receipt/read only, never automatic
resend,404 noncommit inference or relaxed unknown lock. Backend retains receipts
under existing bounded lifetime rules without deleting archived evaluation data.

Minimal intended EDIT: backend/app/alerts/models.py/service.py/store.py plus one
cohesive archive service/repository if responsibility requires; api/alerts.py;
storage/schema.py and NEW backend/migrations/versions/0015_alert_archive.py;
scripts/backend.py only fixed alerts target/test manifest. Prefer nullable
archive_id on events, kind discriminator default evaluation on existing preview
rows and one owned archive audit table; existing evaluation routes must exclude
archive tickets and vice versa. Migration must preserve0014 heads/events/tickets
and earlier reverse index; refuse downgrade when it would forget archive state.
READ only actual transaction/admission/auth/session/runtime composition needed.
No live migration, database cleanup or optionalPostgreSQL acceptance assumption.

Frontend: api/alerts.ts types/fixed routes and actual DTO bounds, existing small
alerts components/controller, a small archive preview/record component if needed,
tests/alerts.test.ts, DESIGN. Expose retained/archive counts; preview availability
uses counts rather than monotonic revision. Separate recent/archived history
pages with explicit view binding. Archive checkbox consumes consent once; shared
busy/preview/unknown guards prevent competing controls; account/abort/replacement
drops private state. Matching receipt/result remains mandatory. No mounted proof
from Node. Implement real API AND UI workflow before claiming archive completion.

Synthetic proof required: actual filled history and preserved payloads, active/
latest/dedup/pending-receipt retention, no reopen of archived historical anchor,
recovery with recent/global archive full, exact owner/Portal/session/CSRF/body/
closed selector boundaries, pre/post migration preservation and downgrade refusal,
preview expiry/clock rollback/selection drift, archive/evaluate races, final lease
rollback, cancellation/lost response receipt and no native calls. Verify full
old-test diffs; intentional changed version/cap assertions must be documented.
No protected backend/tests/test_config.py SOURCE; no real env/secrets/runtime/
customer/DB/log/browser/session/profile/auth data, ignored/outside/unrelated source,
external plugin skill read retry, artifact recovery, nested transfer, native/
browser/server/fixture launch or notifications. Maintenance/incidents remain
subsequent unfinished local capabilities; no independent/product claim.
