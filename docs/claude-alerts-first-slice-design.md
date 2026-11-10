# First real alerts workflow — bounded design brief

CURRENT2026-10-24: CODEX fallback implemented the first local saved-health workflow
under actual Claude04:10UTC limit. This older candidate brief is historical design;
read alerts-saved-health.md and claude-alerts-saved-health-final-review.md for actual
policy/source/proof and the NEW independent review queue. No design-only acceptance
or complete alerts-engine/mounted/native/product acceptance is implied.

Prepared by CODEX while Claude is ACTUALLY limited until22:10UTC2026-10-23.
DESIGN ONLY, not an implemented alerts engine. After current queued independent
reviews and ordinary availability/no writer, NEW exact Opus5.5 High READ-ONLY
design through authorized signed-in first-party Claude Code. Freeze visible tree;
file read/search only, no commands/edits/tests/native/browser/server/fixture calls,
runtime artifacts or nested/external transfers. Return complete owned stdout.
Do not ask the human for a per-section progression gate.

Product specification section9 requires rules, dedup, maintenance, incidents/
timeline/notes and channels, preserving unknown evidence. Current code has no
alerts package. Chosen candidate first REAL end-to-end workflow: a verified
operator chooses an existing OWNED public Portal-health collection job, reviews
one narrowly defined local alert rule, explicitly evaluates that saved observation,
and sees durable private alert/in-app delivery/incident history. Evaluation must
make zero native calls, queue no collection and send no external notification.
A later scheduled evaluator can reuse it; don't add unattended evaluation now.

Repository evidence: HealthCollector returns serialized HealthOverview as a
JobOutcome result; its job succeeds even with known DOWN, and can fail with UNKNOWN
while retaining observed results. Job status therefore is NOT health evidence.
Its internal retry attempts are not three independent observations. Existing
JobRepository.owned(session, actor, id) and Jobs page use exact actor scope.
Inspect actual persisted result/lifecycle/ownership/retention before deciding the
integration. Do not infer accessibility from a known opaque job ID.

Challenge at least three alternatives: evaluating current native health on demand;
postprocessing every worker completion; evaluating an explicitly selected saved
owned observation. Prefer the third to establish a deterministic storage-only
boundary. A real usable slice must integrate persistence/API/small lazy UI and
meaningful tests; unused evaluator modules or disabled placeholder pages are not
delivery. The relatedItems11.4 wire gap does not block this work.

Candidate first rule: one fixed public endpoint's observed DOWN in three distinct
newer completed collection observations within a bounded recent window. Specify
exact chronology, age/future timestamps, ties/gaps/retention and configuration
changes. Repeated job IDs are idempotent, not additional failures. UNKNOWN/missing/
malformed evidence cannot count as DOWN or HEALTHY or automatically close an alert;
a failed job's retained valid observation may still matter. A later known recovery
needs explicit policy/newer evidence. Never equate endpoint reachability with
overall Enterprise health or cause. Preserve the selected historical evidence
time separately from evaluation/incident/note time. Reject raw caller samples,
arbitrary conditions/SQL/URLs/probe names/channels; no invented synthetic live data.

Design cohesive feature-specific rule/evidence/evaluation/alert/incident/storage
classes with closed Pydantic contracts. Actor/Portal isolation, current/final
session authority, CSRF/origin for local changes, exact current revisions,
bounded preview/confirm/enable/evaluate actions and audit are required. No native
admin grant can substitute for private record ownership. No implicit user/account
or investigated-subject impersonation. Propose bounded schema/migration/recovery
that fits Database.transaction/clock/current worker patterns without new frameworks.

Dedup must survive concurrent requests/restart: one saved observation processing
witness and one active alert per owner/rule/endpoint, atomic event+state+local
inbox/outbox record. Distinguish transaction success, local inbox delivery and
external delivery; never promise exactly-once external delivery. Real production
adapter can be private in-app inbox only; synthetic notification adapters are for
tests, SMTP/Teams/Slack remain unimplemented until a separate supported boundary.
No external channel editor or checkbox should imply a working channel.

Maintenance: bounded aware-UTC half-open windows scoped to this rule/endpoint,
explicit preview/confirmation/current revision. Suppress local notification events
under a precise policy while preserving observation/alert history and unknown
health. No automatic delayed send of old evidence when maintenance ends.
Incidents: explicit bounded selection of owned alerts, private notes/state/timeline;
manual grouping/resolution never proves shared cause or restored health. No auto
correlation dependency suppression without actual validated dependency evidence.

Propose caps/retention/privacy (no raw job/native body duplication, tokens, native
URLs, searched usernames or secret notes in trace summaries), safe plain/scalar
notes, current visibility, pagination and migration downgrade behavior. Keep
unknown/active alert history safe when evidence expires; do not silently delete
an active obligation or label it healthy. Record precise storage/cancellation/
late-session/clock rollback outcomes and recovery; no auto replay of local changes.

Minimal approved source manifest:
- AGENTS, Development, applicable Security, DESIGN and full spec section9;
  docs/completion-goal.md and current continuation for authority, not runtime data.
- backend/app/health/collector.py/models.py; operations/jobs.py/job_store.py/
  records.py/models.py/policy.py/runtime.py/worker.py/traces.py; core/clock.py,
  storage/database.py/schema.py and representative migration declarations only.
  api/operations.py/dependencies.py/auth.py; auth/store.py/service.py/browser.py
  for actor/lease/CSRF seams. No installed/environment runtime files.
- Synthetic tests tests/test_jobs.py/test_traces.py/test_storage.py/
  test_trace_cancellation.py and operations_support.py/necessary synthetic
  conftest; scripts/backend.py declaration. NEVER protected test_config.py source.
- frontend App.tsx/config/sections.ts; features/operations/CollectorJobsPage.tsx/
  CollectorJobList.tsx/OperationStatus.tsx/OperationsSessionBoundary.tsx; api/
  operations.ts/operations-types.ts/session-read.ts/auth.ts; existing governed
  controller/preview controls only as a comparison, not native authority to copy.
  Necessary auth context/cache and shared styles/tokens; corresponding Node tests.
Exclude secrets, real env/customer/runtime/DB/log/browser/session/profile/auth
data, ignored/outside-workspace/unrelated source. No new source transfer question
inside approved remaining-work boundary, no live action authorization inferred.

Deliver alternatives/chosen useful first boundary, exact observation/rule states,
storage/API/UI ownership, concurrency/recovery/retention invariants, migration and
synthetic test manifest plus implementation increments. Tests must exercise real
ASGI+SessionStore+isolatedSQLite and fake adapters: cross-owner/Portal, job-status
versus payload health, unknown/gaps/out-of-order/duplicate/clock boundaries,
concurrent evaluation, maintenance edges, rollback/cancellation/final session,
no-native/no-external-send and late-account UI disposal. Node checks do not mount
React. List broader rule sources/channels/scheduling/dependency-aware incidents
and real-environment acceptance as still owed.
