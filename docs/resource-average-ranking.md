# Hourly average response ranking

Status: implemented and verified locally on 2026-10-20.
This is one checkpoint within the unfinished monitoring/performance roadmap.

## Operator workflow

Open **Retained service history**, choose a configured Server source and select
an existing report. **Compare resources for one hour** loads the last completed
UTC hour automatically. The table now includes **Average response time (seconds)**
alongside the five existing sum/max statistics. Resources with only a currently
visible average-response series are included too.

Choose **Show slowest 10** to select the average metric and show the ten highest
complete retained weighted averages. The selectors also allow other metric ranks
or **All returned resources**. Zero is a real complete value when supported by
positive request weights. Missing, invalid or incomplete averages remain unknown
and unranked; All keeps those resources visible. Ties use the private resource
reference. Ranking, paging and **View evidence** are local operations.

Within the selected whole-hour table, the average evidence panel shows the value,
eligibility reason and a verified observation time when available. It preserves
uncertainty about
missing or zero request weights. The existing optional deeper investigation stays
an explicit separate action. There is no automatic native service query, report
mutation or per-resource baseline expansion.

## Evidence and bounds

The existing native retention pipeline weights slice averages by matching native
request counts for the exact source/report/resource and interval. Two seconds for
nine requests and twenty seconds for one request produce **3.8 seconds**, rather
than the unweighted mean of eleven. Missing or mismatched weights, or zero total
request weight, withhold the average. This checkpoint reuses that retained value;
it does not recompute a
mean from arbitrary averages in the browser or require a new capture schema.

A complete average requires a finite value in seconds, exactly one completed
retained hour, 3600 covered seconds, positive native slice evidence, and no missing,
excluded or limiting evidence. Strict scalar/bucket validation and timestamp
checks precede projection. Only eligible or incomplete-hour records may retain a
bounded observation timestamp; other unavailable reasons withhold it. Legacy
hint-only payloads remain unknown rather than becoming zero or eligible.

All six metrics share the unchanged **40 metric/resource-pair** native bound.
This is not forty services per metric. Storage uses one grouped scalar SELECT and
at most one grouped bucket SELECT, with exact Portal/account/source fingerprint/
report and admitted tuples. Forty 4096-byte UTF-8 payloads remain the maximum
materialized payload budget. Average-only rows cannot expose historical count
metrics. The five-statistic response contract remains exactly five sum/max items.

Initial and final native visibility and source/session/clock checks apply to the
average as well as the five statistics. Lost average visibility removes its value
and metadata; a row with no remaining admitted metric disappears. Newly visible
averages require a fresh table read. The report read contact budget remains fixed
at fourteen in the synthetic integration peer for one or forty pairs. Sorting
and row details add no native or retained-storage requests.

Resources can overlap and coverage can be incomplete. These ranks describe this
bounded report's returned, currently admitted resources and retained evidence.
They do not establish full-site slowest services, lifecycle continuity, percentiles,
health, capacity or causation. Native resource paths remain private.

## Environment and remaining acceptance

The user's database monitoring target is **SQL Server**, as recorded in
[the environment profile](environment-profile.md). The Console history store
defaults to SQLite. Optional PostgreSQL compatibility is separate and is not a
prerequisite for this environment. This checkpoint does not install SQL Server
drivers, change runtime configuration, connect to SQL Server or migrate storage.

Synthetic and migrated temporary SQLite tests cover the weighted calculation,
unusable weights, true zero, average-only admission, shared bounds, visibility
changes, source/owner/session isolation, clocks and cancellation. Frontend tests
cover strict projection, timestamp/reason coherence, hidden metadata, ranking,
legacy unknown evidence and shared pair bounds. Synthetic proof is not live acceptance.

Focused backend owned98836 terminated successfully: **524 tests passed in 61.75
seconds**, Ruff and thirteen-file formatting clear. Consolidated owned16074
terminated successfully: **3,920 tests passed, 13 environment tests skipped and one
existing TestClient/httpx deprecation warning in 489.77 seconds**, Ruff and 377-file
formatting clear. No production or test file changed during the consolidated run.

Frontend: **196 tests passed in 1728.4055 ms**; formatting, zero-warning lint,
TypeScript and production build pass. Main chunk is 463.05 kB and retained history
is 95.27 kB. Independent local backend/frontend source and test reviews found no
blocking issue. Documentation review corrected individual-zero versus total-zero
weight wording and located the hour bounds in the surrounding table. All owned
runners are terminal. Existing staged work is preserved; no denied commit retry
is made.

Mounted keyboard/focus/responsive interaction and real Enterprise 11.4 report
visibility/capture coverage remain unverified under existing browser/startup
restrictions. Actual SQL Server ODBC/TLS/grants and native monitoring acceptance
remain environment setup work. No live Portal mutation, deployment, host changes,
external notification or new Anthropic source transfer is performed.

After reporting this checkpoint, wait for the user's next go-ahead. Keep the old
native Goal and scheduled automation paused. Roadmap steps 6/7 remain partial and
8–13 unfinished.
