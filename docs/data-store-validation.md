# Data Store validation

Explicit, governed requests that ask one configured ArcGIS Server to validate its data
registrations or one configured Data Store machine. Disabled by default. Implemented and
tested locally against synthetic peers only; native 11.4 acceptance on a real Server is
pending for every operation and store kind.

## What it does

Two fixed native operations, each sent at most once per confirmed preview, to the
configured Server administrator root with a fresh Server-scoped token in the form body:

| Operation | Native request | Evidence retained |
|---|---|---|
| Validate every registration | `POST data/validateAllDataItems` | Acknowledgement only. The Server checks every registered item from each site node; no per-item or per-machine evidence is kept. |
| Validate one machine | `POST data/items/{root}/{item}/machines/{machine}/validate` | Acknowledgement, the selected machine's association and closed-vocabulary facts, and store/cluster facts only when the machine is uniquely associated. |

Roots come from the operator-declared kind, using the documented Windows 11.4 mapping:
relational → `enterpriseDatabases`; tile cache, spatiotemporal and graph →
`nosqlDatabases`; object → `cloudStores`. The kind is a configuration declaration, not
discovered topology.

Read-only inventory never sends these requests. It may still send its existing
federation-validation reads.

## Configuration

All settings are backend-only (`.env`; see `.env.example`):

- `CONSOLE_DATA_VALIDATION_ENABLED` (default `false`).
- `CONSOLE_DATA_VALIDATION_GRANTS`: exact Portal URL, case-sensitive verified username,
  configured Server alias and operation (`validate_all` or `machine`).
- `CONSOLE_DATA_VALIDATION_MACHINES`: up to 32 selectors with an alias, label, Server
  alias, declared kind, item name and machine name. Item and machine names must be plain
  ASCII path segments (letters, digits, `_`, `.`, `-`, no `..`). They are never returned
  to the browser or stored.

The `migrate` command creates the `data_validation_actions` table (revision 0011) and adds its
recorded display-label columns (revision 0012, additive and nullable). Actions saved before
0012 keep no labels and are shown as "Label not recorded" with their alias; labels are never
backfilled from current configuration.

## Routes

All under `/api/inventory/data-validation`, signed-in only, no query parameters:

| Route | Access | Purpose |
|---|---|---|
| `GET /options` | read | Granted Servers and selectors from configuration (labels, aliases, declared kind). No native contact. |
| `GET` at the base path | read | The operator's 20 newest saved actions. No native contact. |
| `GET /{id}` | read | One saved action of the same operator. No native contact. |
| `POST /previews` | origin + CSRF | `{operation, source, selector}`; fresh admission, no validation POST. |
| `POST /{id}/apply` | origin + CSRF, original session | `{}`; at most one fixed POST. |

There is no recheck, retry, settlement, result-read or rollback route.

## Workflow

1. **Options and history** read configuration and the operator's own saved actions only.
2. **Preview** checks the Console grant and fresh native authority (below), then saves a
   private 120-second preview with the configured Server and selector labels shown to the
   operator at that time. No validation request is sent; native authority reads and a
   Server-token exchange still occur. Changing the operation or target, reading saved
   status or refreshing targets/history drops the open preview and its consent. Target
   refresh cancels a pending preview and blocks new preview/apply requests until it ends;
   saved-status hydration and an already-started apply retain their own outcomes.
3. **Apply** (after a separate confirmation) consumes the preview once with a durable
   claim, repeats native admission, commits a request intent, passes a final send check
   and sends one POST. The browser consumes consent before any request; no error restores
   it, and the result must describe exactly the previewed operation, Server, selector and
   kind. Another run always needs a fresh preview and confirmation. Browser navigation to
   another saved reference while a request is running never aborts it or clears its warning;
   only the latest requested view opens after it finishes. After a request the page waits for
   any earlier history load and then reads the operator's private history again, so the new
   run can be reopened.
4. **Saved status** is readable by the same verified operator after re-sign-in, after the
   feature is disabled and after a source is retired. It never contacts a native source.

## Authority

Each preview and apply requires, at that moment:

