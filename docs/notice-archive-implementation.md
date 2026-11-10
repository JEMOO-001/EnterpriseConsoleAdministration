# Private notice archive and reopening implementation

CODEX DIRECT, English,2026-10-25. Implemented/local-green across storage/API/UI.
Independent/native/mounted/full-product acceptance remains pending. Prior plan: notice-archive-reopening-plan.md. Preserve all staged
checkpoints; no Claude/subagents, external skills/source, live/native operations,
notifications, browser/server launch or denied commit/tool/effect-removal retry.

Concrete contract: fixed job/certificate namespaces,100 recent and<=1000 archived
owned immutable notices/family; physical retained<=1100/owner and unchanged10000
global/family across recent AND archived. Keep raw positive payloads, owner+job/
destination-validity dedupe, exact positive/original recovery and maintenance
context. Archive never establishes health recovery, shared cause, deletion or
backup. Monotonic positive revisions/counts use ALL retained positives. Add explicit
recent/archive counts; never reset revision or reinterpret old payloads.

Choose1..20 owned recent saved notices from explicit20-position pages -> meaningful
preview -> literaltrue confirmation -> apply once -> receipt/exact durable audit/
recheck. Full selection/payload/count/revision/current-final lease/time witness,
two-minute preview, shared admission. No native/source-job collection/replay.
Membership is separate from immutable positives. Archive snapshot records full
selected positive projections, preserving exact before evidence.

At most20000 archive actions follows from two10000positive global duties, every
action consumes>=1 distinct unarchived notice. <=283000 total shared receipt
duties = earlier263000+20000; shared1000pending/8owner already counted. New claim
duties<=21000, receipt-FK cascade. Optional immutable original archive requests are
NONBLOCKING2500/owner/25000global across both families, above2000/20000 positive
archive duties. At recording capacity archive still works without a new original;
disclose incomplete history. No TTL/delete/reset/backfill or404 noncommit inference.
Unknown/manual restoration sends nothing, restores no consent and cannot replace
other current duties/regress applied. No automatic global cross-reload gate.

0027 adds immutable audit, two source-FK membership tables, receipt-FK claims and
original requests. Unchanged0026 preflight runs before first downgrade DDL, plus
new duty/offline refusal. Test prior physical preservation and no duty deletion.
Original notice list paging expands through1080; archive recent/archived/audit
pages through980, optional request history through2480. Current/final non-activity
owner reads, honest corrupt/limited/empty continuation; no hidden other-owner counts.

## Implemented workflow

Fixed /api/alerts/notice-archives/{job|certificate} local namespaces expose
state, recent/archived candidates, preview/apply, same-session receipt, exact
durable record/audit pages and original request inspection/pages. Explicit20-row
pages use one continuation witness. Empty limited pages can continue; corrupt
unreadable records stay unknown, independent known positives remain.

Select1..20 exact owned saved notices -> preview full selected projected positives
and before counts -> literaltrue confirmation -> one consumed request -> atomic
membership+immutable audit+receipt -> explicit recheck. Current/final session,
Origin/CSRF, source/payload/family/count/revision/clock/expiry and final selected
membership witness are enforced. Owner and namespace mismatches never grant data
or authority. Archive reads only retained positives, never their source jobs,
snapshots, configuration, native targets or external delivery channels.

Recent capacity100 and archive capacity1000 are separate from monotonic all-retained
notice counts/revisions<=1100. Source payloads/dedupe and latest processed evidence
are untouched. Archived jobs/destinations still refuse duplicate notices. Existing
notice policies use explicit recent/archive counts, expanded lifetime fields and
a legacy-compatible client projection when those new fields are absent. Shared
job-maintenance recovery now permits lifetime revisions through1100; cancellation
still works at full archive count. Certificate maintenance keeps its exact earlier
four-field snapshot, and certificate notice private witness omits only newly added
display counts so earlier witness fields retain their shape.

Owner archive frees recent account space; it never frees global physical storage.
Both notice types remain capped10000 globally across recent+archived. No move-back,
delete/prune/reset, health settlement, cause claim, notification recall or backup.
A new dedicated lazy Alerts workspace has explicit type/count/list selection,
stable cross-page selected references, confirmation and separate audit/request
inspection/manual recovery. No mount read/poll/auto replay/global cross-reload gate.
Unknown remains page-held and can restore from a recorded original; only matching
positive receipt/audit resolves it. There is no explicit Unknown-dismissal flow
for this new family. Missing404/pending/expired records never prove noncommit.

Archive positives<=20000 global and<=2000/owner across both namespaces, because
each action consumes at least one previously recent immutable notice. Shared
receipt duties<=283000 =263000+20000; pending1000/8owner is already counted.
New receipt-FK claims<=21000 derived; immutable optional originals2500/owner/
25000global NONBLOCKING. Full recording never strands archive; no new original is
added there. Existing exact recovery remains, but original history is incomplete.
Earlier job/certificate original-history limits are unchanged.

