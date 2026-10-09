# Retained hourly average-response comparison

This extends Monitoring **Usage history** with one selected native resource's
hourly average response time. Select an existing report and an average-response
series in seconds, then explicitly choose **Compare retained hours**. The hour
field is the exact beginning of a completed UTC hour; it does not use the browser's
local timezone. Selecting a report, changing the hour, returning to the page or
switching accounts does not automatically start a comparison.

## Fixed evidence contract

`GET /api/monitoring/history/comparison` accepts only `source`, `report_ref`,
`resource_ref` and `hour_start`. Metric, resolution, unit, cohort size and threshold
are fixed: `RequestAvgResponseTime`, hourly, seconds, the preceding 12 weekly UTC
slots, and five eligible prior hours. Each slot begins exactly seven days earlier
than the preceding slot and ends before the selected hour. A seven- or 14-day
history cannot supply five same-weekday/hour samples.

The native selected hour and all 12 prior slots remain visible in the evidence
table, including missing and excluded slots. Eligibility independently requires
the exact expected UTC interval, a finite native value between zero and 10^15,
complete coverage of 3600 seconds, positive native interval count, no missing or
excluded intervals, no coverage limitations, a verified seconds unit and a valid
retained capture time. Genuine zero remains a value. Partial or missing hours do
not become zero and are not interpolated.

Each eligible hourly average was formed from matching native request-count
weights. The comparison gives each eligible hour equal weight and calculates the
conventional median of those hourly averages. This is neither a pooled request
average nor request-level P95. Differences require an eligible selected hour and
at least five prior hours. Absolute difference is the magnitude; percentage
difference is signed relative to the median. A zero median leaves percentage
unknown. Statistics that cannot be safely represented remain unavailable.

## Privacy, freshness and continuity

The existing current unfiltered report read must establish the selected series
before any retained lookup. Fresh source registration and exact configured
public/admin identity, canonical Portal, case-sensitive account, report, resource
and metric fence the lookup. No backend source fingerprint or raw report/resource
name is exposed. Account changes, expiry and sign-out cancel and purge the
browser's private comparison query. Results are withheld if the session is no
longer valid. The retained lookup is bounded to 13 exact hourly endpoints and
uses the existing 365-day retention and storage caps.

Native interval time and retained capture time are different. Later captures may
correct an earlier hour; the result is explicitly retrospective. It does not
prove the values were available when that hour occurred. Existing opaque report
and resource references do not establish a report-definition version, statistics
reset, deletion/recreation or service redeployment epoch. **Continuity remains
unknown**, including for previously stored history. Native resources can also
represent a site or folder, so the interface does not assume every resource is
an individual service.

This comparison supplies no health verdict, anomaly threshold, saturation,
request distribution, cold-start estimate or slowdown cause. Database/host/log
correlation and lifecycle-aware baselines remain separate unfinished work.

## Native semantics

ArcGIS Enterprise 11.4 reports average response time in seconds. Native report
timestamps describe slice endings; null values indicate unavailable observations.
Requested aggregation cannot establish a native interval's width or manufacture
finer intervals. The existing retained rollup requires whole disjoint intervals
and matching positive request weights. See the primary
[11.4 Server statistics guidance](https://enterprise.arcgis.com/en/server/11.4/administer/windows/working-with-server-statistics.htm)
and [usage report data API](https://developers.arcgis.com/rest/enterprise-administration/server/queryreportdata/).

## Local proof record

The focused backend comparison gate passed **152 tests**, Ruff
and six-file formatting. An independent reviewer reproduced all 152 cases in
17.71 seconds and cleared the corrected oversized-integer overflow. Actual
ASGI cancellation during mandatory native capture and retained lookup proves
rollback and zero checked-out connections; late sign-out withholds private
results. Migrated SQLite, native weighted hours, restart, retention, namespace
isolation, current visibility and malformed/oversized/numerical evidence are covered.
Comparison-specific idle-expiry and storage-outage execution were not newly
reproduced; their existing shared boundaries were inspected. PostgreSQL execution
of this new comparison query remains unverified.

Root reproduced **19 fixture checks** in 7.73 seconds with lint/format clear.
The owner has a 2.1-second selected average, ten eligible prior hours, a 0.48-second
median and +337.5% difference; another account has no private prior history.
Missing/partial slots, corrections across restart and refusal before retained
lookup when the current catalog hides the report are covered.

The React data client, UTC-field and account-purge tests passed within the
**26-case frontend suite**; lint, formatting and TypeScript/production build
passed. Independent source review cleared the shared statistics layout class
correction and the final backend DTO alignment. Browser security has refused the
saved internal error page; no retry or workaround is authorized. Actual visual
acceptance remains pending until the human opens an allowed HTTP preview.

The separate synthetic comparison report and opt-in fixture seeding are test-only
and must never be presented as Portal observations. Existing fixture databases
and the earlier synthetic report retain their own behavior. No live Portal or
database contact, source writes, deployment or host settings are part of this slice.

Use `CONSOLE_FIXTURE_USAGE_COMPARISON=true` only with the test UI entrypoint and
a dedicated ignored `fixture-usage-comparison.sqlite3` database. The original
synthetic report and other fixture modes retain their earlier behavior. Seeding
uses the real current source namespace and collection/history projection, skips
existing native/bucket endpoints and never overwrites captured corrections.
