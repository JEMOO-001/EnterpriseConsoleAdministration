# Public and job maintenance request recovery

CODEX DIRECT, NO CLAUDE2026-10-25 00:39UTC. Implemented/local-green across storage,
API and UI. This is bounded manual recovery, not complete historical coverage or
an automatic cross-reload gate. Independent/mounted/native acceptance remains pending.

## Contract and bounds

Both existing MaintenanceService families are covered: maintenance (Portal/Sharing)
and job_maintenance (four fixed job kinds). Original models/ticket namespaces remain
separate. The existing exact receipt/result predicate is extracted unchanged into
maintenance_binding, reused by receipts and new request projection.

Before the existing atomic configuration save, valid same-session/literal-confirm
previews are consumed once in a separate admission transaction. A private full
proposal/family hash and requested_at go in maintenance_request_claims, with FK
ON DELETE CASCADE to the original preview. Lack of permanent request capacity must
NEVER add a scheduling/cancellation gate. Claims remain bounded by existing
maintenance receipts/pending previews (<=21000 derived); no new receipt family.

While capacity permits, the same registration transaction writes an immutable
owned original proposal/family/time to maintenance_requests. No source/receipt FK,
TTL/delete/reset/backfill. A later configuration rollback keeps an already recorded
request Unknown. A claim never authorizes a save: existing state/window/revision/
clock/current-final lease/body witness and atomic head+audit+receipt checks remain.
Repeats refuse before re-entering save. Cancellation drains both stages.

There are at most6 fixed policies per owner,100 creations and100 cancellations each:
<=1200 positive actions/owner; existing10000global schedule cap implies<=20000
positive actions globally. Permanent request caps1500/owner and25000global across
BOTH families allow finite failure history above those obligations. At cap the save
still works, without another request-history row; UI and confirmation disclose it.
A missing/older/unreachable/at-cap request NEVER proves noncommit or permits replay.

Owner/family-only storage reads at /api/alerts/maintenance/requests and corresponding
job-notices/maintenance/requests, exact ID reads and explicit20-position pages with
one continuation. Only exact full proposal/result/revision/window/time correlation
proves a save; unreadable outcomes stay Unknown, corrupt originals are withheld/
limited, including empty-with-next. No source/native read, poll or activity extension.

Shared small manual picker/controller, strict family-aware DTO/API projection, fixed
relative routes, before/after account guards, abort/late reply withholding/safe errors.
Restoration performs no fetch/POST or consent restore; Unknown becomes the current
locked matching maintenance action. Other current actions cannot be replaced and
known applied results cannot regress. No global automatic gate after reload.

## Minimal manifest

New backend: alerts/maintenance_binding.py, maintenance_request_models.py,
maintenance_request_store.py, maintenance_requests.py;
migrations/versions/0022_maintenance_requests.py; tests/test_maintenance_requests.py.
Existing: alerts/maintenance.py, api/alerts.py, api/job_notices.py, storage/schema.py;
scripts/backend.py. Unchanged0021 preflight is extracted for reuse before first0022 DDL.
Existing schema-head tests: test_saved_health_alerts.py, test_alert_archives.py,
test_alert_maintenance.py, test_alert_recovery.py, test_incidents.py, test_job_notices.py.
Only actual current-head21->22 expectations in existing named alert tests advance;
all other assertions and physical legacy imports remain.
New frontend: api/maintenance-requests.ts;
features/alerts/MaintenanceRequests.tsx and maintenance-requests-controller.ts;
tests/maintenance-requests.test.ts.
Existing: api/alert-records.ts (export/rename existing safe recorded-read boundary,
same safe error classification; fixed caller-specific fallback added); alerts-controller.ts,
job-notices-controller.ts, AlertsPage.tsx,
JobNotices.tsx, MaintenancePreview.tsx, JobNoticePreview.tsx.
Docs: this record, continuation/roadmap/status/security/DESIGN.

Read only actual relevant approved source/synthetic helpers/guidance. No protected
test_config.py source, excluded runtime/customer/credential/browser/session data,
outside skills/source, Claude/subagents, live/native actions/external notifications,
browser/server launch, paid/provider changes or denied commit retry.

## Verification scope and limits

The final isolated ASGI/migrated SQLite suite covers both families before first
evaluation/notice, original/result scope, cleanup/new-sign-in/ownership, final
registration/save rollback, retained Unknown, claim cascade, corrupt/empty pages,
final read revocation, same-ID concurrency and cancellation drain. Existing revision/
body/clock refusal tests remain in the same passing slice. Actual100 creation/99
cancel lifecycles at full owner/global request history permit the last cancellation;
counted fixture rows are not public lifecycles. Physical0021 journals/claims/index/FK
are preserved; old/new duty refusals precede first downgrade DDL/offline bind.
Client contract/controller/GET tests cover full family/proposal/result/time binding,
manual restoration/no consent/no replay and account/error safety. Test/quality/build
checks are local proof only. Independent/mounted/native/optional PostgreSQL/
consolidated product and deployment acceptance remain pending.

## Owned verification and review record

First green owned36871/c70294:272backend/165.86s. Added final cases exposed only
a new test's expected refusal ordering: owned70108/da58c1 TERMINAL1,
1failed/276passed/168.37s; older private receipt guard correctly refused first.
Kept that check and isolated new guards with explicit physical fixtures.
FINAL formatter91315c then owned25875/11d4c9/a9e3ab TERMINAL0:
279backend/166.78s/Ruff61. Both family lifecycles100 schedule/99 cancel + full
owner/global history permit final200th cancellation, preserve old199audits and
refuse replay.1301/24801 cap rows are count fixtures, not public request lifecycles.
Real SessionStore registration/save rollback, same-ID race, cancellation drain,
cleanup/FK cascade, ownership/new-session/corrupt/empty/final-read revocation pass.
Initial formatter699a8c and check6483fc only found a missing new COOKIE import;
no tests ran/no old-production red claim. All current production/new-test/runner/
old-test diffs self-reviewed; self-review is NOT independent acceptance.

FINAL frontend3b153d TERMINAL0:424/1899.8941ms; lint4da6d7/format06df15 clear.
Types/build eab866:main497.04kB/lazyAlerts118.94kB/reverse28.79kB/no warning;
unchanged production after that build, later test-only addition green. Actual GET/
scope/account/safe503+401/aborted late401/no replay restoration checks pass.
Node DOES NOT mount React/forms/checkbox/focus/keyboard/StrictMode/responsive UI.
No old frontend test changed. See alerts-maintenance-request-recovery.md.
Overlapping slices NEVER sum; unchanged491reference/89.22s retained.


The primary actual lifecycle matrix uses endpoint Portal and job_health policies,
each at full owner and global history limits. Other fixed policy model values
remain covered by existing common validation/source behavior, not six separately
executed100-window lifecycles. Physical previous-schema markers and isolated
new-duty downgrade fixtures are storage preservation tests, not public lifecycles.
No migration was run against a real Console installation or native environment.
The separate archive/incident follow-on plan is docs/alerts-archive-request-recovery-plan.md,
DESIGN ONLY. It does not extend this feature's implementation or proof.