0027 adds five tables, owner indexes/unique audit revision and source/audit FKs.
Unchanged0026 refusal body is extracted before first DDL; new audit/request/claim/
membership/pending receipt and offline duties refuse downgrade. Physical0026
original/parent/claim payloads/index/FK are preserved. SQLite synthetic migration
only; no real installation migration or optional PostgreSQL concurrency proof.

## Exact proof and limits

Initial formatter3c0ac4 fixed new imports/format. Initial owned22829/8015c6/f9d38d
TERMINAL1:1failed/373passed/238.89s: repeated certificate-source setup returned
CERTIFICATE_NOTICE_CHANGED before its full100 lifecycle. Source inspection showed
same-second snapshot retention ties could prune a newly returned random reference.
That causal mechanism was inferred, not instrumented for that exact failed row.
The fixture now uses strictly ordered clocks and asserts each exact saved snapshot
exists. Production retention/source guards were not changed to make it pass.
Job100 lifecycle and other initial cases passed.

Formatter3f5ec0 failed on a new unused local; no tests ran/no red claim. It was
removed without assertion changes. Next owned88751/5dfee2/ec0de8 TERMINAL1:
1failed/380passed/242.57s: full-archive job maintenance returned
MAINTENANCE_REQUEST_UNVERIFIED because its original-request validator still had
the old100 lifetime bound. Expanded only that job bound to1100. This is an
intermediate new-archive-delta regression, not an old pre-archive production bug.
Then owned22248/8841fb/8adf5e TERMINAL0:381/253.48s/Ruff98. Added global physical
cap and isolated duty cases. Pre-extension formatter9ab008 then owned11302/455060/c35aa0 TERMINAL0:
386backend/258.27s/Ruff98. Final recovery extension exercises actual existing
receipt cleanup in BOTH100-notice lifecycles, confirms receipt404/claim cascade,
and proves durable audit/original recovery after new sign-in. One new case fills
2500 originals, interrupts the business save and proves one consumed claim/no new
original/no replay despite receipt still showing preview. FINAL formattercc46f4
then owned33704/3f20cd/8f0f69 TERMINAL0:387backend/255.43s/Ruff98. No further
backend/test change; no settled backend rerun.

Both actual100-notice lifecycles, archive-latest then101st save, immutable old100
SQL rows, dedupe/current counts, explicit exact request/receipt/audit, source-job/
snapshot pruning/new sign-in, strict closed selection/ownership/CSRF/family,
full-count/revision races, final expiry/backward clock/source mutation rollback,
real SessionStore registration/save authority loss, same-ID race/cancellation
drain and sign-out revocation pass. Job notices use actual queued synthetic
failed collectors; certificate notices use synthetic SEEDED terminal inventory
jobs plus production snapshot/date projection, not queued/live TLS collection.
The fixture source clock is ordered explicitly for retention.

1000 archived membership/positive rows with an audit marker,9999 additional
other-owner physical positives,2500/25000 original history rows and21 corrupt
page rows are COUNT/STRUCTURE fixtures, not public lifecycles. The full-archive
case keeps two real positive notices and proves later maintenance schedule/cancel
at revision1002 for both namespaces. Physical duty/parent-kind markers isolate
downgrade guards; they are not accepted API actions. Owner/case/Portal guards reuse
existing actual-route/auth regressions. No broad/native/mounted acceptance claim.

Intermediate frontend84c6f3:454/452pass/2fail/2691.9751ms exposed the legitimate
old invalid-preview bound and a legacy normalized-policy shape issue. The old
invalid ordinal test now uses1100 instead of100; its assertion is retained.
Legacy responses without new count fields now keep their previous projected
shape, preserving the existing full100 cancellation fixture unchanged.
Actual new-client privacy REDcd0f63 TERMINAL1:462/461pass/1fail/2130.8041ms:
the initial account-session verification leaked a gateway detail before entering
the safe boundary. A private local context-change type and safe boundary around
ALL verification/read/write stages fix it. First session-gateway assertion failed;
later gateway/context/aborted401 variants were final-green only.

After462/1965.2517ms, added actual controller admission at lifetime100/recent99
for BOTH notice families. Intermediate Node549a51:463/1974.4907ms and quality/build passed. Final source
review found the same exposed account-verification boundary in the existing job
notice client (certificate client already uses its safe boundary). Actual RED
627708 TERMINAL1:465/463pass/2fail/2047.6397ms proved both BEFORE and AFTER
account-session gateway details leaked. Enclosed both stages in that client's
safe boundary; only a private local context-change type preserves its fixed
account message. Existing status/abort/CSRF/request semantics remain.
FINAL Nodee80337 TERMINAL0:465/1980.3293ms; linte2a1c3 exit0 WITH ONE earlier
retained certificate consent-effect warning, formata18d95 clear, types-buildcb60ed
clear:main497.04kB/lazyAlerts193.26kB/reverse28.79kB/no BUNDLE warning. No config/dependency/CSS/bundle threshold edits. A new
FastRefresh helper-export warning was corrected by moving the pure shared notice
label into existing labels.ts; no suppression. The denied06:00 certificate
consent-reset removal/import/hook/suppression workaround remains untouched.
Node does NOT mount forms/checkbox/focus/keyboard/StrictMode/responsive UI.
No frontend production/test change after the final checks; no settled rerun.

