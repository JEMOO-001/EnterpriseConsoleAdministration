# Durable job notice request journal

CURRENT2026-10-25: the hard job-request recording gate below is superseded by
job-request-nonblocking.md. Receipt-lifetime once-only claims and optional
NONBLOCKING1250/owner/12500global original history are implemented/local-green:
361focused backend/454frontend plus formatting/types/build; one retained warning. Existing immutable originals still refuse replay. No archive/
notice capacity reopening is implemented. Earlier proof below remains historical.

Later checkpoint2026-10-24 23:47UTC: ordinary evaluation requests now also have
bounded non-blocking recovery; see alerts-evaluation-request-journal.md. That
separate policy permits evaluation/settlement when tracking is full. This job-notice
hard-cap contract and its exact proof below are preserved. Other families remain pending.

CODEX DIRECT, NO CLAUDE. Implemented/local-green2026-10-24 22:32UTC.
English communication. Independent/mounted/native acceptance remains pending.

## Bounded contract

Only new job-notice apply requests reaching the server with a valid, unexpired
original same-session preview and literal true confirmation are registered.
Under migrated admission and current/final lease, an immutable owned original
proposal/reference/requested_at commits BEFORE the separate atomic notice save.
A later refusal, rollback, process interruption or lost reply cannot erase that
accepted request reference. A journal entry proves a request was recorded, never
that a notice committed or failed to commit.

Original preview IDs are unique. Repeated apply of a journalled ID refuses before
re-entering the notice save, including after receipt cleanup/restart. The existing
notice transaction retains every source/config/window/clock/lease check and its
atomic notice+receipt rollback. Cancellation shields/drains both stages.
No registration or restoration authorizes a new save or restores consent.

Owner-only GET /api/alerts/job-notices/attempts?start=0 and /attempts/{id}
read storage only. Explicit20-position pages inspect at most21 journal rows and
at most20 fixed owned outcome lookups. New insertions can move offset positions.
Only a valid owned durable notice matching the entire original proposal and
request-time chronology establishes a confirmed saved outcome.
Missing/unlinked/corrupt outcomes stay Unknown. Corrupt original rows are withheld
with a limited page, which may be empty with a next position.
Unknown is not failed/not-committed/healthy. Missing journal proves nothing about
an older/unreachable/rejected request. Older0019 saves are not guessed/backfilled.
Reads never fetch source jobs/native data, extend activity, poll or externally send.

100 immutable requests/owner across kinds,10000global, with no TTL/delete/reset.
A registration capacity refusal precedes the notice save and preserves existing
recovery. Failed requests may reach this cap before the separate100notice cap.
No new preview/receipt family is created: prior<=253000 shared ticket duties remain,
plus<=10000 permanent journal rows. Ordinary health evaluations, maintenance,
archives, incidents and job maintenance are NOT journalled by this slice.
Dismissal/archive/capacity reopening is not implemented.

The existing lazy Alerts route has manual request history/exact inspection and
restoration for status checking. Restoration sends no fetch or POST itself.
Unknown restoration locks the current view with consumed consent; exact positive
recovery alone resolves it. A known applied state cannot regress or another
request replace a current unknown reference. Before/after account binding,
fixed safe errors, disposal/late reply withholding and shared401 handling remain.
No automatic read/cross-account restore, global blocking or persistent client
consent store is claimed.

## Schema and exact manifest

0020_job_notice_attempts adds one table/owner-time index without source/receipt FK.
It preserves physical0019 notice payloads and owner+job uniqueness. Existing0019
preflight was only extracted to refuse_duties(bind), preserving all checks;
0020 invokes it before any DDL and also refuses journal duty loss. Offline
downgrade refuses before bind. No old payload mutation/backfill or schema reset.

