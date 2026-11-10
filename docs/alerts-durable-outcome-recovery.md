# Durable saved evaluation outcomes

CURRENT2026-10-24 19:45UTC: IMPLEMENTED / LOCAL-GREEN within the bounded positive
recovery scope below. CODEX direct implementation/self-review in English; NO
CLAUDE. Independent and mounted/native acceptance remain pending.

## Source finding and bounded design

Current evaluation receipts are session-bound and removed by existing expiry/day
cleanup. Immutable evaluation payloads survive, including archived events, but
they do not retain the original preview reference/proposal. Similar health
evidence or a missing receipt cannot prove which request committed.

For new evaluations, atomically retain the original preview ID and its existing
safe public proposal JSON on the immutable evaluation row beside the unchanged
event payload. No session/auth reference, private job witness, credential or
native response enters this correlation. Migration0018 adds nullable columns
and a unique preview-ID index; legacy payloads/IDs stay unchanged and are not
guessed/backfilled. Downgrade preflights both correlation and older duties before
any DDL; offline downgrade refuses.

A storage-only owned read can then reconstruct an applied Preview from the exact
durable pair, validating event row identity, proposal/evidence/outcome, next
revision, maintenance suppression and the two-minute half-open commit window.
A missing/malformed/unlinked record never proves failure or noncommit.
Legacy unlinked events remain visible in ordinary history. Older receipt cleanup
does not remove new durable correlations; history archive preserves them.

Provide an explicit owner-only20-event page (including archived rows), bounded by
the existing111000 maximum retained+archived evaluations. Empty/limited pages can
still have next. A read-only picker/direct reference check shows confirmed saved
outcomes after reload/new sign-in. No automatic polling, POST, replay, apply action,
restored consent, new collection or external send. Existing unknown preview may
resolve only after an explicit exact durable read matches its original proposal;
otherwise its lock/evidence remain.

This is durable positive outcome recovery. Uncommitted/unknown attempts are not
made into invented failures or permanent server-side intent records. Durable
unresolved-attempt journaling beyond existing retained previews remains a
separate gap.

## Minimal implementation manifest

- backend/app/alerts/recovery.py
- backend/app/alerts/recovery_models.py
- backend/app/alerts/service.py
- backend/app/alerts/store.py
- backend/app/storage/schema.py
- backend/migrations/versions/0018_alert_outcome_recovery.py
- backend/app/api/alerts.py
- backend/tests/test_alert_recovery.py
- backend/tests/test_saved_health_alerts.py
- backend/tests/test_alert_archives.py
- backend/tests/test_alert_maintenance.py
- backend/tests/test_incidents.py
- scripts/backend.py
- frontend/src/api/alert-records.ts
- frontend/src/features/alerts/alert-records-controller.ts
- frontend/src/features/alerts/AlertRecords.tsx
- frontend/src/features/alerts/alerts-controller.ts
- frontend/src/features/alerts/AlertPreview.tsx
- frontend/src/features/alerts/AlertsPage.tsx
- frontend/tests/alert-records.test.ts
- docs/alerts-durable-outcome-recovery.md
- docs/continuation.md
- docs/roadmap.md
- docs/implementation-status.md
- docs/ai-guidance/Security-Checks.md
- DESIGN.md

Read-only support: approved synthetic saved-health/operation helpers, current
migration17/schema/clock/lease/storage patterns, alert response parser and project
development/security/DESIGN/specification guidance. Protected test_config.py
source, ignored/runtime artifacts, real databases, credentials and outside-workspace
source remain excluded. Existing external skill/tool/command/commit denials hold.

## Local proof and exact limits — 2026-10-24 19:45UTC

The implementation follows the design above. For new evaluation commits only, the
existing event insert contains both correlation columns in the same transaction
as head/event/inbox/receipt state. No extra correlation rows or counter resets;
the existing111000 maximum retained+archived evaluation rows bounds their lifetime.
No original event JSON is rewritten. Legacy rows receive NULL correlation, not an
invented preview. Closed immutable rows refuse correlation-losing downgrade too.

Routes: GET /api/alerts/records?start=0 and GET /api/alerts/records/{preview_id}.
Each page examines20 owner-scoped events and may be empty/limited with next.
Direct malformed correlation returns a fixed409; absent correlation404 never
means no commit. No session reference/witness/native payload is returned.
The record reads retain the existing Reader boundary, do not extend activity or
contact Portal, and confirm current/final lease. Query parameters are closed.
Client responses are allowlisted through the full applied-preview validator and
before/after account checks. The original uncertain preview additionally binds
its exact public window and normalized full evidence before clearing its lock.
New sign-in gets only its owner's records. Old session-bound apply/receipt rules
are unchanged; the new read does not authorize replaying an old preview.

