# Nonblocking job notice request recording

CURRENT2026-10-25: bounded notice archive/reopening is implemented/local-green;
see notice-archive-implementation.md for387backend/465frontend proof and exact
limits.100 RECENT plus1000archived/owner/family, monotonic lifetime<=1100 and
unchanged10000physical/global/family replace the earlier100lifetime/no-archive
boundary below. Original payloads/dedupe/recovery remain. This earlier checkpoint/
design and its proof are retained historically; no independent/native/mounted/
full-product acceptance is inferred.

CODEX DIRECT2026-10-25. Implemented/local-green; independent acceptance pending.
This is a prerequisite for future notice archive/reopening, not an archive feature.

Keep immutable legacy job_notice_attempts unchanged and replay-refusing. Introduce
receipt-lifetime owner/full-proposal/time claims, consumed once before the existing
separate atomic notice save. Registration rollback commits neither claim nor new
original. Later notice rollback retains a claim and, when recording is available,
an original with Unknown outcome. No replay, consent restore or absent-record
noncommit inference. Existing originals refuse re-registration even with no claim.

Permanent originals become bounded NONBLOCKING1250/owner/12500global. Existing
notice100/owner/10000global caps, dedupe and authority remain unchanged. No notice
reopening is implemented. At recording capacity an otherwise valid notice can
save without new permanent history; disclose this in confirmation and picker.
No TTL/delete/backfill/reset. Claims cascade only with existing receipt cleanup,
bounded by <=10000 positive notice duties plus <=1000 shared pending previews,
not another receipt family. Earlier<=263000 shared duties remain unchanged.
1250 anticipates proposed future1100 owner positives but does not implement them.

Owner-only exact and20-position history reads stay storage-only/non-activity,
current/final authority. Extend only original-request paging to0..1240; notice
history remains0..100. Missing/corrupt/untracked requests remain Unknown.
Migration0026 adds one claim table/FK only and invokes unchanged extracted0025
duty refusal before first downgrade DDL. Preserve physical0025 originals/notices/
index/FK and refuse new claims/offline downgrade before a bind.

## Implemented behavior and evidence

The existing100 lifetime notice/owner and10000global positive limits, unique
owner+job dedupe, source/window/time/current-final lease checks and atomic
notice+receipt save remain unchanged. No archive/reopening is implemented.

Registration under shared admission now consumes an owned receipt-FK claim with
the canonical full original proposal digest/request time before the separate
notice save. It additionally saves an immutable permanent original only while
recording is available. Legacy originals still refuse re-registration without a
claim; nothing is backfilled or rewritten. A claim or original never proves a
notice committed. Existing exact positive records remain the evidence for commit.
Missing/unrecorded/expired/corrupt stays Unknown; no replay/consent restoration.

Permanent originals1250/owner/12500global are NONBLOCKING. Valid saves continue at
recording capacity without another permanent row. No TTL/delete/reset. Claims
cascade with receipt deletion; <=11000 derived from10000positive duties plus the
shared1000pending previews, with8pending/owner. No new receipt family or increase
to earlier<=263000 shared receipt duties. The permanent original bound expands
from100/10000; prior immutable rows and all recoverability remain.

Only original-request pages expand to0..1240 in20-position increments. Notice
history remains0..100. Actual GET query/body/owner/account/context/abort/CSRF
behavior is reused. The confirmation and picker disclose incomplete history at
capacity. Restoration still sends nothing, restores no consent and cannot
replace unresolved duties or regress a known applied view. No automatic mount
read/poll/global recovery gate/native collection/mutation/external send.

0026 adds job_notice_claims with receipt-FK cascade, owner, request time and
proposal witness. Unchanged0025 refusal body is extracted and called before first
DDL, with new-claim/offline refusal. Physical prior originals, certificate
notice/request/claim/parent rows, indexes and FKs are preservation fixtures, not
accepted notice or certificate-collection lifecycles.

Actual OLD-production backend red owned10227/76d07c/77352f TERMINAL1:
2failed/347passed/217.49s. Both full original owner/global history fixtures
incorrectly returned409 JOB_REQUEST_CAPACITY for otherwise valid notices.
Actual client red a2fba7 TERMINAL1:454/453pass/1fail/1957.2168ms stopped at the
first1240page parser assertion; its later actual-wire branch was not executed.
The expanded parser and request-only URL bound fix it; notice-history bound stays.

