# Archive request recovery — next bounded increment

CURRENT2026-10-25 01:32UTC: this archive design is now implemented/local-green;
see alerts-archive-request-recovery.md for actual scope/proof/limits. The original
design below is preserved historically; incident request recovery remains DESIGN
ONLY under incidents-request-recovery-plan.md. No incident business logic changed;
its existing current-schema assertion alone advanced with the other head checks.

DESIGN ONLY, CODEX DIRECT, NO CLAUDE2026-10-25. No archive request journal,
migration, API, UI or new proof is implemented by this document. Existing
evaluation/maintenance journals do not cover archive or incident requests.

## Source-established boundary

AlertArchiveService in app/alerts/archive.py currently owns preview/apply/receipt/
exact durable reads; ArchiveRepository in archive_store.py owns candidate rows and
atomic membership/head/audit/receipt save. Candidates exclude the latest evaluation
and active opening, preserve event payloads and select at most100 eligible rows.
models.py fixes1000 archived evaluations per policy and10000 globally. Every
successful archive moves at least one previously unarchived event: at most2000
positive archives per owner across two policies and10000 globally. Proposed
permanent recording bounds2500/owner and12500global provide finite failure margin.

A recording bound MUST NOT block archive capacity reopening. Follow the existing
evaluation/maintenance two-stage pattern: valid same-session/literaltrue original
request consumed once before the original authoritative save; receipt-FK claim
survives a later save rollback until ordinary cleanup; permanent original request
is inserted while capacity permits. At the bound, consume once and attempt the
business save without a permanent row. No new receipt family or shared duty limit.
Claims are bounded by existing archive receipts plus pending previews (<=11000
derived), not a new independent request count. Verify these actual admission
calculations again before implementation.

No TTL/delete/reset of permanent requests. No replay/consent restore, inferred
noncommit from absence/pending/expiry404, automatic mount read, external send,
native collection/action or changed event-retention policy. Owner-only exact read
and explicit20-position picker correlate the entire original selection and result;
missing/corrupt/older/at-cap requests remain unknown or absent. Corrupt original
rows may yield an empty limited page with continuation. Manual restoration cannot
replace another current duty or regress applied state.

## Required source hardening before integration

Current archive apply/receipt do not use the newer maintenance original-ticket and
exact result binding helpers. Establish actual regression proof for original
id/state/result/ticket-time/two-minute binding, full selected-event/count/protected
references, final expiry/backward-clock/current-final lease and exact durable
result correlation. Add only checks justified by this boundary, preserve existing
candidate/admission/body witness and atomic membership/head/audit/receipt behavior.
Do not claim an exploited defect or old-tree red before an actual owned test run.

IncidentService is a separate family: selection allows100 ordinary timeline
revisions and a101st operator resolve,100 incidents/owner and1000global. Grouping,
notes and resolution never settle health alerts or infer cause. Do not reuse an
archive or job-notice hard-cap design to strand operator close. Its journal and
full original/member/target/result correlation require a later concrete increment.

## Proposed minimal implementation manifest

Read/change only task-necessary approved project source/synthetic tests:
backend/app/alerts/archive.py, archive_models.py, archive_store.py, store.py,
models.py; new archive_request_models.py/archive_request_store.py/
archive_requests.py and a small exact-binding helper if source reuse warrants it;
backend/app/api/alerts.py, app/storage/schema.py; new migration0023 after final
0022 source plus unchanged prior downgrade-preflight extraction;
backend/tests/test_archive_requests.py, existing named migration-head tests only,
scripts/backend.py. Frontend api/alert-archive-contract.ts, alerts.ts,
alert-records.ts, new archive-requests.ts; alerts-controller.ts, AlertsPage.tsx,
AlertArchivePreview.tsx and small manual archive-request picker/controller;
new synthetic contract/controller/API tests. Feature/continuation/roadmap/status/
security/DESIGN records. Incident source above was read for scope separation only;
do not change incident production/tests as part of this archive increment.

Required proof: actual archive reopening while both history bounds are full;
immutable older event payloads and protected opening/latest references; strict
owner/session/CSRF and full original/result identity; final time/lease rollback
retains recorded Unknown, registration rollback commits no claim; same-ID race,
cancellation drain, receipt cleanup/new sign-in, no native/source reads or activity
extension, corrupt/empty pages and final read revocation; physical0022
maintenance request/claim/index/FK preservation and older/new duties refused
before any downgrade DDL/offline bind. Count fixtures are not public lifecycles.
Node does not mount React/focus/checkbox/forms/StrictMode/mobile; independent,
mounted/native/optional PostgreSQL/consolidated/full-product/deployment acceptance
remains separate.
