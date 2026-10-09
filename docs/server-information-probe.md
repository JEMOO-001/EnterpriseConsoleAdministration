# Configured public Server information probe

This verified local slice adds one explicit information read
to Performance; it does not complete service execution probes or the full roadmap.

The fixed endpoint is `GET /api/performance/probes/server-information?source=alias`.
The alias must name a backend-configured Server and match the strict lowercase
48-character source grammar. Operators cannot supply an address, path, token or
query. Current Portal organization and registration reads must establish exactly
one configured public/admin pair before any Server request. An unconfigured alias
is refused with safe input guidance; an unverified registration or admission
deadline returns a controlled error with no invented Server exchange facts.

An unverified registration is retained as `SOURCE_UNVERIFIED`, with guidance to
check the configured source, current registration and required access. The fixed
Server read was not sent. Admission timeout remains `TIMEOUT`; neither outcome
invents a failed target exchange or a native probe payload.

The final request is anonymous `GET` to the configured public base plus
`rest/info?f=json`. It performs no Server-token exchange or authentication retry
and sends no Portal/Server credential or inherited upstream cookie. Returned
addresses and token services never become destinations. HTTPS verification,
redirect refusal, response-size bounds and the shared request gate are preserved.

The ten-second attempt budget includes registration admission and the final read.
Native transport callbacks describe only the final target exchange. Registration
steps remain separate private Console trace steps. Connection timing combines DNS
and TCP; reused connections may omit connection and TLS events. Response-header
waiting does not establish pure TTFB. No browser rendering, service/database
execution or infrastructure overhead is inferred.

A configured public URL may route through a Web Adaptor or load balancer. This
read establishes neither a direct Server hop nor component health. It tests
information metadata, rather than query execution or access for another identity.
The documented resource is `GET /rest/info`, introduced before Enterprise11.4;
see the primary [Server Info API](https://developers.arcgis.com/rest/services-reference/enterprise/server-info/).

Retained native payloads use the existing private immutable store and lease,
operation, retention and size fences. The new fixed kind requires its source
alias and exact fixed limitations. Previously stored Portal payloads can omit the
new nullable source field. Portal controls and service validation remain limited
to their original two fixed kinds.

Console operation baselines are withheld for this Server kind. Operation names
and aliases do not establish a stable physical target, and legacy operation
history has no such cohort provenance. The earlier Portal and private-operation
comparison behavior is preserved.

The Server selector uses the configured catalog; selection, page loading, focus,
reconnection and account changes do not start a probe. Only the explicit button
can run it. Native evidence and current read outcome remain distinct from Console
recording completion, and session transitions cancel/purge private results.

Focused backend verification passed512 tests, including existing Portal probe,
InventoryClient and registration-resolution regressions. The real migrated ASGI
composition covers exact private retention/reload, safe422 inputs, admission
TIMEOUT trace classification, target-only HTTP/ArcGIS facts, actual sign-out/idle
expiry, target/persistence cancellation and storage-failure withholding. Owned
HTTPS tests cover TLS/name refusal, connection reuse, redirect refusal and bounded
response transfer. Test trust is confined to the dedicated client; the tests do
not establish production environment-proxy exclusion.

Frontend30 tests,152-file lint, formatting, TypeScript and production build passed.
These tests establish fixed request/cancellation/cache contracts; mounted manual,
double-click and responsive visual acceptance remain pending under the existing
saved-page security block. No live Server contact, deployment, migration, external
source transfer or host-setting changes have been made. Independent source review
and512-case rerun37.05s passed, with Ruff and20-file formatting. Whole-roadmap final
verification remains unfinished; dated gates are recorded in implementation status.
