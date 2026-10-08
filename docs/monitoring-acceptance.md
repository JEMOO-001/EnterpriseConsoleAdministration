# Monitoring and Logs Center: acceptance contract

Roadmap step 6 is in progress after inventory checkpoint44bf10b. This document defines
required local behavior; it does not mark metrics/log routes, UI, collectors or agents
implemented. The full specification's monitoring, logging and retention scope remains.

## Current foundation evidence

Backend log/usage readers and exact current registration resolution are implemented,
without HTTP routes, UI, persistence, tailing or collectors. Full backend gate:
718 passed, ten optional PostgreSQL skips; Ruff/122-file formatting clean.
99 monitoring tests use real production transport/session composition with synthetic
HTTP boundaries. Independent review fixes preserve same-page log multiplicity, mark
uncertain boundary deduplication, reject incompatible source/component filters, bound
huge integers before conversion and retain large-report verified prefixes.

Usage reports retain opaque report/resource references and native numeric values;
metadata/names/paths are withheld. Slice endings are preserved; the requested interval
does not establish effective bucket width. Null and invalid samples stay missing.
Counts/maximum instances use documented count units. Response times preserve native
seconds: Esri's existing-report query example plots the raw report-data values directly
in seconds, consistent with11.4 Manager's average/maximum response display. No scaling.
[Existing-report query example](https://developers.arcgis.com/python/latest/guide/managing-your-gis-servers/).
[11.4 Manager statistics](https://enterprise.arcgis.com/en/server/11.4/administer/windows/working-with-server-statistics.htm).
The six current metric names are request/failure/timeout counts, average/maximum
response timing and maximum running instances. Wait metrics require separate 11.4
version proof before inclusion; this foundation is not the whole metrics specification.

## Supported read sources

Reuse exact backend trust, browser leases, verified TLS, request limits, actual traces
and separate backend collector identity. Discovery never expands authority. Portal log
query excludes federated aggregation (`federatedServers` empty); each configured Server
is contacted directly only after exact registration match and Server-token exchange.
No report creation, log-level changes, validation mutation or remote host operation occurs
unattended. Governed changes belong to later administration increments.

- Portal logs/query GET introduced10.3.1; requestIds11.3/all Portal requests11.4.
  [Primary API](https://developers.arcgis.com/rest/enterprise-administration/portal/query-logs/)
- Server logs/query GET introduced10.1; millisecond Unix times, bounded pages and
  response endTime pagination with progress checks. Code exclusions are12.0, not11.4.
  [Primary API](https://developers.arcgis.com/rest/enterprise-administration/server/logsquery/)
  Server log elapsed values are milliseconds; Portal elapsed units are unverified.
  [11.4 log semantics](https://enterprise.arcgis.com/en/server/11.4/administer/windows/work-with-server-logs.htm)
- Server usagereports and report/data GET introduced10.3. Read existing reports; null
  samples stay missing and timestamps represent slice endings. Do not invent a requested
  period or aggregation interval from unrelated samples.
  [Catalog](https://developers.arcgis.com/rest/enterprise-administration/server/usagereports/),
  [Data](https://developers.arcgis.com/rest/enterprise-administration/server/queryreportdata/)
- Supported request counts, failures/timeouts, response/wait timing and maximum running
  instances follow11.4 documentation. ServiceUsageByUsers is11.5; ServiceActiveInstances,
  P95, cold starts and average instances cannot be assumed from these aggregates.
  Timeouts/running-instance maximum are not applicable to hosted feature services.
  [Metric definitions](https://developers.arcgis.com/rest/enterprise-administration/server/createusagereport/)

## Privacy and interpretation

Logs are a distinct operational data source, not arbitrary upstream error responses.
Allowlist a useful diagnostic DTO. Do not return/persist raw messages, query strings,
SQL, credentials, private paths, tokens or unrelated usernames/IPs. Safe fixed message
patterns may classify known symptoms with code/source/time/request identity; their
summary must explicitly say it is a projected pattern, not original message text.
Free-text filtering searches the bounded diagnostic view; sensitive subject filters
must remain out of traces/application logs. No HTML rendering or log injection.

Health, query success, empty results, unavailable source, partial coverage, clock/time
zone, retention and configuration absence are distinct. Cross-source timestamps provide
correlation only, not an end-to-end user trace. Numeric metrics require finite values,
known units, sample windows and source semantics. Missing samples are never zero.

## Required workflows and proof

Implement bounded on-demand Portal/Server log query, time/level/source/service/subject/
request/text filters where supported, progress-safe paging, grouping by safe pattern,
session-bound live tail and useful Console records. Agent/IIS/Data Store log sources
require an implemented locally tested connector/reader, not fake live rows.

Implement actual usage-report statistics, explicit report/source selection, finite/null
sample semantics and useful time-series presentation. Build connected Windows and
database metric protocols with read-only local sources and synthetic fixtures; configure
TLS/identity/targets separately without altering the host unattended. SQL uses fixed
queries and read-only transactions/least privileges, never browser-supplied SQL.

Retain warnings/errors with private ownership, bounded deduplication and30–90-day policy;
metrics raw14days and meaningful5-minute/hour rollups for one year. Use durable actual
collectors/cancellation/checkpoints, cap rows and storage, enforce idle retention. Do not
materialize every debug log. Missing live setup must remain separate from missing code.

Test real production composition with temporary migrated storage and only external
HTTP/OS/database boundaries replaced where necessary. Include denied/malformed/HTTP200
errors, hostile secret sentinels, bounded pages/repeated cursors, timestamp ties, null/
NaN/infinite metrics, late session expiry, account isolation, restart and actual jobs.
Then focused frontend/build checks, actual desktop/mobile browser evidence and fresh
independent review. Full-roadmap consolidated verification still follows steps6–13.
