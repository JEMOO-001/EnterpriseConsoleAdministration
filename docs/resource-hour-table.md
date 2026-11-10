# Completed-hour resource comparison table

Status: implemented and verified locally on 2026-10-20; focused and consolidated
checks and independent local source reviews pass.
This checkpoint does not complete the performance or administration roadmap.

The next checkpoint extends this original five-metric table with retained weighted
averages and a slowest-10 choice; see [hourly average ranking](resource-average-ranking.md).
The user's monitoring database is SQL Server; [environment details](environment-profile.md)
distinguish it from optional Console-history storage compatibility. The original
checkpoint description and verification below remain historical evidence.

The authorized checkpoint adds a browsing table for the resources currently
returned by one selected existing Server usage report and one completed UTC hour.
The last completed hour loads automatically after a report is selected. Filtering,
sorting, ranking and pagination use that bounded response locally.

Only complete retained RequestCount, RequestsFailed, RequestsTimedOut,
RequestMaxResponseTime and ServiceRunningInstancesMax evidence can receive a rank.
Genuine zero values qualify. Partial, invalid, missing and no-longer-visible
evidence must remain distinguishable. Requests use sum; response seconds and sampled
running instances use max. No averages, percentiles, rates, capacity or health verdict
are inferred. Resources may overlap; rows must never be added into a site total.

The current native report admits at most 40 metric/resource pairs. The roster is
not a complete site inventory. Private retention may contain fewer pairs across all
reports. Native reads can save the existing Console capture. The table acquires
retained evidence in one bounded batch and rechecks the original source, session
and native visibility before releasing results. Newly visible pairs require a new
read; lost visibility masks retained evidence. Resource paths remain private.

Acceptance requires strict scope/time models, exact actor/source storage isolation,
UTF-8 payload bounds, visibility-change handling, cancellation and clock checks,
session-bound frontend projection/cache behavior, meaningful synthetic tests and
independent local review. Browser, actual PostgreSQL and real Server acceptance
remain separate pending requirements. No live mutation or deployment is authorized.

## Operator workflow

Open **Retained service history**, choose a Server source and select **Read existing
reports**. Once an existing report is selected, **Compare resources for one hour**
loads the last completed UTC hour automatically. This table does not require
**Read visible series** or a resource ID. Choose another completed UTC hour within
90 days to read that hour. **Refresh resource table** explicitly repeats the read.
There is no polling, focus/reconnect refresh or automatic retry.

**Rank complete hours by** selects one of the five supported metrics. **All returned
resources** shows every admitted row; **Top 10 complete hours** includes only rows
with complete retained evidence for that metric. Sort order is descending, with
private resource reference as the deterministic tie breaker. Complete zero values
rank normally. The eligibility count remains visible. Twenty-row pages and sorting
operate locally without fetching each resource. Rows can represent overlapping
service, folder or site resources, so no combined total is computed.

Select **View evidence** to inspect coverage, native/missing/excluded slice counts,
observation times and limitations for all five metrics. These categories may
overlap. An optional **Investigate this resource and hour** button is available
only when the final report exposes one average-response series in seconds. Opening
that panel reads the existing metric-source catalogs; **Collect hour evidence**
then explicitly uses the existing hourly investigation. The table itself does not
read logs, issue service queries, sample metrics or alter native sharing/settings.

## Implementation and boundaries

The fixed `GET /api/monitoring/history/resource-hour` accepts exactly one `source`,
`report_ref` and `hour_start`. Timestamps must be aligned, aware UTC and completed
within 90 days; nonzero UTC offsets, duplicate fields, unknown selectors and
numeric/naive timestamps are refused. Signed-in Reader authority and the original
session lease remain required. The operation uses the existing monitoring report
policy and trace handling, with no new grant or destination selector.

One initial native report establishes the roster, records the usual Console usage
capture and admits the retained batch. One final native report and registration
recheck confirm the original configured source and private fingerprint. The
synthetic integration peer records 14 native contacts for either one or forty
resources: two report read sequences and a final registration read. It is a fixed
bounded report read, not one native request per row. No report is created or edited.

Retained SQL uses exact Portal, case-sensitive account key/name, configured source,
backend source fingerprint, report and admitted `(resource_ref, metric)` tuples.
One grouped scalar SELECT and at most one grouped bucket SELECT replace per-row
reads. SQL materializes only a validated-length 32-byte series ID, a fixed expected
unit, and at most forty 4096-byte UTF-8 payloads (160 KiB maximum). Duplicate,
oversized, malformed or incoherent retained evidence is withheld. The existing
strict statistic builder preserves complete, partial, missing, invalid and no-longer-
visible states and validates units, numeric values, coverage and timestamps.