CURRENT2026-10-24 19:45UTC — CODEX DIRECT, NO CLAUDE; English communication.
Durable positive evaluation outcome recovery is implemented/local-green across
storage/API/UI. New committed events atomically retain their original public
preview ID/proposal beside the unchanged immutable event payload. Owner-only,
storage-only exact read and20-event explicit picker survive receipt cleanup,
archive and new sign-in. Missing/legacy/unlinked/corrupt records stay unknown;
no backfill guess, noncommit inference, native read, POST replay or consent restore.
Current unknown preview resolves only from an explicit bound saved record with
the same original window/full evidence/proposal. New schema0018 adds2nullable
columns/unique preview-ID index, preserves prior payloads and preflights older
duties/correlation loss before downgrade DDL; offline downgrade refuses.

Initial backend owned45092/b41cb0 TERMINAL1:3failed/63passed/63.79s exposed
preflight reason ordering and an old-schema fixture selecting new columns.
Next56815/c46765 TERMINAL1:1failed/197passed/106.91s found the second legacy
column fixture. Corrected production preflight order and explicit old physical
columns, retaining all old preservation assertions; five current-head17->18
expectations updated. Then201/111.71s. FINAL owned10071/56e42d TERMINAL0:
204backend/111.90s/Ruff32 after formatter1aeb19. Actual cleanup/new sign-in/archive,
ownership/closed paging/no native/activity extension, delayed read revoked by
real SessionStore sign-out, empty limited pages, strict corrupt-pair refusal,
physical0017 payload preservation/new index and offline/before-DDL refusal pass.
20legacy page rows and physical legacy payload markers are SQL fixtures, not
public evaluation lifecycles.

Client setup186b5a failed1/386pass because a new mock used .restore instead of
.mock.restore; final late401 branch had not executed yet. After setup correction
387/1839.3669ms. Actual intermediate guard RED83fffb TERMINAL1:
387/386pass/1fail/1826.8875ms accepted a shifted window before the new exact
guard; the later full-evidence loop variant is final-green only. FINAL7bc0d2
TERMINAL0:387frontend/1871.5943ms. Lint e805fc/format ca8a8e/types-build c88c2b
clear; main497.04kB/lazyAlerts69.76kB/reverse28.79kB/no warning. Final wording
separates a committed save from Unknown health. Node does not mount JSX/focus/
forms/StrictMode/responsive behavior. Full changed/new source, runner and old-test
diffs self-reviewed; self-review is not independent acceptance.

All source/tests/docs SAVED/STAGED; prior491reference/89.22s retained without
settled rerun. Slices overlap, NEVER sum. Durable positive recovery/picker is done
locally, but permanent unresolved-attempt journaling beyond retained previews is
NOT implemented; old8 local unknown refs remain page-held. Other rules/sources/
dependency dedup/scheduling/synthetic adapters and broader6–13 remain unfinished.
No independent/mounted/native/consolidated/full-product/deployment acceptance.
See alerts-durable-outcome-recovery.md. No Claude dispatch or denied commit retry.


All new source and complete existing diffs were self-reviewed. Old test changes
are five current-head version expectations plus two physical-old-schema column
selections that still compare every column actually present before migration.
No old preservation/refusal assertion was deleted or relaxed. New feature cases
were not run against a restored pre-feature tree; no whole-feature old-tree red
is claimed. The one concrete client guard counterexample above ran against the
intermediate implementation before that guard correction. The final Node run
precedes only the last explanatory text change; final type/build includes it.

Native/API live execution, mounted UI and independent review remain unapproved/
pending. Durable uncommitted-attempt journals, older missing correlation recovery,
and automatic reconciliation are not claimed. No browser/server/fixture launch,
external send, deployment, paid/reset usage, Claude or unapproved source access.

## Original planned proof (historical checklist; evidence and limits above)


Actual-route new outcome after receipt cleanup/new sign-in/archive; ownership and
Portal binding; no native requests/activity extension; strict closed paging/ref;
real final-authority rollback; cancellation drain and competing previews; corrupt
or unlinked data stays unknown; immutable payload and physical0017 duty preservation;
all older downgrade refusals occur before new DDL. Client allowlist/proposal
matching, explicit pages, unknown404, consent/no-replay and late account abort.
Node/source proof is not mounted/native or independent acceptance.

Do not rerun settled reference491 checks for this unrelated alert slice.
Do not replace independent acceptance with self-review. Preserve every earlier
saved/staged checkpoint and no denied commit retry.
