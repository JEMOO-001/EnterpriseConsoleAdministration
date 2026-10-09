# Private native service usage history

Monitoring **Usage history** retains observations from existing Server usage
reports and presents five-minute or hourly UTC buckets. It never creates or
changes a Server report. This is service-report history; database counters and
Windows/IIS snapshots have separate [metric collection](metric-collectors.md)
storage and semantics.

## Setup and reads

Use the existing configured federation trust boundary and sign in with an account
that can read the selected report. The configured public/admin bases must match
the current Portal registration before Server contact. Empty configuration grants
no new destinations. Apply the versioned storage migrations from the repository
root with the configured migration identity:

```powershell
python scripts/backend.py migrate
python scripts/backend.py storage-status
```

Migration `0004_usage_history` adds canonical series, raw native slices and
materialized buckets. `0005_metric_collections` adds the separate database/host
snapshot store. Existing log/report collector selections can capture unfiltered
reports with a separate expiring backend identity; see
[monitoring collector setup](monitoring-collectors.md). Browser tokens are never
saved for schedules. Missed captures do not produce invented historical samples.

The operator explicitly selects a configured Server, existing report and current
resource/metric, then a UTC window. The browser offers one or seven days at
five-minute resolution, or one, seven, 30 or 90 days at hourly resolution, with
an editable UTC ending. Results use 50-row pages and expose coverage, missing and
excluded slices, retention limits and unknown values.

The read endpoints are:

- `GET /api/monitoring/history/series?source=alias&report_ref=reference` for the
  currently visible retained-series catalog.
- `GET /api/monitoring/history` with `source`, `report_ref`, `resource_ref`,
  `metric`, `resolution` (`five_minutes` or `hourly`), `from_time` and `to_time`
  for one series and an aligned window of one to 4096 UTC buckets.

Every endpoint first reads the existing **unfiltered** native report with the
current signed-in identity, confirms the live session and saves that full private
observation. It then checks the requested series before retained lookup. A native
report that cannot establish visible series returns
`503 HISTORY_SOURCE_NOT_VISIBLE`; a selected series absent from that report
returns `404 HISTORY_SERIES_NOT_VISIBLE`. Retained rows cannot substitute for
current authorization. A machine-filtered report cannot enter this canonical
full-report namespace.

`source_checked_at` describes the fresh visibility check. History `observed_at`
describes the latest retained capture for the selected series, which may be later
than the chosen display window. Neither timestamp establishes current service
health or complete historical coverage.

## Isolation and retention

Series are private to the canonical Portal, exact case-sensitive account,
configured source identity, report reference, resource reference and metric.
The backend-only SHA-256 source identity is derived from the configured canonical
public/admin pair after exact current registration checks. It is excluded from
HTTP input/output. Reusing an alias for a different target cannot return the
previous target's history. Session confirmation surrounds storage and response
work; sign-out, expiry and account transitions cancel and remove the browser's
private history and collector queries.

Raw slices retain 14 days by native ending. Materialized five-minute and hourly
buckets retain 365 days by bucket ending, subject to these finite caps:

| Stored evidence | Per account | Per Portal |
|---|---:|---:|
| Series | 40 | 400 |
| Raw native slices | 50,000 | 500,000 |
| Materialized buckets | 120,000 | 600,000 |

Each capture materializes at most the newest 4096 buckets per resolution for a
series; each query also admits at most 4096 buckets. Domain work is bounded to
50,000 native slices and 100,000 bucket touches. Serialized admission, native
age cutoffs and idle pruning apply to the retained store. Caps can shorten the
available history well below the nominal retention period. A missing retained
bucket is unknown, even if adjacent buckets exist.

## Aggregation and corrections

Native timestamps are interval endings. Only a preceding ending in the same
report establishes an interval's start; the first width stays unknown. The
builder accepts disjoint intervals wholly inside a requested UTC bucket.
Overlaps, coarse intervals crossing bucket boundaries, invalid/missing values and
uncovered time remain explicit limitations. Native intervals are never split,
interpolated or resampled into invented finer observations.

Request, failed-request and timed-out-request counts are summed. Maximum response
time and maximum running instances use the observed maximum. Average response
time uses matching native request-count intervals and a positive total weight;
missing weights, missing averages or zero total weight produce unknown. Response
time remains in native seconds. A partial sum or maximum describes only accepted
observations; `complete=false` and coverage reasons accompany it. Unknown is
distinct from a genuine zero. Numeric bound violations are unknown rather than
rounded or clamped.

Repeated captures merge by native ending. A newer capture can correct an existing
value, including replacing it with missing evidence. An older capture cannot
overwrite that newer value; contradictory equal-time observations become unknown.
Late or equal-time captures can still add compatible previously unseen intervals.
Before updating a bucket protected by a newer capture timestamp, storage must
exactly reconstruct the old bucket from the previous native slices and weights
whose endings survive the capped merge. Without that proof, materialized evidence
whose siblings have expired or been evicted stays protected. Updated buckets keep
the maximum observation timestamp. Changed request counts after average siblings
have expired invalidate the average instead of guessing new weights.

These rollups do not calculate percentiles, request rates, baselines, saturation,
database-counter deltas or health verdicts. Independently captured database
counters and overlapping IIS windows must not be summed into this service history.

The separate [hourly comparison](usage-comparison.md) can now compare a selected
complete native average-response hour with the same UTC weekday/hour in the
preceding 12 weeks. It requires five complete prior hours and leaves continuity
unknown. The rollup itself still supplies no request distribution or health verdict.

## Local verification — 2026-10-09

The focused command `python scripts/backend.py check --slice history` passed
71 tests with lint/format checks; an independent reviewer separately reran all
71 cases and cleared the final correction. Migrated repository regressions
reproduce late older captures, equal-time compatible additions and cap eviction,
alongside isolation, current visibility, retention, numerical/coverage bounds,
weight corrections and lease rejection.

The combined backend gate passed **1,294 tests**, with 13 environment skips and
one existing Starlette TestClient deprecation warning; Ruff and 187-file formatting
passed. Frontend **19 tests**, lint, formatting, TypeScript and production build
passed, with a further format/build check after the narrow label changes.

Synthetic desktop/mobile review exercised complete, partial and unknown buckets,
weighted averages, six-page navigation, a real two-source metric job and paused
schedule, and saved database/host reads with exact int64 and native zero values.
The history table's horizontal region is focusable and mobile overflow stays
contained; horizontal keyboard movement was not established by the immediate
ArrowRight measurement. A fresh independent bounded UI review cleared the source
and captures in `.impeccable/review/monitoring-history-metrics`.

This proves the local bounded increment. Native database/agent setup, live Portal
permissions and shared deployment still require environment verification. Console
and IIS integration into Logs Center and the remaining roadmap are separate work;
whole-roadmap consolidated verification and final handoff remain owed.
