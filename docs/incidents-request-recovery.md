# Operator incident request recovery

CODEX DIRECT, NO CLAUDE2026-10-25 02:31UTC. Storage/API/UI implemented/local-green.
Bounded manual recovery only; independent/mounted/native proof
remains pending. Operator resolution never settles health alerts or proves cause.

## Contract

A valid original same-session/literaltrue/Origin/CSRF incident action is consumed
once in a separate admission transaction before the existing atomic incident save.
A receipt-FK claim hashes the complete original; immutable original request history
is also saved while capacity allows. Registration never proves commit/noncommit;
a later save rollback preserves recorded Unknown. Repeats refuse before re-entry.
No replay/consent restoration/source reconstruction or automatic cross-reload gate.

Permanent tracking12500/owner and125000global is NONBLOCKING for create/note/resolve,
including the reserved101st operator close. Existing100incidents/owner/1000global/
101event bounds imply<=10100/owner/101000global positive duties. Receipt-lifetime
claims<=102000 derive from existing incident receipts/pending previews; no new
receipt family or253000 shared-ticket duty increase. Existing preview cleanup
cascades claims only. Permanent originals have no source/receipt FK, TTL/delete/
archive/reset/backfill; failed requests can use the finite failure margin first,
and at-cap/older/unreachable requests can remain absent. Both confirmation and
picker disclose incomplete history and continued business-action availability.

Owner-only GET /api/incidents/requests uses explicit20-position pages plus one
continuation; /requests/{id} reads an exact original. No source/head reread to
reconstruct historical members. Strict full ID/target/action/revision/status/title/
note/member snapshot/time/outcome correlation required. Corrupt links stay Unknown/
limited; corrupt originals withheld with honest empty continuation. Missing404
never proves noncommit. Read authority is current/final and non-activity.

IncidentService now validates original ID/state/result/ticket times/two-minute
lifetime, coherent plain title/note/member metadata and final expiry/backward clock.
Unknown current head may coexist with a verified historical opening; missing
source remains Unknown and an existing incident can still close without invented
evidence. Existing source/head/target witness, chosen membership and revision/
capacity/current-final lease/atomic incident-head+immutable-event+receipt guards
remain. No underlying health row/native system/external notification is changed.

The lazy Alerts incident workspace adds a small explicit picker/exact inspector.
Manual restoration sends nothing and restores no consent. Unknown becomes the
locked current matching action; another current action cannot be replaced and
known applied state cannot regress. Historical members are labelled original
request snapshots; current incident/health must be read separately. Existing
workspace activation behavior remains; the new picker has no mount read/poll.

Frontend uses the shared exact UTC microsecond helper for original/result binding
and member chronology; full typed projection, fixed relative GETs, before/after
account context, safe errors and abort/late401 guards. No CSS/dependency/config
change. Node/controller/type/build checks do not mount forms/focus/keyboard/
checkbox/StrictMode/responsive behavior.

0024 adds incident_requests/incident_request_claims/FK/owner index; unchanged0023
preflight is extracted before first downgrade DDL, plus new duty/offline guards.
No real-installation migration. Existing old schema payloads stay unchanged.

## Verification and limits — 2026-10-25 02:31UTC

Actual old-production regression d7ae57 TERMINAL1:3failed/2.26s: final expiry,
backward clock and expired original state incorrectly saved200. Maxfail3 stopped
before mismatched-receipt execution. No old-tree red claim for the new journal or
later receipt/member variants. Frontend9c7dd6 TERMINAL1:432tests/431pass/1fail/
2565.0631ms accepted a two-minute-plus-one-microsecond lifetime; later variants
are final-green only.

