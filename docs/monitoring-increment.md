# Monitoring increment — current local implementation

This is partial roadmap step 6, not the completed product. The entire Enterprise
11.4 scope remains in the full specification. All new source evidence has been
tested with synthetic peers; no live Portal, database or host credentials were used.

## Connected reads

- Protected Portal/Server log queries, existing Server report catalog/data and
  source selection use the actual session, configured federation trust resolver,
  bounded client and request observer. The complete read has a 90-second budget.
- Logs Center offers explicit filters, fixed inferred diagnostic patterns, native
  elapsed units, private aliases and source coverage. It withholds raw messages,
  source paths, identities, IP addresses and request IDs.
- Service statistics display native slice endings, response seconds and missing
  gaps. Report creation is never invoked. The first slice width, percentiles,
  saturation and running-instance averages are not inferred.
- Separate database source and exact Portal/account grants precede configuration,
  credentials and native contact. PostgreSQL has an actual asyncpg adapter with
  verified TLS, a read-only transaction, fixed aggregates and time bounds.
  SQL Server/Oracle plans and injected transport boundaries are tested; default
  native transports for those engines are still missing implementation.
- Windows CPU/memory/configured disk and IIS W3C readers are implemented in a
  separate authenticated read-only agent. CPU first/reset/stale samples and
  unsupported multi-processor-group coverage remain unavailable. IIS reads only
  explicitly configured trusted files through bounded, reparse-aware handles.
- Console-to-agent sources use independent backend credentials, exact account
  grants, configured HTTPS, bounded raw JSON and strict projected telemetry.
  Host source configuration and native deployment remain required.

Browser navigation separates service statistics, database metrics, Windows/IIS,
Logs Center and Console operations. Queries are explicit. Account changes and
expiry cancel/remove private query families. Database counters include exact text
for lossless signed-64-bit display; host byte values are explicitly rounded to GiB.

## Saved collections and live tail

Migration `0003_monitoring_collections` stores projected collections by exact
Portal/account. Logs retain warnings/errors for 90 days by native event time;
raw usage values retain 14 days by native slice ending. Native values age out on
read and idle pruning, as well as by collection age. Omitted evidence marks saved
coverage incomplete, including an aged-out empty view. No query filter, native
report name, resource URI or raw source text is persisted.

Collections have a 2 MiB admission bound, 80 per account/kind and 1,000 per
Portal/kind. Concurrent admission is serialized. Lease rejection after insertion
rolls back the collection. Collections can overlap; their totals must never be
summed as an event history. These caps can shorten the available historical view.

`/api/logs/tail` requires an exact configured Origin and live cookie before
acceptance. It admits at most eight connections, two per exact actor. One bounded
selection starts repeated recent two-minute source windows, with 15 seconds after
each read. Each frame replaces the previous window and names its actual durable
Console trace. This is a polling view; source paging, overlap, retention and timing
can omit events. It is not a lossless event stream or an end-to-end user trace.

Initial input is limited to 8 KiB/five seconds; frames to 1 MiB/three seconds.
Stop/disconnect/sign-out/expiry cancel the producer and release admission. Idle
session monitoring does not extend the session. Uvicorn launcher message/queue
limits and the Vite WebSocket proxy support the connected local browser path.
The pinned `websockets==17.2` runtime was installed in the workspace environment.

## Current proof and remaining work

Root full backend gate on 2026-10-08: **1,034 passed, 13 skipped**, Ruff lint and
162-file formatting passed. Skips are ten optional PostgreSQL checks and three
explicit symlink checks. One existing Starlette/httpx TestClient deprecation
warning remains. Frontend: **16 tests**, lint, format, TypeScript and production
build passed. Both dependency audits reported no known vulnerabilities.

Synthetic browser checks exercised actual production session/read/storage/tail
composition, native values, missing versus zero, exact int64 display, saved
historical evidence, stopped tail wording, account isolation and expired-session
recovery. Final desktop/mobile/643px captures include expanded IIS events and
native source points. Mobile document width stays within its viewport; keyboard
scroll regions retain visible focus and pointer scrolling works. No native host
or real database connection was exercised. Review evidence and its bounded
disposition are recorded in monitoring-review.md.

Fixed log/report jobs and schedules now reuse these readers with a separate
backend identity and exact owner checks. See [collector setup and verification](monitoring-collectors.md).
The full gate above belongs to checkpoint `09e7b95`; focused extension checks do
not replace the eventual consolidated whole-roadmap verification.

Still unfinished: scheduled database/host metric collectors, one-year five-minute/hour
rollups with correct aggregation/reset/coverage semantics, deeper Data Store and
agent log sources, additional log filters/correlation, default SQL Server/Oracle
native transports, and later roadmap steps 7–13. Temporary detailed logging is a
governed write workflow and has not been implemented/executed. Live trust, least
privilege, native Windows handles, TLS, configuration and credentials require
real-environment verification. Whole-roadmap consolidated verification remains owed.

Related boundaries: [foundation review](monitoring-foundation-review.md),
[database metrics](database-metrics.md), [agent readers](agent-readers.md),
[surface contract](monitoring-surface.md) and [continuation](continuation.md).
