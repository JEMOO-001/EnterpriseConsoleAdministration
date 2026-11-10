# Job notice implementation contract

CURRENT2026-10-25: bounded notice archive/reopening is implemented/local-green;
see notice-archive-implementation.md for387backend/465frontend proof and exact
limits.100 RECENT plus1000archived/owner/family, monotonic lifetime<=1100 and
unchanged10000physical/global/family replace the earlier100lifetime/no-archive
boundary below. Original payloads/dedupe/recovery remain. This earlier checkpoint/
design and its proof are retained historically; no independent/native/mounted/
full-product acceptance is inferred.

CURRENT2026-10-25: job-request-nonblocking.md supersedes the original hard
request-recording cap. Receipt-lifetime claims plus optional NONBLOCKING1250/
owner/12500global original history are implemented/local-green; exact proof and
one retained lint-warning limit are in job-request-nonblocking.md.
Notice100/owner/10000global bounds and no archive/reopening remain unchanged.

Subsequent checkpoint2026-10-24 22:32UTC: new accepted job-notice requests now have
a bounded permanent journal and manual restoration; see job-notice-attempt-journal.md.
This does not journal maintenance/other alert families. The earlier0019 implementation
and its exact proof/limits below remain historical evidence.

CODEX DIRECT, NO CLAUDE. Implemented and locally verified2026-10-24 21:56UTC.
English communication. Independent, mounted and native acceptance remain pending.
The existing failed-job evidence reader is retained; this increment adds its
explicit local notice transition and separate job-kind maintenance.

## Established reuse and bounds

One immutable job_failure_notices table has a unique canonical Portal/actor/job
key and original-preview ID. One notice per failed attempt, private in-app entry
only when not suppressed; no component-health state or automatic retry.
Its complete allowlisted original proposal/result survives source job, trace
and short-lived receipt cleanup. No foreign key points to prunable source jobs.

Fixed owner lifetime cap100 across the four kinds and global cap10000 notices.
No deletion/reset/archive in this increment; capacity refuses new notices while
existing outcomes remain readable. Unique job dedupe is checked under the existing
migrated admission gate and again by the database constraint.

The existing maintenance repository/table bounds are reused with distinct <=16-char
keys job_health, job_inventory, job_monitoring, job_metrics for portal_health,
enterprise_inventory, monitoring_collection, metric_collection. Existing public
Portal/Sharing policy keys are unchanged. Both families share1000heads,
10000 schedule creations and <=20000 audit/results global bounds. Each policy
retains100 schedule creations; cancelling an existing unended window stays possible
at capacity. These keys are not added as public endpoint health rules.

Actual alert_previews shared admission/cleanup remains1000 live pending globally,
8 per owner, applied receipts <=1day. New notice applied duties add <=10000 to the
earlier <=243000 total, giving <=253000 combined duties including shared pending;
job maintenance consumes the existing bounded maintenance component, not a new
allowance. No duty deletion/reset or health recovery reserve reuse.

## State transition and recovery

Choose an actual owned failed job; explicitly read its separately scoped policy/
maintenance revision; preview an exact local notice; require literal true
confirmation; apply once; explicitly recheck receipt/durable outcome/policy.
The two-minute proposal binds its full allowlisted job/trace projection and private
minimal source-row witness, maintenance state/revision/window and exact suppression.
Source and current/final lease are checked under admission inside the atomic save.
Window [start,end) is evaluated at save time; crossing a boundary or expiry before
final save refuses and rolls back rather than silently changing consent.
Missing/unusable source cannot authorize a save. Unknown trace evidence remains
explicit where the saved job failure is independently valid. No raw job/result/
trace body is persisted; no native request or external transport is used.

Same-session apply/receipt; owner-only durable records/history survive cleanup/
new sign-in. Lost reply stays locked;404/pending/expired never means no commit.
There is no automatic POST replay or consent restore. A second preview for the
same job cannot produce a second notice. A retry is a new attempt, not health recovery.
History examines20 records plus one continuation witness per explicit page; corrupt
records are withheld with limited evidence. Missing exact records remain unknown.
The current unknown selection/reference is page-held, not a permanent attempt journal.

The actually reused maintenance constructor now accepts its typed models/ticket
family with original defaults. Exact ticket identity/time/state/result checks and
cross-family owned-record refusal protect public and job scopes. The job adapter
supplies stable notice-count revision/latest saved time and shared maintenance state;
notice/configuration races fence each other. Client validators use exact microseconds
for the notice lifetime, job maintenance duration and result/receipt binding.

## Concrete implementation manifest