- Feature enabled and an exact Console grant for the operator, Server and operation.
- The original session (apply refuses a different session), configured origin and CSRF.
- A current built-in `org_admin`, enabled, in the same organization. Esri reports custom
  administrative roles as `role: org_admin` plus a `roleId`, so any present non-empty or
  malformed `roleId` refuses; only an absent, null or empty `roleId` is the default role.
- Exactly one current federation registration of the configured Server across the
  whole bounded listing (at most 100 rows; malformed rows, duplicate IDs or another row
  naming the same administrative site refuse admission), and Server ownership by this
  Portal.
- For one machine: a `findItems` listing (at most 256 rows) with exactly one row whose
  `path` equals `/{root}/{item}`, unique paths (case-insensitive) and IDs across the whole
  listing, and `info.isManaged` exactly `true`. This verifies a current managed
  registration only, not that it is an ArcGIS Data Store, its kind or its machines. The
  raw item, `info` and connection string never leave the request.

The final send check also requires native admission to be less than 15 seconds old by
wall clock and monotonic clock. It is applied only before sending, never to the response.
Whole-request limits: native admission45s, validation POST60s, route150s. Only the
two fixed validation POSTs receive the request-local60s HTTPX transport timeout as
well as the60s async deadline covering the gate, intent and response. Other inventory
reads/exchanges keep their existing12s async deadline and configured transport defaults;
the shared client is unchanged. A timeout does not establish an exact elapsed duration
or whether the Server started or completed the request.

## Durable states and what they mean

| State | Meaning |
|---|---|
| `preview` | Validation not requested. Expires after 120 s. |
| `claimed` | Apply started. A claim older than 120 s that no other write has fenced is shown as unresolved: no request intent is recorded and the outcome is not established. |
| `abandoned` | Ended before any request intent. This Console's send path requires an intent, so it did not send. |
| `intent_recorded` | Intent time only, not proof that bytes left. After 120 s without a saved outcome: outcome not established; the Server may have run, or may still be running, the validation. |
| `settled` | One saved outcome (below). |

Outcomes: `response_admitted` (a 200 response, projected), `native_error` (integer code
only), `refused` (HTTP 401/403/404 or ArcGIS 403/498/499; an in-body ArcGIS code is shown
separately from its HTTP status), `fence_refused` (the final send check did not pass: it was
refused, or the request was interrupted before it; either way the request was not opened) and `unknown` (timeout, connection, redirect or
other HTTP response, invalid or oversized body, cancellation, or a response withheld
because the session or authority ended). `send_fence: passed` means only that the Console
passed its last local check before opening the request. Refusals, errors and
acknowledgements are response evidence. They do not prove that every check ran, that work
did not run, that it finished or that the store is healthy.

Claims and intents re-check the current session, Console grant and configuration, and the
claim's own wall-clock and monotonic lifetime before reservation and immediately before
commit, after awaited SQL. Their private receipts are kept even if the request is
interrupted after the commit. `observed_at` is the instant the Console admitted the response,
taken when the client returned, not the later storage time. If the Console clock moves
backwards, nothing is reordered or clamped: a preview is refused, a claim or intent stays
visibly unresolved, or the outcome is saved as `unknown` with reason `clock_changed` and no
facts. A rewind between the response observation and its storage leaves the intent visibly
unresolved with no facts; there is no second settlement attempt.

Cancellation, process shutdown signals and an ended session are recorded best-effort and then
propagated; they are never reported as a normal outcome.

A stale claim is fenced permanently (abandoned or deleted) by the next claim on the same
endpoint or by retention; after that, its claimant can never record intent, even after a
clock change. Exclusion: one active claim or intent per configured Portal + administrative
site (aliases and re-registrations collide), and at least 60 s between intents. Releasing
this exclusion says nothing about remote completion. There is no retry, recheck POST,
result read, schedule, remote cancel or rollback; validation changes no recoverable
configuration.

## Projection

Exact-case closed values; anything else is `unrecognized`, a missing key `not_reported`:

- Acknowledgement: top-level `status` `success`. Its absence is valid in several
  documented shapes and is not a failure.
- Names must be the same ASCII segment form as configured names before case-insensitive
  (Windows) comparison; any other name, such as a Unicode name that would fold into the
  selector, withholds the whole carrier.
