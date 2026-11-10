# Archive request recovery

CODEX DIRECT, NO CLAUDE2026-10-25 01:32UTC. Implemented/local-green across storage/
API/UI. Bounded incomplete history and manual restoration only. Independent/
mounted/native acceptance is pending.

## Behavior and limits

Existing explicit same-session/literaltrue/Origin/CSRF archive apply now registers
a valid original exactly once before its separate authoritative archive transaction.
The full original proposal is hashed in a receipt-lifetime owned claim. Permanent
owned request history is written while capacity allows. A later archive rollback
leaves that recorded request Unknown. Registration never proves a save or non-save.

Permanent history is bounded at2500/account and12500global. Recording capacity is
NONBLOCKING: existing archive/reopening remains available without new permanent
rows. Every successful archive moves at least one unarchived evaluation; existing
1000 archived evaluations/policy and10000global imply<=2000 positive archives/owner
across two policies and<=10000global. Claims are bounded by existing archive
receipts+pending intents (<=11000 derived), expire only with ordinary preview
cleanup, and add no receipt family or253000 shared-ticket duty. Permanent rows
have no source/receipt FK, TTL/delete/archive/reset/backfill. At-limit/legacy/
unreachable requests may be absent; absence404 never proves noncommit or unlocks
replay. Manual restoration is not a global cross-reload gate.

GET /api/alerts/archive/requests uses explicit20-position pages plus one
continuation witness; /requests/{id} reads one exact owned original. Reads use
storage only/current-final non-activity authority, no native/source collection.
Full original ID/probe/revision/time/event ordering/counts/protected opening/latest
references and matching immutable result are required. Corrupt result stays
Unknown/limited; corrupt original is withheld, including empty-with-next.

Archive apply/receipts now enforce original ticket ID/state/result/times/two-minute
lifetime, current full selected snapshot, final expiry/backward clock, full result
identity/count/time and final authority. Existing event-body/state witness,
protected active opening/latest event, shared revision/admission and atomic
membership/head/audit/receipt save remain. An archive never changes health or
removes an immutable event payload.

The lazy Alerts route has an explicit request picker/exact inspector/manual restore.
Both picker and confirmation disclose bounded incomplete tracking and continued
archive availability. Restoring a matching Unknown performs no read/save and
restores no consent; it locks the current archive and preserves other unresolved
references. Other current actions cannot be replaced and applied results cannot
regress. Fixed relative GETs, full DTO projection, before/after account checks,
safe errors/abort/late reply withholding remain.

The existing exact UTC microsecond helper is moved unchanged to
api/alert-contract-values.ts, re-exported from job-notice-contract.ts for existing
callers, and reused for archive lifetimes/result correlation. This avoids
millisecond rounding and a domain import cycle. No dependency/configuration/CSS/
native action/external send change.

0023 adds archive_requests and archive_request_claims/FK/owner index. Unchanged0022
preflight is extracted; old/new duty guards run before first downgrade DDL and
offline downgrade refuses before binding. No real installation migration occurs.

## Actual scoped manifest

Read/change only the task-necessary approved source and synthetic tests below.
The design-plan incident discussion did not authorize changing incident business
logic in this increment; its existing migration-head assertion alone advances.
Protected test_config.py SOURCE and all excluded runtime/customer/credential/
browser/session data, outside skills/source and live/native execution remain excluded.

