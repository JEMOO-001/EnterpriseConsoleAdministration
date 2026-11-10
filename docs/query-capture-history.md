# Browse saved query captures

Status: implemented and verified locally under the human's "Continue" on
2026-10-19. Focused and consolidated backend/frontend checks and independent
source/documentation reviews pass. This is one checkpoint of roadmap step 7, not
completion of the full performance diagnosis or administration product.

## Operator workflow

Open **Performance → Saved query captures**. The last completed UTC hour loads
automatically. Change **Capture start hour (UTC)** to browse another retained hour;
no search term, probe ID or trace ID is required. **Refresh saved captures** repeats
the private saved-history read. This section never runs a service query.

The table shows recorded probe/source aliases, capture reservation time, operation
finish and operation outcome. Filter the loaded records by alias or outcome and
browse 25 records per page. The first 200 matching saved operations are loaded in
stable start/ID order. Additional records and omitted unverified records have
separate notices. Empty or bounded results do not establish complete coverage.

Choose **Open saved evidence** on one row to read its existing saved comparison.
Verified query outcome, zero-capable query duration and any defensible prior median
then appear. A missing query payload stays unknown. Refreshing or closing that
evidence does not rerun the native query. The private operation link provides its
existing detailed trace. Captures in the current hour become browsable after that
hour closes; the live manual capture result remains in its existing separate view.

The index's operation outcome is not a query outcome or baseline verdict. Index
time is Console reservation time; actual query observation time appears only in
verified saved evidence. Aliases remain as recorded after configuration retirement
or reuse. They do not prove the current target or association to a native resource.

## Acceptance

- Automatically list the last completed UTC hour's private saved capture operations
  on Performance. The operator can choose another completed retained hour, filter
  the loaded records and open an existing saved comparison without knowing its ID.
- Select by Console reservation time in a half-open hour. Preserve reservation,
  operation finish and actual query observation times as separate concepts.
- Read at most 201 scalar rows, display at most 200 in stable timestamp/ID order,
  paginate 25 at a time and state truncation or unverified records explicitly.
- Join attempts and traces under exact canonical Portal and case-sensitive actor
  ownership on both sides, fixed operation/version and intersected 30-day/configured
  trace retention. Confirm session, current UTC/monotonic clocks and selection
  bounds before/after waits and transaction release; release owned work on cancellation.
- Select no capture payload, digests, native subject, query duration, reason or
  eligibility in the index. The operation outcome does not establish query outcome,
  comparison eligibility, service health, current access or complete coverage.
- Recorded aliases do not prove current physical/resource association. Owned saved
  evidence remains inspectable when the current probe is retired or its alias reused.
- Open one saved report only after explicit selection. Reuse the existing bounded
  single-trace reader and public projection; do not expand every row's baseline.
  A missing query payload stays unknown rather than inventing a query result.
- Use the existing private performance cache family, abort signals and shared
  session recovery. Hour/account/selection changes and rereads hide stale evidence.
- Add no native request, live capture, polling, retry, runtime migration, schema,
  background collection, source configuration or permission widening.

## Backend composition

`GET /api/performance/cohort-probes/history?hour_start=<aware-UTC-hour>` is registered
before the existing `/{trace_id}` route. It accepts exactly one hour selector and
uses the current signed-in Reader and exact Actor. The minimal `CohortStore.history`
facade injects the existing database, clock and configured trace retention into a
sibling strict model/storage service. No migration or new runtime dependency is added.

One explicit SQL projection joins both owned tables, checks fixed operation/version,
bounds returned ID/alias text by actual UTF-8 bytes and reads at most 201 scalar
rows. It never selects a capture payload, digest, query duration, reason, eligibility
or baseline. Malformed/duplicate projected records are withheld. The index has a
15-second deadline with UTC/monotonic/session/retention checks around waits and
after owned shielded transaction release. History is capped at the smaller of
30 days and configured trace retention. PostgreSQL SQL compilation is checked;
actual PostgreSQL execution remains a separate requirement.

This is an owned historical archive like the existing saved single-trace read,
so it does not require current probe configuration or a new native authority read.
No URL, service definition or source is accepted from the browser. Full evidence
is reopened only for the selected private reference through the existing bounded
reader; the index does not expand every row's predecessor chain or payload.

## Frontend composition

The page, index/list, saved-report presentation, session-bound hook and API client
remain separate small components. The existing performance cache family is reused.
Verified session state enables one automatic private index GET per mounted hour;
there is no polling, retry, focus/reconnect reread or automatic native capture.
The saved GET is enabled only after explicit selection of a currently listed row.

The browser independently validates the fixed version/scope/time basis, strict
numeric row cap, aligned UTC bounds, microsecond order, IDs/aliases/statuses and
operation times; extra private fields are discarded. Shared expiry recovery and
original cancellation signals remain. Changed account/hour/selection, rereads and
errors hide old evidence. Selection and saved cache identity include the exact
reservation timestamp, so changed metadata cannot reuse an old saved report.
Saved response identity and reservation time are checked before display. No query
is invented to render an ineligible or pending record without a verified payload.

## Verification record

Fresh focused backend owned22774 passed 245 tests in 37.93 seconds; Ruff and
seven-file formatting passed. The initial focused run found a duplicate-insert
fixture testing a raw database error outside its safe wrapper. The corrected real
savepoint still exercises migrated uniqueness and verifies one original index row;
independent review confirmed its assertions were not weakened.

Fresh frontend passed 181 tests in 632.45ms, zero-warning lint, formatting,
TypeScript and production build. Main chunk 463.05 kB; no size warning. Tests cover
fixed GETs, no per-row/native expansion, privacy projection, exact time/row bounds,
operation-vs-query distinctions, saved zero/missing-query evidence, selection drift,
safe expiry and actual QueryClient account cancellation with ignored late401 replies.

Independent backend source review found no demonstrated material issue. Independent
frontend review found a missing reservation timestamp in saved cache identity; root
fixed selection matching and the cache key, and the reviewer confirmed the actual
fix. No material issue remains in the reviewed scope. Consolidated backend owned90854
terminated successfully: 3,748 tests passed, 13 environment-dependent tests skipped
and one existing TestClient/httpx deprecation warning in 491.45 seconds. Ruff and
367-file formatting passed. This is fresh current-checkpoint proof, separate from
the prior statistics checkpoint's 3,660 tests. All owned runners are terminal.
Independent documentation review found no demonstrated mismatch in the new guide,
status, roadmap, design or security entries. The runner's CLI help also confirms the
new `cohort-history` slice and preservation of existing recovery slice choices.

The human explicitly chose **Use local review only** for this checkpoint. No source
was transferred to Anthropic; the unused proposed scope is retained in
[the review brief](claude-query-history-review-brief.md). Previous approvals are not
new transfer authority.

## Remaining acceptance

- Mounted React auto-listing, date input, focus/keyboard, filtering/pagination and
  responsive details behavior remain unverified under the recorded browser/startup
  restriction. Source and API tests do not substitute for mounted UI proof.
- Actual PostgreSQL transaction, byte projection and cancellation execution remain
  unverified. PostgreSQL compilation and migrated SQLite are different evidence.
- Real configured retention and production storage must be verified in the intended
  environment. Native capture compatibility remains part of the existing capture
  workflow's pending Enterprise 11.4 acceptance; this index performs no native call.
- Broader correlation, Top-N, additional probes/change sources, alerts and roadmap
  steps 8–13 remain unfinished. Steps 6/7 remain partial overall.
- Report this one checkpoint and wait for another explicit human go-ahead. Keep
  scheduled continuation paused and do not falsely complete the old native Goal.
