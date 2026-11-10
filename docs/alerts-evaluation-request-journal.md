# Evaluation request recovery without blocking settlement

CODEX DIRECT, NO CLAUDE. Implemented/local-green2026-10-24 23:57UTC.
English communication. Independent/mounted/native acceptance remains pending.
Only ordinary public-endpoint evaluation applies are added; other families are
unchanged. Earlier job-notice hard-cap tracking remains a separate contract.

## Capacity, replay and authority

Positive evaluation duties are bounded by111000 global rows (1000heads *101recent
plus10000archived) and2202 per actor (2probes *(101recent+1000archived)).
Permanent request bounds are2500/owner and125000global, with finite failed-request
space above those positive obligations. This is bounded history, NOT a guarantee
that every request will be permanently journalled.

A full journal NEVER adds a gate to evaluation,101st health settlement or ordinary
archive reopening. The UI and confirmation disclose that tracking may be full,
save/recovery remain available without another journal entry, and a missing record
proves nothing. Storage/authority/source/cap failures still refuse honestly.

Before the separate existing evaluation transaction, every valid same-session
literal-confirm preview is consumed once under migrated admission/current-final
lease/time checks. One evaluation_request_claims row references its preview with
ON DELETE CASCADE and a private hash of the entire original proposal.
Claims are bounded by existing evaluation receipts/live pending previews
(<=112000 conservatively), with no new ticket family; shared cleanup removes them
with their receipts. A repeat cannot re-enter evaluation while its preview exists;
after cleanup the missing original ticket prevents reuse. No automatic replay.

While permanent capacity is available, that same registration transaction also
saves an immutable owned original proposal/time in evaluation_requests. No FK
points to jobs/traces/previews/events. It survives later evaluation rollback,
receipt/source cleanup, archive and new sign-in. A recorded request is not proof
of commit/noncommit. Original ticket identity/time/state and the private claim
remain bound before save; existing source/revision/cap/maintenance/lease fences
hold. Final save now also refuses expiry, backward clock or a changed maintenance
suppression boundary before commit, rolling back event/head/receipt but retaining
the separately recorded request.

## Read and restore

Storage-only GET /api/alerts/requests?start=0 and /requests/{id}; explicit aligned
20-position pages inspect <=21 request rows and <=20 fixed owned outcome lookups.
Offset positions can move with new requests. Exact current owner scope and final
lease are required; reads do not extend activity or query source/native systems.

Only a complete matching durable original preview/event and valid request-time
chronology establish a confirmed save. A corrupt positive link preserves a valid
original request but leaves its outcome Unknown/limited; malformed originals are
withheld, including honest empty-with-next pages. Older/unreachable/at-cap requests
may have no entry. There is no legacy backfill, failed-commit inference or delivery/
health/cause claim.

The existing lazy Alerts route has a separate manual picker/controller and exact
inspection. Restoring a reference performs no fetch, POST or consent restoration.
Unknown becomes the current locked evaluation; exact positive evidence can resolve
it, and known applied state cannot regress. Another current action cannot be
replaced. A matching locally dismissed reference moves back into the current
action; other unresolved references are retained. Existing explicit unknown
dismissal still requires its own fresh bound read witness/literal acknowledgement.
No automatic global gate after reload is claimed; new picker reads are manual.
Existing parent alert-status activation behavior is unchanged.

## Schema and manifest

0021 adds evaluation_request_claims and evaluation_requests with one owner/time
index, without changing old table columns/payloads. Claims use a receipt FK;
permanent requests do not. Unchanged0020 preflight was extracted to
refuse_duties(bind), invoked before0021 first DDL, followed by new claim/request
duty refusal. Offline downgrade refuses before bind. No TTL/delete/reset/archive
for permanent request history, and no applied-duty loss or guessed backfill.

New backend:
app/alerts/evaluation_request_models.py, evaluation_request_store.py,
evaluation_requests.py; migrations/versions/0021_evaluation_requests.py;
tests/test_evaluation_requests.py.
Changed backend:
app/alerts/service.py, app/api/alerts.py, app/storage/schema.py;
migrations/versions/0020_job_notice_attempts.py; scripts/backend.py.
Seven current-head20->21 expectations in test_saved_health_alerts.py,
test_alert_archives.py, test_alert_maintenance.py, test_alert_recovery.py,
test_incidents.py and test_job_notices.py only. All other old assertions and
actual0020 offline test imports remain.
New frontend:
src/api/evaluation-requests.ts;
features/alerts/EvaluationRequests.tsx and evaluation-requests-controller.ts;
tests/evaluation-requests.test.ts.
Changed frontend:
api/alert-records.ts, alerts-controller.ts, AlertsPage.tsx, AlertPreview.tsx.
Docs: this record, continuation/roadmap/status/security, DESIGN and the dated
job-notice-attempt-journal.md follow-up link.
No dependency/CSS/assets/configuration/build-threshold changes.

