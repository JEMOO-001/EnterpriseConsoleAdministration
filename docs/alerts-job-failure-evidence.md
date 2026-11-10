# Private saved job failure evidence

CODEX DIRECT, NO CLAUDE. Implemented/local-green2026-10-24.
This is a usable read-only review of retained failed collection jobs. Notification
rules for failed jobs, persistent dedupe and their own maintenance/save workflow
remain unfinished; this increment does not claim that rule implemented.

## Scope and user workflow

The private Alerts route now has an explicit Saved job failures section. Load,
previous and older controls read only the asking operator's retained records.
Nothing is fetched by this section on mount or by a timer. A matched failed trace
has a fixed Console trace link; missing or inconsistent trace evidence stays
unknown while a valid historical job failure remains visible.

The source is the four actual registered collector kinds: portal_health,
enterprise_inventory, monitoring_collection and metric_collection. Failed,
cancelled, interrupted and succeeded are separate job outcomes. A successful
collector that observed Down is not a failed-job candidate; a failed collection
with Unknown health is not reinterpreted as component Down. No bulk/native
administration support, common cause or current whole-environment health is inferred.

## API and evidence boundaries

`GET /api/alerts/job-failures?start=0` is owner-only and storage-only.
start is0..10000 aligned to20; unknown/duplicate selectors refuse. Each SQL result
returns at most21 rows:20 examined positions and one continuation witness.
Ordering is finish time descending (nulls last), then ID descending. The client
also checks exact page binding, distinct IDs, ordering, counts, microsecond UTC
chronology, strict flags and full-page continuation witnesses.

Only minimal job/trace metadata is selected. No result JSON, job message, trace
summary, step body or secret is loaded into this response. SQL binds the canonical
Portal and exact actor independently for both the job and the optional trace.
A linked trace must have a valid ID, matching jobs.<kind> operation, failed status,
the exact job ID and the exact start/finish timestamps. A foreign or missing trace
reveals no trace ID. A malformed/unmatched trace cannot erase a separately valid
job failure.

Unknown kinds and unusable/future job metadata consume their examined position,
are withheld and set limited. Empty limited pages may still have next_start.
The last bounded page stops after10020 positions and declares at_limit if more
rows were observed. Offset pages can move as retained source jobs change or are
pruned; this is not an immutable snapshot, global total or completeness claim.

The existing Reader dependency enforces the signed-in account without extending
idle activity. Current/final lease checks occur inside and after the transaction
and at route return. The browser verifies account context before/after the fixed
GET, discards extra fields, clears earlier evidence on replacement/disposal and
withholds aborted late replies. Genuine401 keeps shared account recovery.
Arbitrary failure-endpoint gateway detail and malformed successful body errors
are replaced with a fixed message while preserving HTTP refusal status. No GET
response authorizes a retry or later write.

## Concrete implementation manifest

New backend:
- backend/app/alerts/job_failure_models.py
- backend/app/alerts/job_failure_store.py
- backend/app/alerts/job_failures.py
- backend/tests/test_alert_job_failures.py

Existing backend: backend/app/alerts/service.py, backend/app/api/alerts.py and
scripts/backend.py (existing saved-health-alerts fixed slice).

New frontend: frontend/src/api/job-failures.ts,
frontend/src/features/alerts/job-failures-controller.ts and JobFailures.tsx,
frontend/tests/job-failures.test.ts. Existing AlertsPage.tsx adds the component
directly inside the existing lazy route. Existing styles are reused.
No schema/migration, source-index, retention, job dispatch, configuration,
native-action, provider/account or dependency change.

## Actual verification and corrections

Worker classification was fixed first; see job-deadline-evidence.md for its
actual old-production3-failure proof and208/111.07s checkpoint.

New failure-review checks initially owned33501/cabc7b TERMINAL1:
**2failed/211passed/115.74s**. Both failures were new test assumptions: SessionRecord
uses identity.username, and an anonymous operator is refused403, not401.
The first fixture was corrected. A second run owned57438/63d826 TERMINAL1:
**1failed/212passed/114.95s** showed that creating an anonymous session still
correctly returns403. Source inspection confirmed the established policy:
anonymous403 SIGN_IN_REQUIRED, unknown/ended session401. The new test now checks
both exact cases without changing auth production behavior. The later10021-row
inspection-cap branch had not executed before this fixture correction.

Final backend formatter9423aa TERMINAL0,38unchanged.
**FINAL owned82561/c49319/b45989 TERMINAL0:213passed/115.27s**, Ruff/format38clear.
Actual tests use queued real collectors and real ASGI on migrated temporary
SQLite, covering failed-Unknown versus succeeded-Down, readonly job/trace SQL
equality, owner/case/Portal isolation, safe projection, missing/contradictory/
malformed trace evidence, future-time withholding, empty limited paging, strict
inputs, actual10000-offset cap and real SessionStore sign-out during a delayed
read plus new-sign-in recovery. The20unknown and10021count rows are direct
synthetic SQL fixtures, not public collector lifecycles.

Initial client392/1856.4634ms was followed by a source-review regression:
82f130 TERMINAL1 **392tests/391pass/1fail/1823.9781ms** accepted a continuation from
a page with fewer than20examined rows. Fixed the client and matching server DTO
guard; later fields in that matrix are final-green only. Then392/1996.8189ms.
Privacy regression a359bd TERMINAL1 **393tests/392pass/1fail/1802.3024ms** reproduced
arbitrary503 gateway detail reaching the reader. The loop stopped there; its
malformed200-body variant is final-green only. The scoped fixed-message catch
preserves401 status recovery and abort behavior without changing shared clients.

**FINAL57e708 TERMINAL0:393frontend/1804.5474ms**; linte6de33/format026d51/
types-build209174 clear. Main497.04kB/lazyAlerts75.97kB/reverse28.79kB, no warning.
Meaningful client cases cover bounded allowlist/chronology/trace pairing, fixed
GET/account checks, HTTP401 recovery, gateway/body privacy, no mount read,
disposal/reactivation with late replies and failed/wrong-page replacement.
Node tests do not mount React, forms, focus, keyboard, StrictMode or responsive UI.

Full production/new-file/runner/new-test and existing-file diffs were self-reviewed.
No existing backend/frontend test source/assertion changed in this increment.
The213/208/204backend slices overlap;393/392/387frontend slices overlap. Never sum.

## Remaining acceptance and implementation

No independent acceptance substitution, mounted/native execution, consolidated
security/full-product or deployment acceptance. Optional PostgreSQL concurrency
and exact rendered behavior remain unverified.

Implement the later explicit private notice transition under alerts-job-failure-plan.md:
choose a current candidate, preview, literal confirmation, atomic dedupe/owned audit/
receipt/outcome recovery and recheck. Establish separately scoped job-kind maintenance
and capacity duties from actual storage before fixing bounds. The existing public
health policies/maintenance remain separate. Other sources, scheduling, synthetic
external adapters, dependency dedupe and the broader roadmap remain unfinished.
