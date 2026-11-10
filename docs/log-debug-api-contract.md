# Governed temporary logging API contract

Status: API/service verified locally on 2026-10-15; focused313 tests and full backend
3140 tests passed,13 environment skips,one existing warning; Ruff/formatting and
independent review clear. Frontend88 tests, zero-warning lint, formatting, TypeScript
and production build passed; source review clear. Mounted/native11.4/live checks remain pending.
The feature and worker default disabled. Do not expose private storage
models, restoration, cleanup, retry or uncertain-settlement capabilities to the browser.

| Route | Existing boundary | Fixed input and result |
|---|---|---|
| POST /api/monitoring/log-debug/previews | Changer | Source alias only; safe preview |
| POST /api/monitoring/log-debug/{id}/apply | Changer | Strict empty JSON; single-use explicit apply |
| GET /api/monitoring/log-debug/{id} | Reader | Owner-scoped saved status; no native contact |
| POST /api/monitoring/log-debug/{id}/recheck | Changer | Strict empty JSON; fresh read, never native edit |

Reuse configured monitoring sources, bounded request_body parsing, record_id, current
session/CSRF/origin checks and uniform not-found ownership refusals. Status reads do
not extend sessions or require new-action enablement. Recheck initially requires the
original session; a later login may read owned status while backend recovery remains
independent. No arbitrary URL, credentials, directory, level, duration or source override
is browser input. FINE and 900 seconds are fixed. Record explicit safe traces for
preview/apply/recheck with allowlisted operation and endpoint names; status creates no trace.

## Composition and admission

Use a request-scoped orchestration service and explicit public models with routes
limited to authentication/input/orchestration. Build one InventoryClient from the
verified mutation lease and existing trusted Portal, referer, HTTP and semaphore.
Inspection, native authority and writer must retain the same credential owner, with
admission.confirm(inspection, client=client). Avoid combining independently resolved
SignedInServices and mutation leases. Use the confirmed backend-only SessionLease accessor
for its existing SHA-256 session key; never accept or expose a cookie, token or digest.

Preview requires current canonical source/Portal, exact LogDebugAuthority grant,
live original session, complete private baseline, fresh native administrator authority,
and active separately configured recovery. Return only ID, source, times, previous/FINE
levels, fixed window, safe retention/error-count facts and fixed impact/preservation text.
No native path/digest, witness, target URL, session reference or secret reaches responses.

Worker status alone is not active admission: add require_ready() checking current
worker opt-in and same Portal/recovery configuration, owned loop task alive and not
stopping. Repeat this fence throughout original admission. New-action disable/grants
must remain independent of recovery execution.

Apply owner-loads the preview and requires its original opaque session reference.
Recheck current grants, source, baseline, native authority and recovery configuration;
separately verify the recovery account's native authority with its own client. Since
reserve samples its 900-second deadline after SQL waiting, budget recovery expiry
against preview.expires_at + WINDOW_SECONDS, then apply the existing additional
120-second headroom. A pre-wait now+900 check is insufficient. Repeat current
configuration/credential fences around reservation and the final send boundary.

Reserve atomically checks drift/expiry/overlap. The writer commits intent and sends
one fixed native POST without retry. Use the established synchronous final-send guard
pattern where needed. After a reported request, obtain a strictly later fresh read
and reconcile; acknowledgement alone is not application proof. Admission/session/
storage loss must preserve durable obligations rather than return invented success.

## Public status must retain uncertainty

Use the bounded owner-scoped projection of action, original/restoration intent/outcome,
latest evidence and recovery-check facts. Never dump LogDebugRecord. State active
can mean FINE was observed while a request remains unknown; include attempt certainty
and manual-required separately. Include deadline/overdue and evidence time/code.
Generic level_conflict does not persist the observed native level: return unknown
unless that value is actually available. An explicit recheck may return its fresh value.
Unknown or unrecorded native attempts remain locked; recheck never proves their completion.

Pending original/restoration dispatch is not immediately a manual-attention alarm;
an elapsed restore deadline or explicit unknown outcome is. Older pre-intent check
budgets can become unschedulable after a manual evidence update: status then requires
attention and withholds a retry time without changing durable scheduling. Settled
restoration attempts retain their valid read-only recheck schedule where older budgets
are accepted. Status timestamps describe saved evidence, never a fresh native read.

Explicit action traces use the original mutation lease and allowlisted names. Native
edit failures and crash-recovered open edit steps direct the operator to saved status,
not a repeated edit. A completed trace/HTTP exchange is not native application proof.

## Required local evidence

Verify default-off and zero anonymous/CLI fallback; origin/CSRF/body/extras/IDOR/session
switch/expiry refusals; stopped/missing worker and absent/shared/rotated/short-lived
recovery rejection; grant/source/native authority drift; real synthetic Portal/Server
transport field preservation and correct body-only credential; preview expiry after
SQL wait, replay and concurrent aliases/operators; timeout/cancellation uncertainty;
owner status after login/disable and session-neutral reads; no recheck during active
attempt or settlement of unknown work. Responses, traces and errors must exclude
all private fields and upstream text. No live Portal mutation is authorized by this contract.