New backend:
backend/app/alerts/job_notice_models.py, job_notice_store.py, job_notices.py,
job_notice_maintenance.py; backend/app/api/job_notices.py;
backend/migrations/versions/0019_job_failure_notices.py;
backend/tests/test_job_notices.py.
Existing backend:
backend/app/alerts/job_failure_store.py, service.py, maintenance.py,
maintenance_store.py; backend/app/storage/schema.py; backend/app/main.py;
scripts/backend.py; six current-head18->19 expectations only in
test_saved_health_alerts.py, test_alert_archives.py, test_alert_maintenance.py,
test_incidents.py and test_alert_recovery.py. All old preservation/authority
assertions and the actual0018 offline-migration test remain.
New frontend:
frontend/src/api/job-notices.ts and job-notice-contract.ts;
frontend/src/features/alerts/job-notices-controller.ts, JobNotices.tsx,
JobNoticePreview.tsx; frontend/tests/job-notices.test.ts.
Existing frontend:
frontend/src/api/job-failures.ts (shared exact projection export),
frontend/src/api/alert-maintenance-contract.ts (typed scope decoder with old defaults),
frontend/src/features/alerts/JobFailures.tsx, MaintenanceControls.tsx and AlertsPage.tsx.
Docs: this contract, alerts-job-failure-plan.md, continuation.md, roadmap.md,
implementation-status.md, Security-Checks.md and DESIGN.md.

Only actual related operation/storage/auth/API boundaries, maintenance/incident/
recovery source and approved synthetic helpers/tests/guidance were read. No protected
test_config.py source, excluded runtime data or outside-workspace skill/source.
No CSS/assets/dependencies/build thresholds or live account/provider settings changed.

## Actual verification and corrections

The fixed saved-health-alerts runner uses real synthetic queued collector failures,
ASGI and migrated isolated SQLite. Initial218/116.05s passed. After adding final
authority/capacity cases, formatter469367 failed on a missing new test import.
The following8db4ad check was mistakenly launched despite that formatter failure:
both were Ruff-only failures, no tests ran and neither is regression red proof.
The import was restored before the next successful formatter/check sequence.

Actual intermediate receipt regression owned66115/ee200b TERMINAL1:
1failed/224passed/119.52s accepted a changed result ID. Shared maintenance receipt
binding was corrected. The loop stopped on ID; later changed time/window variants
are final-green only. Then owned94852/78b90b TERMINAL0:225/118.48s.
Three final cases added rollback at final expiry/window start and new notice duty
downgrade preservation. Formatterb03881 exit0. The terminal output of owned65735
was lost during tool-output truncation; no artifact recovery or guessed result.
The same approved fixed check was repeated for unresolved proof:
FINAL owned36697/019189/fb3ebf TERMINAL0:228backend/121.09s/Ruff45.

Actual cases cover atomic two-preview dedupe, strict consent/CSRF/owner/session/
source/configuration refusal, separate half-open maintenance and immutable failure
evidence, real SessionStore final expiry rollback, cancellation drain and exact
receipt/durable outcome after source/receipt cleanup and new sign-in.
Owner/global cap tests use98/9998 direct count fixtures between first and last
actual saves; these are not100/10000 public lifecycles. Existing shared maintenance
capacity/cancellation tests pass, but a separate100-window job-policy lifecycle
was not executed. Physical0018 payload/correlation index preservation, online
before-first-DDL refusal for old/new duties and offline-before-bind refusal pass.
Optional PostgreSQL concurrency and live native behavior are unassessed.

New frontend fixtures initially failed2/399 from a shifted proposal preceding the
job finish; corrected the fixtures without weakening assertions. Actual intermediate
ff44df TERMINAL1:399/398pass/1fail/1859.1625ms accepted a59.999999-second window.
Exact microsecond duration validation corrected it; this first assertion failed,
so later loop fields have final-green proof only. FINAL4f54c5 TERMINAL0:
401frontend/2015.1129ms; lintfab293/format517753/types-buildbce089 clear.
main497.04kB/lazyAlerts95.59kB/reverse28.79kB/no warning.
Client checks cover full proposal/result binding, consumed consent, missing/
expired receipts without replay, durable recovery, account abort/late reply
withholding, safe gateway errors and late401 revocation. No old frontend assertion
changed. Complete changed/new production, runner, tests and old-test diffs were
self-reviewed. Self-review is not independent acceptance.

No whole-feature old-production red claim. Overlapping228/225/218/213 and
401/399/393 slices are never summed; unchanged491reference/89.22s is retained.
Node does not mount React or prove checkbox/focus/keyboard/StrictMode/responsive
behavior. No browser/server/live fixture launch, native connection/mutation,
external send, deployment, consolidated product acceptance or Claude dispatch.

## Remaining work

Permanent unresolved-attempt journaling beyond retained previews/page-held
references is not implemented. Additional sources/rules, dependency-aware dedupe,
scheduling and synthetic notification adapters remain unfinished, alongside wider
roadmap6–13. Current notice capacity intentionally has no archive/reopening path.
Independent review and real-environment/mounted acceptance remain pending.