FINAL approved saved-health-alerts runner: formatter56710f exit0, then owned9369/
9d4392/9836b7 TERMINAL0:319backend/194.13s/Ruff73. Intermediate306/183.19s and
317/198.04s are overlapping historical slices, never a unique-test sum. Actual
synthetic saved opening/ASGI/migrated SQLite tests cover create+99notes+reserved
101st close at full owner/global history, continued business actions/no new
permanent rows, unchanged health SQL and no replay.12500/125000 cap rows are SQL
count fixtures, not public request lifecycles. Source pruning/receipt cleanup/
claim cascade/new sign-in, corrupt links and originals, empty limited pages,
owner/Portal isolation, real SessionStore registration/save rollback/final-read
revocation, final clock/expiry retained Unknown, fresh same-ID race/cancellation
drain and physical0023 payload/index/FK preservation/new-old duty refusal before
DDL/offline bind pass. Physical duty markers are preservation fixtures.

Seven old schema-head expectations0023->0024 only; all other old assertions and
actual0023 offline test retained. Full new/changed production/migration/runner/
test and old-test diffs reviewed by CODEX. No assertion weakened, protected
test_config.py SOURCE not inspected. Self-review is not independent acceptance.

FINAL Node326ace TERMINAL0:439/1910.8903ms; lint7ed74a, formatc1efc5 and
types-build57c893 clear. Main497.04kB/lazyAlerts134.40kB/reverse28.79kB/no warning.
Typed original/outcome/time/page bounds, restore/no replay/known-applied integrity,
actual fixed GET/account context/safe503+401/aborted late401 pass. No old frontend
test changed. Node does NOT mount React/forms/checkbox/focus/keyboard/StrictMode/
responsive UI. No settled491reference/89.22s rerun. Independent/mounted/native11.4/
optional PostgreSQL concurrency/consolidated/full-product/deployment acceptance
remains pending. Step9 and broader6–13 stay unfinished.

The next saved certificate source preflight is DESIGN ONLY in
alerts-saved-certificate-evidence-plan.md. Job result contains a snapshot link;
exact owned job/snapshot/report correlation is required before implementing an
evidence reader. No latest-snapshot substitution/native collection/notification
implementation or corresponding proof is claimed.

## Actual scoped manifest

Task-necessary approved project source/synthetic tests only:
- backend/app/incidents/service.py
- backend/app/incidents/binding.py
- backend/app/incidents/request_models.py
- backend/app/incidents/request_store.py
- backend/app/incidents/requests.py
- backend/app/api/incidents.py
- backend/app/storage/schema.py
- backend/migrations/versions/0023_archive_requests.py
- backend/migrations/versions/0024_incident_requests.py
- backend/tests/test_incident_requests.py
- backend/tests/test_saved_health_alerts.py
- backend/tests/test_alert_archives.py
- backend/tests/test_alert_maintenance.py
- backend/tests/test_alert_recovery.py
- backend/tests/test_incidents.py
- backend/tests/test_job_notices.py
- scripts/backend.py
- frontend/src/api/incident-contract.ts
- frontend/src/api/incident-requests.ts
- frontend/src/features/incidents/incident-requests-controller.ts
- frontend/src/features/incidents/IncidentRequests.tsx
- frontend/src/features/incidents/incidents-controller.ts
- frontend/src/features/incidents/IncidentsWorkspace.tsx
- frontend/src/features/incidents/IncidentPreview.tsx
- frontend/tests/incident-requests.test.ts
- docs/incidents-request-recovery-plan.md
- docs/incidents-request-recovery.md
- docs/continuation.md
- docs/roadmap.md
- docs/implementation-status.md
- docs/ai-guidance/Security-Checks.md
- DESIGN.md
- docs/alerts-saved-certificate-evidence-plan.md

The next certificate evidence preflight read only inventory/models.py/service.py/
collector.py/snapshots.py/certificate_expiry.py/gateway_certificate.py; its design
does not implement or accept a certificate alert. Protected test_config.py SOURCE,
excluded runtime/customer/credential/browser/session data, outside skills/source,
live/native actions/external sends/browser-server launches/Claude/subagents/paid
usage and denied commit retries remain excluded.