- Machines (`machines[].name`, all kinds except spatiotemporal): one unique case-insensitive
  match to the configured machine. Graph and object use this common `machines[]` carrier
  conservatively; it is tested with representative synthetic inputs, not documented native
  Graph/Object JSON. `role` PRIMARY/STANDBY/CLUSTER_MEMBER (STANDBY is a
  Console acceptance policy from the documented standby semantics), `status`
  Started/Stopped, literal key `machine.overallhealth`
  Healthy/HealthyWithWarning/Unhealthy.
- Tile cache: `unavailableMachines` as a list of strings only.
- Spatiotemporal: `nodes[].name` membership only, plus `clusterStatus` GREEN/YELLOW/RED.
  No per-node role, status or health.
- Store: literal key `datastore.overallhealth`, only with an established association.

Malformed, duplicate, contradictory or over-cap (more than 16) carriers withhold the whole
association. Carriers not documented for the declared kind (for example `nodes` on a
relational store, or `unavailableMachines` outside tile cache) are still parsed: if they are
malformed or name the selected machine, the association is withheld. Without the declared
kind's own carrier (`machines`, or `nodes` for spatiotemporal) the association is withheld
even beside an unrelated `unavailableMachines` list; only tile cache's documented unavailable
list can establish an association on its own. Saved rows must also fit
their operation and declared kind (spatiotemporal never has per-node role, status or health;
only spatiotemporal has a cluster colour); a row that does not is reported as unavailable
storage and never repaired. Store and cluster values never become a machine verdict. Console timestamps
are observation times; the Server's sample time is not reported. Native names, addresses,
messages and other fields are discarded.

## Retention and storage

At most 20 open previews per operator and 512 overall; expired previews are removed at
the next preview. At most 200 retained actions per operator (only the oldest finished
ones are removed to admit a new action; unresolved ones are never evicted) and 10,000
overall. Rows older than the trace retention period are pruned, matched through the same
canonical configured Portal base URL that owns them (an explicit `:443` or expanded IPv6 form
still matches); another Portal's rows are never pruned. Pruning and downgrade
delete saved evidence and say nothing about remote completion. Downgrade of 0011 refuses only
while an action is inside its 120-second active window; downgrade of 0012 drops only the
recorded labels and keeps every action row.

## Not implemented or not yet accepted

- Native 11.4 acceptance for both operations and all five kinds on a real Server.
- Machine discovery: selectors are configured; current membership is not verified.
- Per-item results from validate-all.
- Graph/object-specific response fields beyond the documented `machines` carrier.
- Topology, replication, failover readiness, availability or database connectivity
  conclusions.
- Scheduled or unattended runs, retry, remote cancellation and any result recheck.

## Verification

Focused local verification on2026-10-21:529 backend tests plus Ruff/23-file format,
253 frontend tests, lint/Prettier/type check/build pass. The lazy validation panel
keeps the main bundle at493.58kB without the earlier chunk warning. The initial
implementation and partial review corrections were Claude-authored; Codex finished
the final timeout/consent/bundle corrections under the human's explicit fallback
authorization. Independent review of that final delta and consolidated product,
mounted and native acceptance remain pending. No real native source was contacted.

2026-10-22 review corrections (Claude-authored, from a partial independent source review;
Codex review pending): apply survives saved-view navigation, fresh post-apply history,
own-carrier projection, canonical retention Portal, fence/refusal wording and custom-role
(`roleId`) refusal here and in temporary logging. Author gates: data-validation slice559
passed/71.63s with Ruff and23-file format; log-debug-native-authority slice305 passed;
frontend257 tests, lint, Prettier, types and build (main493.58kB, panel30.04kB). The
default-role `roleId` representation (absent/null/empty) is a documented-contract policy
not yet observed on a real 11.4 Portal.

`python scripts/backend.py check --slice data-validation` covers the new domain, store,
authority, client, API and migration code with the related shared-client, inventory,
federation, logging-writer/native-authority/API, source, storage, trace and session
tests. Frontend: `npm test`, `npm run lint`, `npm run format:check`, `npm run build`.
