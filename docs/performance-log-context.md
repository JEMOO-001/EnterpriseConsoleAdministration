# Server log context for a usage hour

Status: implemented locally as a bounded step 6/7 increment. The owner focused
gate passed 517 cases in 58.81 seconds and the independent rerun passed all 517 in
62.75 seconds, with Ruff and eleven-file formatting clear. Source review is clear.
The full investigation timeline and whole administration roadmap remain unfinished.

The private hourly response comparison offers an explicit **Server logs for this
hour** action. It shows adjacent evidence for the same currently admitted Server
and UTC window, without claiming a cause of latency.

## Inputs and admission

Use a configured Server alias, current visible report/resource and one completed,
aligned UTC hour within the supported 90-day log window. Preserve the existing
opaque references, exact selected metric/unit, native-hour coverage and comparison
bounds. Missing retained native values remain missing; a fresh log read cannot
reconstruct an absent hourly average.

Bind both evidence reads to the same currently verified configured public/admin
endpoint and registration cohort. Confirm current source identity, resource
visibility and exact session around admission waits, native reads, persistence
and final projection. Changed or unverifiable admission withholds a combined
result. Endpoint equality does not establish physical machine identity, historical
service continuity, absence of resets or uninterrupted availability.

Read only that Server's WARNING/SEVERE logs for `[hour_start, hour_end)`, using
the existing three-page/600-row bound and safe native log projection. The request
is manual; it creates no polling loop or default background contact. No new
destination, raw path, query language, token or host/database mapping is admitted.
Enforce the half-open interval on typed event timestamps; do not assume the native
API's end boundary is exclusive. Preserve scan/retention omissions and coverage
when boundary filtering removes an event. Use one bounded overall request budget
covering admission, both reads, retained lookup and final revalidation, rather than
adding separate 90-second inspections indefinitely. If final admission cannot be
established within that budget, withhold the combined payload and retain only the
actual safe failure trace and any previously committed private evidence.

## Meaning and presentation

Present the native hourly average and earlier-hour comparison beside timestamped
safe log summaries, their coverage limits and capture times. Explicitly describe
these logs as same-Server/time context. Service association, causality, report/reset
continuity and clock synchronization remain unknown. Empty and partial reads
retain their existing distinct observations; neither establishes a healthy source.

Retained Server log collections currently identify only a configured alias. Their
`service_ref` and usage `resource_ref` use different namespaces. Do not join those
old references or infer a historical source identity. Host/database snapshots also
lack an evidenced mapping to a selected service and are excluded from this slice.
Do not subtract independent probe durations or infer database/resource saturation.

Link only actual owner-private Console operation/trace IDs from this read. Native
Server request references are not Console trace IDs. Reuse existing session-aware
manual hooks and small comparison/log components; preserve cache purge and abort
when the account context changes.

## Storage and proof

Reuse scoped credentials, safe projections, exact Portal/account isolation and
bounded transaction cleanup. A cancelled request returns no combined payload;
already committed snapshots may remain private history. A retained combined
artifact must carry verifiable private source provenance. If that cannot be
established with existing storage, start with an explicit transient result and
record its limitation rather than fabricating a durable join.

Required proof: actual migrated application/session/storage boundaries, current
source retargeting and registration changes, absent resource visibility, complete/
partial/empty log coverage, inclusive/exclusive UTC boundaries, foreign account,
expiry/sign-out, cancellation during reads and persistence, storage failure and
overall deadline/admission exhaustion, plus zero host/database contact. External
peers remain synthetic. Run focused checks
and independent review before a Git checkpoint; mounted visual acceptance and
live compatibility remain separate verification requirements.

The resolver now carries an actual private request-local admission witness through
the fresh usage/log reads: organization ID, unique registration ID and canonical
configured public/admin endpoints. The usage history fingerprint is still the
existing endpoint hash; it is not a registration or lifecycle identity. Raw IDs,
endpoints, tokens and the witness stay out of public DTOs, retained collections and
diagnostic messages. A before/after match describes observations at those instants,
not continuously observed external configuration or proof that no intermediate
change occurred. The factory's current registry is rechecked after shared request
admission and before credential lookup/contact. Final admission includes a fresh
native report/resource read and a registration-only recheck.

The existing `visible_report` captures a private report before selected resource
admission. Its behavior is preserved without promising an atomic combined artifact.
The combined context is transient; ordinary usage and log snapshots retain their
existing private storage contract and do not persist the admission witness.

## Connected behavior and local proof

`GET /api/monitoring/history/log-context` accepts only `source`, `report_ref`,
`resource_ref` and `hour_start`. It reuses the existing private monitoring operation
trace, scoped readers, usage comparison and collection storage. One overall
90-second budget includes native reads, admission, storage, retained lookup and
final revalidation. Controlled source, visibility and timeout failures retain
their exact safe classification; unrelated policy failures keep existing behavior.

The manual React panel reuses the selected UTC hour and existing comparison/log
components. Account changes abort requests and purge private caches; changing the
source, series or hour selects a separate query. The API client withholds evidence
for another selection or events outside the half-open hour. Only a valid actual
Console response trace header can create a trace link.

The 517-case owner gate includes actual migrated ASGI/session/storage proof for
source retargeting while the admission gate waits, changed organization/registration
at unchanged URLs, final resource refusal, private baselines, complete/empty/partial
log coverage, scan bounds, half-open events, storage failure, late session end and
actual cancellation during reads/lookup/insertion. Transactions roll back and
release the pool. No host/database contact occurs. Frontend 40 tests, lint,
TypeScript and production build passed.

Independent source/test/UI review found one safe-diagnostic defect: a guarded
pre-contact source refusal was correctly classified on the operation but described
as an internal failure on its admission step. The exact span mapping is corrected;
the actual recorder and private trace now prove no exchange/HTTP/ArcGIS facts and
`SOURCE_UNVERIFIED`. An unrelated policy refusal still retains `CONSOLE_INTERNAL`.
The corrected 517-case independent rerun and source review cleared the change.

Mounted/manual/responsive visual proof remains pending under the saved browser
page security block. Live Portal/Server compatibility and optional PostgreSQL
execution were not established by this increment. Reuse boundaries are existing
monitoring readers, comparison/storage and session/trace services; no dependency,
schema, source trust or live execution authorization was added. An opt-in
[synthetic context preview](log-context-fixture.md) supplies separately labeled
fixture evidence through the actual reader/session/storage composition. Its
owner 40-case gate in 17.40 seconds and independent 40-case rerun in 17.61 seconds
passed, with Ruff and
three-file formatting clear. It covers native scoped admission, safe source
privacy, half-open partial/zero evidence, missing retained hours and genuinely
empty fresh logs, owner/reader retained history and Console trace isolation,
same-endpoint registration replacement, default-off behavior and separation from
the owned HTTPS service-probe source. A fixture-only header check was corrected
to accept the production empty Cookie suppression header while refusing cookie
content; native assertions were preserved. No preview launch was performed.

The consolidated backend gate passed 2,267 tests with 13 environment-dependent
skips and the existing Starlette/httpx warning in 280.40 seconds. Ruff and all
254 Python file formatting checks passed; the background runner recorded its
success sentinel. This verifies the local increment alongside existing behavior;
the full roadmap and mounted/live verification remain unfinished. See the
[independent review record](performance-log-context-review.md).