Seven existing schema-head26->27 expectations changed. Separate old notice-history
invalid-page checks move120->1100, and one old certificate invalid-preview ordinal
moves100->1100, matching the deliberate expanded bounds. Other old assertions,
including physical preservation/offline imports, remain; complete new/changed
production/runner/test and old-test diffs self-reviewed. Self-review is NOT
independent acceptance. Overlapping slices NEVER sum.491reference/89.22s retained
without settled rerun. Full local product, independent/mounted/native/optional
PostgreSQL/consolidated/deployment acceptance remains pending.

## Next work

Step9 remains partial: additional sources/rules, dependency-aware dedupe,
scheduling/synthetic notification adapters and reports are unfinished. The next
direct-Codex design/implementation candidate is the already saved governed group
sharing brief. Its Claude dispatch header is SUSPENDED by the latest human
override; do not launch Claude or reuse an old source approval as live authority.
Challenge alternatives against exact11.4 documentation and fresh native evidence
before fixing a useful bounded choose-group/preview/confirm/apply/recheck/recovery
workflow. No native execution is authorized. Broader6–13 and relatedItems11.4 wire
remain unfinished; missing live configuration is separate from local implementation.

Minimal changed manifest:

- backend/app/alerts/maintenance_request_models.py
- frontend/tests/certificate-notices.test.ts
- backend/app/alerts/notice_limits.py
- backend/app/alerts/notice_archive_models.py
- backend/app/alerts/notice_archive_store.py
- backend/app/alerts/notice_archive_source.py
- backend/app/alerts/notice_archives.py
- backend/app/alerts/notice_archive_requests.py
- backend/app/alerts/job_notice_models.py
- backend/app/alerts/job_notices.py
- backend/app/alerts/certificate_notice_models.py
- backend/app/alerts/certificate_notices.py
- backend/app/alerts/certificate_notice_maintenance.py
- backend/app/alerts/service.py
- backend/app/api/notice_archives.py
- backend/app/api/job_notices.py
- backend/app/api/certificate_notices.py
- backend/app/main.py
- backend/app/storage/schema.py
- backend/migrations/versions/0026_job_request_claims.py
- backend/migrations/versions/0027_notice_archives.py
- backend/tests/test_notice_archives.py
- backend/tests/test_job_request_claims.py
- backend/tests/test_saved_health_alerts.py
- backend/tests/test_alert_archives.py
- backend/tests/test_alert_maintenance.py
- backend/tests/test_alert_recovery.py
- backend/tests/test_incidents.py
- backend/tests/test_job_notices.py
- scripts/backend.py
- frontend/src/api/notice-archive-contract.ts
- frontend/src/api/notice-archives.ts
- frontend/src/api/job-notice-contract.ts
- frontend/src/api/job-notices.ts
- frontend/src/api/certificate-notice-contract.ts
- frontend/src/api/certificate-notices.ts
- frontend/src/features/alerts/notice-archives-controller.ts
- frontend/src/features/alerts/NoticeArchives.tsx
- frontend/src/features/alerts/NoticeArchivePreview.tsx
- frontend/src/features/alerts/NoticeArchiveRecovery.tsx
- frontend/src/features/alerts/labels.ts
- frontend/src/features/alerts/AlertsPage.tsx
- frontend/src/features/alerts/JobNotices.tsx
- frontend/src/features/alerts/job-notices-controller.ts
- frontend/src/features/alerts/CertificateNotices.tsx
- frontend/src/features/alerts/certificate-notices-controller.ts
- frontend/tests/notice-archives.test.ts
- frontend/tests/job-notice-attempts.test.ts
- docs/notice-archive-implementation.md
- docs/notice-archive-reopening-plan.md
- docs/job-request-nonblocking.md
- docs/job-notice-implementation.md
- docs/alerts-certificate-notices.md
- docs/continuation.md
- docs/roadmap.md
- docs/implementation-status.md
- docs/ai-guidance/Security-Checks.md
- DESIGN.md

Read-only: actual job/certificate notice/maintenance/request stores and models,
health archive/request patterns, ticket admission and session-lease/closed route
primitives, synthetic operations_support/test_job_notices/test_certificate_notices/
test_alert_certificates and current project guidance/full specification. No protected
backend/tests/test_config.py SOURCE, real env/secrets/credentials/runtime/customer/
database/log/browser/session/auth data, ignored/outside source/skills, arbitrary
native transport or relatedItems11.4 guessing. The denied certificate consent-reset
effect/removal/import/suppression workaround remains untouched.
Independent/mounted/native/optional PostgreSQL/consolidated/full-product/deployment
acceptance remains pending. Count fixtures are not public lifecycles.
