# Operator incident request recovery — next bounded increment

CURRENT2026-10-25 02:31UTC: implemented/local-green by CODEX directly. The design
below is retained as the original plan; final contract, exact manifest, proof and
remaining acceptance are in incidents-request-recovery.md. It is no longer merely
a proposed next capability. No Claude dispatch or independent acceptance claimed.

DESIGN ONLY, CODEX DIRECT, NO CLAUDE2026-10-25. No incident request journal,
migration/API/UI or new incident proof is implemented by this document.

IncidentService.selection/apply/receipt/record and IncidentRepository currently
implement create/note/resolve with immutable record payloads, exact source/head/
target witness and current/final authority. Operator resolution never settles
health alerts or establishes component health or shared cause. Missing current
source may remain Unknown while a historical opening is still verified.

Actual existing bounds:100 incident heads/owner,1000global,100 ordinary timeline
revisions plus a reserved101st operator close per incident. This bounds positive
record duties at10100/owner and101000global. Proposed permanent accepted-request
bounds12500/owner and125000global provide finite failure margin. They must be
NONBLOCKING for creation/notes/especially101st close: at recording capacity consume
a valid original once and attempt the existing business action without a permanent
row, disclose incomplete history and preserve existing audit/receipts. Claim FK to
existing incident preview plus global1000pending derives<=102000 transient claims,
not a new receipt family or duty budget. Verify these source-derived values before
implementation; do not reuse the hard100 job-notice journal cap.

Use separate registration and existing atomic action transactions, full canonical
original hash, once-only claim, optional immutable original/time/owner history.
A later rollback retains recorded Unknown; registration/absence do not prove save
or non-save. No TTL/delete/reset/backfill/replay/consent restore/native action/
external send/global automatic gate. Owner-only storage exact read and explicit
20-position picker; correlate full target/action/revision/status/title/note/member
snapshot/created-expiry/requested/result times and result identity. Never reread
mutable source heads to reconstruct the historical original or infer shared cause.

First establish actual regression evidence for original-ticket ID/state/result/
two-minute lifetime/target/body and final expiry/backward clock in the current
IncidentService. Preserve current source/head selection and witness checks,
literal consent/CSRF/session binding/admission/final lease, supported unknown-source
operator close, and atomic incident head+immutable record+receipt. Receipt and
durable recovery must enforce full original/result identity; reading an exact
record must not invent current source evidence.

Manual restoration must perform no request or consent restore, refuse replacement
of another current incident action and preserve known-applied state. Unknown locks
only the current restored reference; no automatic after-reload gate. Keep candidate
selection, title/notes forms, timeline and separately read current detail honest.

Proposed minimal source/test manifest for implementation: backend/app/incidents/
models.py/service.py/store.py; new request_models.py/request_store.py/requests.py
and a small exact-binding helper if justified; app/api/incidents.py, storage/schema.py;
new migration0024 after locally verified0023 and unchanged prior preflight extraction;
new test_incident_requests.py, relevant existing migration-head tests only and
scripts/backend.py. Frontend api/incident-contract.ts/incidents.ts plus new request
projection/read module, existing incidents-controller.ts/IncidentsWorkspace.tsx/
IncidentPreview.tsx and a small manual request picker/controller; new synthetic
contract/controller/API tests. Feature/continuation/roadmap/status/security/DESIGN.
No unrelated native/governed administration change.

Required proof: actual incident create/note/101st resolve at full owner/global
recording limits, leaving underlying health rows unchanged; source missing/current
Unknown/historical verified distinctions; full original/result mismatch refusal;
registration loss commits no claim, later final lease/time loss retains Unknown
but rolls back head/event/receipt; fresh same-ID race/cancellation drain; cleanup/
new sign-in, cross-owner/corrupt/empty pages/final read revocation/no native reads;
physical0023 archive journal/claim/index/FK preservation and older/new duties refused
before first DDL/offline bind. Capacity/storage markers are count/preservation
fixtures, not public lifecycles. Node/source/type/build cannot accept mounted
forms/checkbox/focus/keyboard/StrictMode/responsive UI. Independent/native/optional
PostgreSQL/consolidated/full-product/deployment acceptance remains pending.
