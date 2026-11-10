# Saved job failure notices — bounded workflow

Subsequent checkpoint2026-10-24 22:32UTC: bounded durable job-notice request tracking
and manual restoration are now local-green; see job-notice-attempt-journal.md.
Permanent tracking for other action families remains unfinished. Earlier scope/proof
below is preserved and superseded only where this later journal applies.

CURRENT2026-10-24 21:56UTC — CODEX DIRECT, NO CLAUDE; English communication.
The evidence reader AND explicit private notice/dedupe/save/recovery plus separate
job-kind maintenance are now implemented/local-green. See
job-notice-implementation.md for exact bounds, manifest,228backend/121.09s and
401frontend/2015.1129ms proof and limits. Step9 remains PARTIAL. Do not rebuild
these completed slices. Permanent unresolved-attempt journaling, additional
rules/sources, scheduling, dependency dedupe and synthetic adapters remain unfinished.

The source facts and earlier design below are retained as historical rationale;
the later implementation contract supersedes their future-tense save instructions.

## Established source facts

The current worker registers four collectors: portal_health, enterprise_inventory,
monitoring_collection and metric_collection. It starts an owned trace named
jobs.<kind>, links that trace to the job and records terminal job/trace outcomes
under the worker lease. Failed, cancelled and interrupted are different outcomes.
A collector can succeed while observing Down, or fail while health remains Unknown.
Retries have new job IDs and preserve the previous attempt.

The worker-owned deadline correction in job-deadline-evidence.md is a prerequisite:
a raw unrelated TimeoutError or inner deadline must not invent an expired outer
worker budget. The rule must consume the saved class, not guess cause from text.

These are collection jobs. The specification's Bulk Operation Failed example
does not establish that native/bulk administration jobs currently exist.

## Implemented first phase: bounded private failure evidence

The owner-only storage read in the Alerts route is implemented and locally
verified as a usable review workflow, before any new inbox write:

- Scan20 retained owned failed job rows per explicit page, plus one continuation
  witness; page by deterministic finish time/ID. Do not load result JSON or raw
  messages. Ignore succeeded/cancelled/interrupted records as failure candidates.
- Use the four established kinds only. Malformed IDs, attempts, dates and unknown
  kinds produce an honest limited page, including empty-with-next. A historical
  failed job does not establish current component health.
- Query trace metadata only with the same canonical Portal and exact actor scope.
  A matching trace must also name jobs.<kind>, reference the exact job and have a
  coherent failed terminal time. Missing or inconsistent trace evidence stays
  separately unknown; never leak another actor's trace ID.
- No total/environment completeness claim, auto read, polling, native call,
  retry, source write, admission/cursor/retention change or notification send.
  Source retention and concurrent inserts may move offset pages; explicitly
  re-read before any later mutation.
- Recheck the current session inside and after the storage transaction and at
  route return. Reads do not extend idle activity. Fixed aligned bounded page
  inputs only, no caller-provided owner, kind expression or target URL.
- Show fixed safe labels, source time and same-owner trace evidence. Reuse
  existing lazy Alerts route and existing styles. Explicit load/older controls,
  account abort/late-reply withholding and conservative empty/limited language.

Actual first-phase manifest (now implemented; retain it as source context):
backend/app/alerts/job_failure_models.py, job_failures.py, job_failure_store.py;
backend/app/alerts/service.py; backend/app/api/alerts.py;
backend/tests/test_alert_job_failures.py; scripts/backend.py;
frontend/src/api/job-failures.ts;
frontend/src/features/alerts/job-failures-controller.ts and JobFailures.tsx;
frontend/src/features/alerts/AlertsPage.tsx;
frontend/tests/job-failures.test.ts;
this document plus feature docs, DESIGN and continuation/roadmap/status/security.

Read only necessary existing operation schema/records/worker/runtime, alert
service/recovery and API Reader boundaries, the current frontend read-controller/
API primitives, actual trace link routing and approved synthetic helpers/tests.
No protected test_config.py source or excluded runtime data.

## NEXT actual implementation: explicit notification transition

A subsequent increment must implement preview/literal confirmation/apply/recheck
and durable owner-only notice/audit/receipt with positive durable outcome recovery.
Re-read the exact job and trace witness under current/final authority before save.
A unique owner+job key dedupes a failed attempt; a later retry is a separate
attempt and cannot mark the earlier failure or any component Healthy.

Establish capacities and shared ticket-admission duties from actual source
before fixing numbers or adding schema. Do not prune immutable events, erase
unknown attempts, reset revisions or reuse health recovery reserve semantics.
A capacity refusal must preserve both earlier notices and recovery obligations.

Maintenance must have an explicit separate fixed job-kind policy; neither Portal
nor Sharing health maintenance implies suppression of every failed collection.
Record suppression with its exact window/witness, preserve failure evidence, and
never defer an automatic notification. Only private in-app delivery in this
increment. Scheduling/external synthetic adapters and dependency-aware grouping
remain separate later work. Operator acknowledgement is not recovery or health.

## Proof boundary and remaining save proof

Queued real synthetic worker failures plus actual owner-only ASGI pages; matched,
missing, foreign and contradictory traces; succeeded-Down/failed-Unknown separation;
empty limited pages; deterministic ties and bounds; strict inputs; real SessionStore
expiry/sign-out during delayed reads; zero extra native requests/storage changes.
Client strict DTO/selection/page binding, account disposal, aborted late replies and
late401 revocation. Node checks do not mount React; rendered acceptance stays pending.
For the later save phase add atomic dedupe races, changed source/lease/window refusals,
capacity recovery and lost-reply/cleanup/new-session durability tests before claiming
the rule implemented.