Intermediate formatter6bb9e4 then owned83763/bfebce/538f63 TERMINAL0:
360/218.28s/Ruff89. Added physical certificate-state preservation coverage found a
NEW SQL fixture error: owned41694/f44fca/f2607d TERMINAL1,
1failed/360passed/219.06s supplied a nonexistent receipt probe column. Inspected
schema, removed only that field and kept all preservation assertions; this is
not an old-production red. FINAL formatter6be5da exit0 then owned95022/2c92cc/
0d04ff TERMINAL0:361backend/219.02s/Ruff89. All physical preservation and prior
focused regressions pass; no further production/test change or settled rerun.

New route cases cover actual full owner/global count fixtures with a valid save,
no new original, immutable old rows and no replay; unrecorded interrupted request
claims/receipt deletion cascade; legacy original refusal; real SessionStore final
registration rollback; canonical witness/before/future time refusal; concurrent
same-ID and cancellation drain. The extra failure/race branches deliberately
stub recording availability to full, while the owner/global tests seed actual
1250/12500 rows. These and legacy1249/12499 additional rows are COUNT fixtures,
not public request lifecycles. Claim-only downgrade uses a physical parent-kind
fixture to isolate the new guard from older receipt refusal; not public behavior.

Seven old current-head25->26 expectations changed. The existing request-capacity
test legitimately now expects200/no extra original/one notice instead of the old
JOB_REQUEST_CAPACITY refusal, uses1249/12499 additional count rows, and preserves
its old Unknown recovery assertion while adding replay refusal. All other old
backend assertions remain. No old frontend assertion changed; one test appended.

FINAL frontend ec6b3d TERMINAL0:454/1986.4722ms; lint4f297d exit0 WITH ONE retained
certificate consent-effect warning, format8a7f7d clear, types-build84708b clear:
main497.04kB/lazyAlerts168.65kB/reverse28.79kB/no bundle warning. Node DOES NOT
mount React/forms/checkbox/focus/keyboard/StrictMode/mobile. The earlier denied
consent-reset removal remains untouched; no alternate hook/suppression/retry.
No logic/test changes after these frontend checks.

Complete changed production/new migration/new tests/runner and old-test diffs
self-reviewed; self-review is not independent acceptance. Slices overlap, NEVER
sum. Unchanged491reference/89.22s proof retained without settled rerun.
Independent/mounted/native/optional PostgreSQL/consolidated/full-product/
deployment acceptance remains pending. NEXT is actual notice archive/reopening
under notice-archive-reopening-plan.md, still DESIGN ONLY; broader6–13 unfinished.

Concrete changed manifest:

- backend/app/alerts/job_attempt_store.py
- backend/app/alerts/job_attempts.py
- backend/app/alerts/job_attempt_models.py
- backend/app/api/job_notices.py
- backend/app/storage/schema.py
- backend/migrations/versions/0025_certificate_notices.py
- backend/migrations/versions/0026_job_request_claims.py
- backend/tests/test_job_notice_attempts.py
- backend/tests/test_job_request_claims.py
- backend/tests/test_saved_health_alerts.py
- backend/tests/test_alert_archives.py
- backend/tests/test_alert_maintenance.py
- backend/tests/test_alert_recovery.py
- backend/tests/test_incidents.py
- backend/tests/test_job_notices.py
- scripts/backend.py
- frontend/src/api/job-attempts.ts
- frontend/src/api/job-notices.ts
- frontend/src/features/alerts/JobNoticeAttempts.tsx
- frontend/src/features/alerts/JobNoticePreview.tsx
- frontend/tests/job-notice-attempts.test.ts
- docs/job-request-nonblocking.md
- docs/notice-archive-reopening-plan.md
- docs/continuation.md
- docs/roadmap.md
- docs/implementation-status.md
- docs/ai-guidance/Security-Checks.md
- DESIGN.md
- docs/job-notice-attempt-journal.md
- docs/job-notice-implementation.md

Read-only guidance: job notice models/store/service and actual registration/
apply/source/maintenance/ticket paths; evaluation and certificate request claim
patterns; operations_support/test_job_notices/test_evaluation_requests synthetic
helpers, schema/migration guidance and approved Development/Security/DESIGN/full
specification. No protected test_config.py SOURCE, real env/secrets/runtime/
customer/databases/logs/browser/session/auth data, ignored/outside source/skills,
native/live calls/mutations, external send, browser/server launch, Claude/subagents,
paid/reset/provider/account/model changes or denied tool/commit retries. The denied
certificate consent-effect removal remains denied and untouched.

Acceptance conditions covered by the exact proof above: the old recording cap
blocked saves; final checks cover nonblocking owner/global limits, no replay even without a permanent
original, legacy consumed originals, exact claim witness/time, real lease rollback,
concurrent/cancellation behavior, cleanup cascade and migration preservation.
Count fixtures are not public lifecycles; self-review is not independent/native/
mounted/optional PostgreSQL/consolidated/product acceptance.
