# Monitoring increment — current local implementation

This is partial roadmap step 6, not the completed product. The entire Enterprise
11.4 scope remains in the full specification. All new source evidence has been
tested with synthetic peers; no live Portal, database or host credentials were used.

## Connected reads

- Protected Portal/Server log queries, existing Server report catalog/data and
  source selection use the actual session, configured federation trust resolver,
  bounded client and request observer. The complete read has a 90-second budget.
- Logs Center offers explicit Portal/Server, private Console and granted IIS
  source reads, source-specific filters, fixed diagnostic patterns, native elapsed
  units, private aliases and source coverage. It withholds raw messages, source
  paths, identities, IP addresses and upstream request IDs. Private Console trace
  references link to this account's recorded operation.
- Service statistics display native slice endings, response seconds and missing
  gaps. Report creation is never invoked. The first slice width, percentiles,
  saturation and running-instance averages are not inferred.
- Separate database source and exact Portal/account grants precede configuration,
  credentials and native contact. PostgreSQL has an actual asyncpg adapter with
  verified TLS, a read-only transaction, fixed aggregates and time bounds.
  Oracle 19c now has an optional pinned, isolated-process transport with fixed
  aggregate plans and an explicit trusted server-subject requirement. Its driver
  is not installed and native TLS/NUMBER/time compatibility is unverified. SQL
  Server plans and injected boundaries are tested; its default native transport
  remains unfinished. See [Oracle transport limits](oracle-transport.md).
- Windows CPU/memory/configured disk and IIS W3C readers are implemented in a
  separate authenticated read-only agent. CPU first/reset/stale samples and
  unsupported multi-processor-group coverage remain unavailable. IIS reads only
  explicitly configured trusted files through bounded, reparse-aware handles.
- Console-to-agent sources use independent backend credentials, exact account
  grants, configured HTTPS, bounded raw JSON and strict projected telemetry.
  Host source configuration and native deployment remain required.

Browser navigation separates service statistics, database metrics, Windows/IIS,
private usage history, Logs Center and Console operations. Queries are explicit.
Account changes and expiry cancel/remove private query families. Database counters include exact text
for lossless signed-64-bit display; host byte values are explicitly rounded to GiB.

## Console and IIS Logs Center sources

Console reads the exact Portal/account's newest 200 available durable operation
records, with fixed status/failure wording and total operation spans in native
milliseconds. Finished history defaults to 30 days and 5000 finished records;
expiry, caps and omitted steps remain explicit. Optional Console trace IDs are
exact 32-hex record IDs; machine/service/user/component filters are rejected.

IIS reads reuse the actual granted host runtime and configured HTTPS agent.
Selectors bind the host alias to its canonical agent base; remaps change the
selector and prevent old-target saved-warning access. Current session, exact
grant and source checks surround admission, contact, projection and storage.
The projector scans at most 600 retained snapshot records, preserves native
HTTP/substatus/Win32 values and zero/unknown milliseconds, and conservatively
collapses identical records with multiplicity unknown. Historical coverage is
always incomplete. Raw paths, messages and subjects remain withheld.

Both sources support explicit saved warning/error collections. A 90-day saved
event horizon cannot recover events absent from original retained trace/file
evidence. Console/IIS tail capabilities are false, and no unattended Console/IIS
log collector plans exist. See [setup, contracts and proof](log-center-native.md).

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

`/api/logs/tail` supports Portal/Server only and requires an exact configured Origin and live cookie before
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

## Native history and metric collectors

Unfiltered existing service reports now feed private canonical native slices and
five-minute/hourly UTC history through migration `0004_usage_history`. Raw slices
retain 14 days; materialized buckets retain 365 days subject to explicit finite
series/row/work caps. Each catalog/history request establishes current native
report and series visibility before retained access, with exact Portal/account
and backend-only configured source identity. Reusing an alias for another target
does not expose old history. See [history setup, API and bounds](usage-history.md).

Counts sum disjoint accepted native intervals; maxima retain their native meaning.
Average response times require matching native request-count weights and a
positive total weight. Unknown first widths, overlapping/coarse intervals,
missing data and uncovered time remain incomplete. Newer observations replace
canonical endings; compatible late/equal-time additions can update a protected
bucket only when its previous contents are exactly reconstructable from native
evidence that survives the capped merge. Expired/evicted siblings are never
invented, and missing weights invalidate averages. This does not derive rates,
percentiles, baselines, saturation or health verdicts.