- backend/app/alerts/archive.py
- backend/app/alerts/archive_models.py
- backend/app/alerts/archive_binding.py
- backend/app/alerts/archive_request_models.py
- backend/app/alerts/archive_request_store.py
- backend/app/alerts/archive_requests.py
- backend/app/api/alerts.py
- backend/app/storage/schema.py
- backend/migrations/versions/0022_maintenance_requests.py
- backend/migrations/versions/0023_archive_requests.py
- backend/tests/test_archive_requests.py
- backend/tests/test_saved_health_alerts.py
- backend/tests/test_alert_archives.py
- backend/tests/test_alert_maintenance.py
- backend/tests/test_alert_recovery.py
- backend/tests/test_incidents.py
- backend/tests/test_job_notices.py
- scripts/backend.py
- frontend/src/api/alert-archive-contract.ts
- frontend/src/api/archive-requests.ts
- frontend/src/features/alerts/archive-requests-controller.ts
- frontend/src/features/alerts/ArchiveRequests.tsx
- frontend/src/features/alerts/alerts-controller.ts
- frontend/src/features/alerts/AlertsPage.tsx
- frontend/src/features/alerts/AlertArchivePreview.tsx
- frontend/tests/archive-requests.test.ts
- docs/alerts-archive-request-recovery-plan.md
- docs/alerts-archive-request-recovery.md
- docs/continuation.md
- docs/roadmap.md
- docs/implementation-status.md
- docs/ai-guidance/Security-Checks.md
- DESIGN.md
- frontend/src/api/alert-contract-values.ts
- frontend/src/api/job-notice-contract.ts
- docs/incidents-request-recovery-plan.md

## Owned verification and review record

Actual old-production RED68d3fc TERMINAL1:3failed/2.33s, final expiry, backward
clock and changed proposalID all incorrectly200. Maxfail3 stopped before later
proposal variants and mismatched receipt. New original-ticket/full snapshot/
selection/protected-reference/result/time/final-clock guards correct these.
Existing body/state witness, protected active opening/latest evaluation, event
payloads and atomic membership/head/audit/receipt remain.0023 adds2tables/FK/index;
unchanged0022 preflight extracted before first downgrade DDL plus new duty/offline
guards. Physical0022 request/parent/claim/index/FK preserved. Seven old head22->23
expectations only; other old assertions and actual0022 offline test retained.

Initial hardening289/174.61s; formatter79fa67 caught new imports below functions,
no tests ran; corrected header then299/184.44s. Added explicit retained-Unknown/
fresh-concurrency/new-duty cases. FINAL formatter464635 then owned25463/40485e/
b0621e TERMINAL0:302backend/179.63s/Ruff67. Actual100 synthetic saved-health
evaluations -> full owner/global request history -> archive98, protect opening/
latest, preserve all100payloads -> next evaluation102 succeeds.2500/12500 rows are
count fixtures, not request lifecycles. Real SessionStore registration/save rollback,
clock rollback/expiry Unknown/no resend, cancellation drain/fresh same-ID race,
cleanup/FK cascade, ownership/new-session/corrupt/empty/final read revocation pass.
Physical duty markers are preservation fixtures, not public archive lifecycles.

Actual client REDd95558 TERMINAL1:425/424pass/1fail/1913.4728ms accepted120s+
1microsecond lifetime. Exact existing UTC helper moved unchanged to common
alert-contract-values.ts and re-exported for job callers; archive uses it without
rounding/import cycle. FINAL Node7121df TERMINAL0:431/1968.54ms; later copy-only
clarification, no logic/test change or settled Node rerun. Final lintd2ab60/
formatba25c5/types-build800d17 clear:main497.04kB/lazyAlerts126.68kB/reverse28.79kB/
no warning. DTO/restore/fixed GET/account/safe503+401/aborted late401 pass. Node
DOES NOT mount React/forms/checkbox/focus/keyboard/StrictMode/responsive behavior.
No old frontend test changed. Full changed/new production/runner/test/old-test
diffs self-reviewed, NOT independent acceptance. Slices overlap, NEVER sum;
unchanged491reference/89.22s retained. See alerts-archive-request-recovery.md.


The100-evaluation policies use existing production serialization of synthetic seeded
terminal health jobs through ASGI/migrated temporary SQLite, not new queued/live
collector execution. Unknown originals/correlation markers in preservation tests
are explicit physical fixtures. The new picker is not a complete attempt archive,
and it does not automatically block all new sessions/reloads. Its restore action
is deliberately manual and never replays an earlier action. Parent activation
behavior is unchanged. Restoring preserves existing page-held unresolved duties.
Existing private incident business behavior is unchanged; its separate request
journal remains a prepared design. Full roadmap6–13 and final consolidated proof
remain unfinished. No external skill or denied command/commit retry was used.
The initial ctx_compose file-as-root lookup emitted invalid archive.py\\ symbol-jail
diagnostics; no outside source or escalation was read. The actual approved source
was inspected through the normal guarded file reader.
