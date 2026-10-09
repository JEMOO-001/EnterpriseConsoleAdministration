# Configured service empty-count probe

This verified local increment adds one explicit service query to
Performance; broader service diagnosis, correlations and lifecycle-aware baselines
remain unfinished.

Backend operators can configure at most16 `CONSOLE_SERVICE_PROBES`. Each entry has
a unique bounded alias, label, configured Server source, one or two ASCII service
path segments, exact `FeatureServer` or `MapServer` kind, and integer layer ID.
Defaults are empty. Paths, addresses and credentials stay backend-only. The signed-in
local catalog exposes only key, label and source alias; it creates no trace, extends
no idle session, and contacts no source.

`GET /api/performance/probes/service-empty-count?probe=alias` accepts one configured
alias only. Current Portal registration must uniquely match the configured public
and admin bases. The live Portal credential is exchanged at the fixed Portal for
a distinct Server-scoped credential. Current layer metadata must establish the
exact integer ID, `Feature Layer` type and `Query` capability; MapServer also needs
`Data`. Missing capability stays unverified. Returned URLs never become targets.

The final fixed GET uses `where=1=0`, `returnCountOnly=true`, `returnGeometry=false`
and `f=json`. Only an integer zero is accepted. No arbitrary URL, path, filter,
token or expensive full-layer count is exposed. A source credential refusal does
not end a valid Portal session; Portal credential rejection does end that session.
There are no retries, redirected requests or inherited cookies.

One ten-second attempt budget includes registration, credential exchange, layer
admission and final transfer. Native phases and HTTP/ArcGIS facts describe only
the final query. Admission failures return safe422/503 errors without a query DTO;
actual final failures retain their safe outcome. Session confirmation and required
private storage completion precede the response. Retained payloads use the existing
actor/operation/retention/JSON bounds; earlier Portal and Server payloads default
the new nullable fields safely.

An unverified registration or layer capability is retained as `SOURCE_UNVERIFIED`.
Its fixed guidance points to current source admission and required access or
capabilities. Actual admission steps are retained; no final query facts or probe
payload are invented. Admission timeout remains `TIMEOUT`.

Zero results do not establish zero database work, separate service/database time,
component health or another user's access. The configured public route may include
a Web Adaptor or load balancer. No independent round-trip subtraction establishes
a cause. New service operation baselines stay unavailable because historical
operation records lack physical-target cohort provenance.

The manual selector/button reuses current tokens and small React components.
Selecting, opening the page, focus/reconnect and session changes do not execute a
query. Private queries are context-scoped, cancellable and purged when the session
ends. Console recording status remains separate from actual query success and
observed zero count.

The native operations predate Enterprise11.4; current primary references are
[Feature layer Query](https://developers.arcgis.com/rest/services-reference/enterprise/query-feature-service-layer/),
[Map layer Query](https://developers.arcgis.com/rest/services-reference/enterprise/query-map-service-layer/)
and [Feature layer metadata](https://developers.arcgis.com/rest/services-reference/enterprise/layer-feature-service/).
No features introduced after11.4 are required by this fixed request.

The focused gate passed 666 tests in 51.52 seconds; independent source review and
666-case rerun passed in 51.58 seconds, with Ruff and 22-file formatting. This
includes existing Portal/Server probes and the shared observation extraction.
Real migrated ASGI proof covers catalog idle expiry, registration/exchange Portal
rejection, native error handling, private reopening, storage withholding, actual
sign-out/expiry, cancellation rollback/pool release and raw SQLite/WAL privacy.
Owned HTTPS proof covers final-query-only intervals, reuse without borrowed
connect/TLS facts, separate final connections, TLS refusal, redirect refusal and
size bounds. Test trust does not establish production environment-proxy exclusion.

Root reproduced 34 frontend tests, 155-file lint, formatting, TypeScript and the
production build. Independent React source review cleared the same increment.
Mounted manual/double-click/responsive behavior remains unverified; these checks
establish API/cache contracts, not visual acceptance. No live Portal/Server contact, deployment,
optional dependency installation, schema change, external source transfer or host
settings changes occurred. Mounted/responsive visual acceptance remains pending
under the existing saved-page browser-security block.