Only necessary approved project source, synthetic helpers and guidance were used.
No protected test_config.py source, excluded runtime/secret/browser/session data,
outside skills/source, Claude/subagent dispatch or denied commit retry.

## Actual proof and corrections

Formattera7b77b exit0; first owned49112/1cd4dc/597a2c TERMINAL0:
253backend/146.10s/Ruff55. Added actual fresh same-ID concurrency, source pruning
and final maintenance-start boundary coverage. Formatter4842f6 exit0.
FINALowned44370/25db98/fb2f8b TERMINAL0:255backend/147.87s/Ruff55.
No whole-feature or final-boundary old-production red claim.

New evaluation cases use production health serialization and synthetic seeded
terminal jobs through ASGI/migrated isolated SQLite; they are not live or newly
queued collector runs. Actual100 public evaluations fill an active policy.
At full owner AND global journal capacity, its101st healthy settlement succeeds,
cannot replay, preserves all earlier100 SQL events, and has its ordinary durable
positive outcome even with no request entry. Governed archive then reopens capacity
and a later new opening still succeeds.2400/124900 rows used to reach the request
caps are direct count fixtures, not2500/125000 public request lifecycles.

Other cases prove source/receipt cleanup and FK claim cascade, new sign-in/
foreign owner isolation, final expiry/maintenance boundary rollback retaining
Unknown requests, final registration lease/time rollback, cancellation during
registration draining both stages, fresh same-ID one-claim/one-save, corrupt
positive link privacy/limited state, delayed read revoked by real sign-out and
empty bounded pages. Physical0020 job-request payload/index preservation and
old/new before-first-DDL/offline refusal pass. Existing synthetic CSRF/strict
confirmation, settlement/reserve/maintenance/archive/incident duties pass unchanged.

Initial frontend4af856 exit1 reported407pass/one new module failure before its
seven test cases loaded; build0f7a22 rejected two TypeScript parameter properties
(TS1294/erasableSyntaxOnly). Replaced that new constructor with the existing
explicit-field assignment pattern; no test assertion weakened.
Formatter8d5001 exit0; intermediatef30a75:414/1981.5476ms and quality/build passed.
Review added a privacy case: actual329a69 TERMINAL1:415/414pass/1fail/
1795.2702ms retained an untrusted account-change error suffix. Replaced text-prefix
classification with a private local context-change error type/fixed messages.
The new test additionally requires generic unavailable classification for upstream
prefixes; that later assertion has final-green proof only. No old assertion changed.
Formatter323aa6 exit0; FINAL6326ad TERMINAL0:415/1911.6569ms.
Lintc1e2b7/format863ace/types-build603765 exit0; main497.04kB/
lazyAlerts109.48kB/reverse28.79kB/no warning. New contract/controller/actual GET
cases cover full original/evidence/time/outcome/page binding, extra-field
privacy, restoration without replay/consent, non-regression, local duty movement,
account disposal, final context changes, safe503/401 and aborted late401.
No old frontend test changed. Node does NOT mount checkbox/forms/focus/keyboard/
StrictMode/responsive UI. Full changed/new production/migration/runner/tests and
old-test diffs self-reviewed; self-review is not independent acceptance.

Overlapping255/253/242 and415/414/407 slices must never be summed. Unchanged491
reference/89.22s proof is retained without a settled rerun. No browser/server
launch, live/native connection or mutation, external send, optional PostgreSQL
concurrency or consolidated/security/full-product/deployment acceptance.

## Remaining work

Maintenance/job-maintenance, archive and incident request journals remain
unfinished; their settlement/cancel/close obligations must stay available at any
tracking cap. Journal dismissal/archive/reopening and complete historical coverage
are not supplied by this bounded increment. Further alert rules/sources/dependency
dedupe/scheduling/synthetic adapters and broader roadmap6–13 remain incomplete.
Missing live setup does not block independent local implementation.