New:
backend/app/alerts/job_attempt_models.py, job_attempt_store.py, job_attempts.py;
backend/migrations/versions/0020_job_notice_attempts.py;
backend/tests/test_job_notice_attempts.py;
frontend/src/api/job-attempts.ts;
frontend/src/features/alerts/JobNoticeAttempts.tsx;
frontend/tests/job-notice-attempts.test.ts.
Changed:
backend/app/alerts/job_notices.py; backend/app/api/job_notices.py;
backend/app/storage/schema.py; scripts/backend.py;
backend/migrations/versions/0019_job_failure_notices.py;
seven current-head19->20 expectations in test_saved_health_alerts.py,
test_alert_archives.py, test_alert_maintenance.py, test_incidents.py,
test_alert_recovery.py and test_job_notices.py. All other old assertions and
actual0019 offline migration imports remain.
Frontend job-notices.ts, job-notices-controller.ts, JobNotices.tsx and
JobNoticePreview.tsx; docs this contract, continuation/roadmap/status/security,
DESIGN, alerts-job-failure-plan.md and job-notice-implementation.md dated links. No CSS/dependencies/configuration/build threshold changes.

Only necessary related job-notice/ticket/operation/storage/auth/controller source
and approved synthetic helpers/guidance were read. No protected test_config.py
source, outside-workspace skill/source, ignored/runtime/customer/real credential
or browser/session data. No Claude/subagent dispatch or denied commit retry.

## Actual verification

Formatterca6ead exit0 then owned51892/e30480/5ee336 TERMINAL0:
239backend/123.51s/Ruff50. Added three meaningful concurrent/cancellation/
corrupt-outcome cases. Formatter6545f0 exit0; FINALowned99671/8e0118/185cad
TERMINAL0:242backend/124.59s/Ruff50. Both runs were green; no old-production
red claim. These are overlapping slices and must never be summed.

Actual synthetic queued failures, ASGI, real SessionStore and migrated isolated
SQLite prove exact positive outcome correlation, same-owner new-sign-in recovery,
foreign-owner refusal, no source/native read on recovery, final save rollback
retaining an Unknown request through cleanup, final registration lease rollback,
duplicate interrupted-request refusal and concurrent same-ID one-request/one-notice.
Cancellation during registration drains both stages into an exact committed result;
the existing cancellation-during-notice test also passes. Corrupt positive correlation
preserves the original request but withholds the commit, with no raw body exposure.
Empty limited pages/strict positions and delayed read revoked by real sign-out pass.
Owner/global cap tests seed99/9999 count rows after one actual accepted request;
they are not100/10000 public request lifecycles. Physical0019 notice payload and
unique constraint preservation plus old/new before-first-DDL/offline refusal pass.

Frontend formatterafbf98 exit0. FINALNode dbedc1 TERMINAL0:
407/1843.0996ms; lintb7226c/formatb893a4/types-build7e4c16 exit0.
main497.04kB/lazyAlerts101.48kB/reverse28.79kB/no warning.
New contract/controller/actual GET cases cover strict original/outcome/time/page
binding, extra-field privacy, unknown restoration without replay, no 404 unlock,
known outcome non-regression, explicit picker/disposal, safe401 errors and final
account verification. No old frontend test changed.
Complete changed/new production, migration, runner, test and old-test diffs
self-reviewed; this is not independent acceptance.

Node does not mount React checkbox/forms/focus/keyboard/StrictMode/responsiveness.
No browser/server launch, native/live connection or mutation, external send,
optional PostgreSQL concurrency, consolidated/security/full-product/deployment
acceptance. Unchanged491reference/89.22s is retained without a settled rerun.

## Remaining work

Durable request tracking for ordinary evaluations/archive/maintenance/incidents and
job-maintenance actions remains unfinished. Current job-request recovery is manual;
no automatic cross-reload global gate, journal dismissal or archive/reopening.
Additional alert sources/rules/dependency dedupe/scheduling/synthetic notification
adapters and wider roadmap6–13 remain. RelatedItems11.4 wire is still unresolved
DESIGN ONLY; do not guess it or wait on live setup to build independent local work.