Fixed `metric_collection` jobs/schedules now reuse the interactive database and
host runtimes with a separate backend identity. At most eight configured
kind/source pairs are admitted. Exact current Portal/account grants precede
configuration and contact, and private retained reads also match the runtime's
physical source identity. Source remaps, credential changes, revocation, expiry,
cancellation and worker lease loss are checked before snapshot commit. The
metric snapshot transaction locks the current running job before admission;
recovered workers cannot save under an old lease. See
[metric collector setup and verification](metric-collectors.md).

Migration `0005_metric_collections` retains bounded projected database/host
snapshots for 14 days, at most 80 per account/kind and 1000 per Portal/kind, with
a 2 MiB payload bound. Native age omissions make coverage incomplete. The browser
can explicitly choose a saved read; exact signed-64-bit database text, genuine
zeros and unknown values retain their meanings. Repeated counters and overlapping
IIS windows are not summed into service history.

## Current proof and remaining work

Root combined backend gate on 2026-10-09: **1,418 passed, 13 skipped** in
164.99 seconds, Ruff lint and 194-file formatting passed. Skips are ten optional PostgreSQL checks and three
explicit symlink checks. One existing Starlette/httpx TestClient deprecation
warning remains. Frontend: **19 tests**, lint, format, TypeScript and production
build passed, with a further format/types/build check after the final Limited
evidence label change. The
last dependency audits were at checkpoint `09e7b95` and reported no known
vulnerabilities; the optional Oracle overlay is uninstalled and unaudited.

Synthetic browser checks exercised actual production session/read/storage/tail
composition, native values, missing versus zero, exact int64 display, saved
historical evidence, stopped tail wording, account isolation and expired-session
recovery. Final desktop/mobile/643px captures include expanded IIS events and
native source points. Mobile document width stays within its viewport; existing
keyboard scroll regions retain visible focus and pointer scrolling works. No native host
or real database connection was exercised. Review evidence and its bounded
disposition are recorded in monitoring-review.md.

Fixed log/report jobs and schedules reuse these readers with a separate backend
identity and exact owner checks; see [collector setup](monitoring-collectors.md).
The final history correction passed **71 focused tests** and an independent
71-case rerun. Metric collector source/lease corrections passed **30 focused
tests** and independent review. Fresh desktop/mobile checks covered complete,
partial and unknown UTC history, weighted averages and six-page navigation, an
actual two-source metric job and paused schedule, and saved exact-int64/native
host evidence. The new history region is focusable and mobile overflow is
contained; the immediate ArrowRight check did not establish horizontal keyboard
movement. A fresh independent UI review cleared the source and captures in
`.impeccable/review/monitoring-history-metrics`. The combined local gate covers this
increment, not the eventual consolidated whole-roadmap verification.

Console/IIS focused gates passed **37/39** cases respectively, and the integrated
Logs Center/API gate passed **34**; independent bounded backend/API reviews cleared
all three. Four fresh synthetic desktop/mobile captures show correct IIS native
zero/duration/status evidence, limited coverage and saved-warning filtering, and
Console operation groups/links and supported-filter transitions. Root verified
contained mobile table overflow and focused horizontal keyboard movement after
frame flush. A fresh read-only UI review returned Ship for the scoped extension.

Still unfinished: unattended Console/IIS log collector plans, deeper Data Store
and agent log sources, additional log filters/correlation, a default SQL Server
native transport, and later roadmap steps 7–13. Temporary detailed logging is a
governed write workflow and has not been implemented/executed. Live trust, least
privilege, native Windows handles, TLS, configuration and credentials require
real-environment verification. Whole-roadmap consolidated verification remains owed.

Related boundaries: [foundation review](monitoring-foundation-review.md),
[database metrics](database-metrics.md), [agent readers](agent-readers.md),
[native history](usage-history.md), [metric collectors](metric-collectors.md),
[Console/IIS logs](log-center-native.md),
[surface contract](monitoring-surface.md) and [continuation](continuation.md).