UTC and monotonic clocks, completed-hour retention, original source configuration
and session are checked around asynchronous work and after shielded transaction
release. The queue-inclusive operation deadline is 90 seconds. Final statistic
visibility can remove evidence; it cannot acquire new pairs from history. Rows
with no remaining admitted metric disappear entirely. `visibility_changed` refers
to those statistic pairs, rather than every possible native report metadata change.
Initial and final native projection completeness never establish whole-site or
historical coverage, synchronized snapshots, lifecycle continuity or causation.

The frontend independently projects only rendered fields, binds exact source,
report, hour and microsecond timestamps, caps rows and admitted metric cells at
forty and reuses the five-metric coherence checks. Queries use the existing private
`usage-history` cache family and consumed abort signals. Source/report changes,
session transitions, rereads, errors and pending work hide prior table evidence.
Row selection is local; a fresh response resets the old detail selection. Multiple
hour-investigation panels now use unique accessible IDs.

## Verification and remaining acceptance

Fresh focused backend: **294 tests passed in 32.97 seconds**, Ruff and seven-file
formatting clear. The initial run found a strict JSON nested-datetime reopening
regression and a success fixture using a non-UTC offset. The model now revalidates
nested typed objects after strict parsing, preserving JSON and copied-Python
validation. The fixture uses canonical UTC and explicitly tests nonzero-offset
refusal. Migrated SQLite tests cover exact-pair/owner/source isolation, the two-
SELECT bound, forty pairs, scalar/payload corruption, UTF-8 size, duplicate groups,
partial/zero/unknown evidence, cancellation and session/source/clock changes.

Fresh frontend: **191 tests passed in 1950.5221 ms**, zero-warning lint, formatting,
TypeScript and production build pass. Main chunk remains 463.05 kB; history chunk
is 91.31 kB.
Projection, exact scope/UTC, forty-cell bounds, zero/tie/partial ranking, fixed GET,
private-field omission, session purge and ignored late-401 cancellation are tested.
Malformed successful JSON produces a fixed error rather than exposing parser body
text, while genuine structured session errors retain shared recovery. The final
two-file hardening and its actual malformed-response regression passed independent
local review and the refreshed frontend gates.
Independent local source review found no demonstrated native/API or frontend
blocker; the forty-cell frontend guard mirrors the strict public backend model.
Final consolidated backend owned93942 terminated successfully: **3,851 tests
passed, 13 environment-dependent tests skipped and one existing TestClient/httpx
deprecation warning in 496.14 seconds**. Ruff and 374-file formatting passed. No
production or test file changed during that run; all owned runners are terminal.

The first consolidated run exposed an existing session idle-expiry rounding defect
in unrelated history/performance security assertions. Subtracting two monotonic
floats could produce just under 900 seconds at the exact computed idle deadline.
A deterministic binary-exponent-boundary test reproduced the live-token failure,
with the immediately preceding representable instant remaining valid. The narrow
fix compares against `last_seen + IDLE_SECONDS`, matching the existing advertised
deadline; no tolerance, timeout extension or weakened assertion was introduced.
Independent review confirmed the actual comparison and regression design. The
expanded focused group includes the existing authentication, logging-history and
performance API assertions. Fresh focused proof after the fix: **376 tests passed
in 48.38 seconds**, Ruff/nine-file formatting clear. The human resumed final
verification on2026-10-20 after ordinary usage became available; the consolidated
backend rerun and actual final security-diff review resumed. The actual one-line
security fix and deterministic regression passed independent source review.

The next consolidated run passed 3850 tests with13 environment skips and one
existing TestClient warning, but one existing Oracle refused-kill test received a
legitimate competing TIMEOUT result. The production overall budget includes all
read/cleanup phases and correctly preserves cancellation. A reviewed test-only
deadline override now leaves its unchanged30-second outer guard in control, keeping
strict CONNECTION_FAILED, retained-metric, still-alive, actual cleanup and privacy
assertions. The separate3-second service deadline test is unchanged. Oracle
production sources and deadlines are unchanged. Fresh Oracle checks: **147 tests
passed in19.69 seconds**, Ruff/eight-file formatting clear. The final consolidated
pass recorded above includes this correction; no startup-only cause is inferred.

Mounted React, actual keyboard/focus/date selection/paging/scrolling and narrow
layouts remain pending under the existing browser/startup restriction. Actual
PostgreSQL query/cancellation behavior and real Enterprise 11.4 report visibility,
credentials and capture coverage remain unverified; SQL compilation and synthetic
peers are not production proof. No live Portal mutation, runtime migration,
deployment, host change or external notification was performed. Reviews remain
local with no new Anthropic source transfer. Steps 6/7 remain partial and 8–13
unfinished. Report this checkpoint and wait for the next human go-ahead; keep the
automation paused and the old native Goal unchanged.
