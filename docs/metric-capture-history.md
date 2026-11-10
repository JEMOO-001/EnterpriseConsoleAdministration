# Retained host and database capture history

Monitoring → Usage history now offers **Host and database captures for this hour**
beside the hourly response comparison and Server log context. Choose a granted host
or database source and explicitly select **Read saved captures**. It uses the UTC
hour field above. Changing the source, kind or hour does not start a history read.
Source catalogs contain only currently granted aliases; no connection details are
sent to the browser.

This is an initial timeline aid. The operator chooses the metric source; the Console
does not establish that the selected report resource depends on that host or database.
Time overlap supplies context, not a slowdown cause. Lifecycle-aware baselines,
verified dependency association, change markers and a unified investigation remain
unfinished.

## Time and evidence contract

`GET /api/monitoring/metric-history` accepts exactly one each of `kind`, `source`
and `hour_start`. Kind is `host` or `database`. The hour must be aware UTC, exactly
aligned, completed, and begin within the preceding 14 days. The half-open interval
includes the beginning and excludes the ending.

Selection uses **Console capture time** (`collected_at`). A captured report can
contain an earlier native sample. The table separately displays capture time,
source-read time, native sample time and Windows sample time, all in UTC. It never
moves native readings into the capture hour or claims continuous period coverage.
Later captures do not manufacture readings for missing hours.

The result contains at most 80 snapshots, oldest first with an opaque-ID tiebreaker.
Existing retention keeps at most 14 days, 80 snapshots per account/kind and 1000
per Portal/kind; these caps can shorten history. Empty history means no retained
matching captures. It does not mean the source had no activity or was healthy.

Only Windows CPU/memory, explicitly configured Windows network-interface counters,
explicitly configured disk-latency volumes and existing database aggregate metrics
are projected. Network items keep their opaque alias and exact unsigned-64 decimal
text; snapshots retained before this field existed project an empty list (see
`docs/windows-network-metrics.md`). Disk-latency items keep their separate opaque
alias, closed state, exact completed-operation text, observed window and
counter-delta means. Older snapshots project an empty list (see
`docs/windows-disk-latency.md`). The optional system handle count projects as
`windows.handles` with its closed state and exact integer count; snapshots without it
project `null`, which means not reported (see `docs/windows-handles.md`). The optional
restart indicators project as `windows.restart_indicators`: exactly three fixed
presence checks, each with its closed observed, not-observed or unknown state.
Snapshots without them project `null` (not reported, never "not observed"). Each
capture row has a disclosure: its summary gives the counts, and expanding it shows
that capture's own named checks, states and fixed reasons. The capture view shows
the fixed restart note once when any capture carries them (see
`docs/windows-restart-indicators.md`).
Host captures also project the reported clock comparison as `clock`: its closed state,
the exact microsecond interval and the agent stamp and Console request bracket times.
The complete stored host result is validated before projection; the capture then
re-checks the invariants it still represents (sample state, read time, availability).
Database captures and snapshots retained before this field project `null`, which means
not recorded; nothing is filled in (see `docs/host-clock-observations.md`).
Disk-capacity IDs, IIS records, raw messages, query text, credentials, physical source details,
native interface identity and backend fingerprints are omitted. Genuine zero remains zero; missing/invalid
values stay explicit. Database counter text preserves signed-64-bit values exactly.
Engine, connected-database/current-container scope and available statistics-reset
metadata remain visible. Counters are independent source totals and are never
summed or converted into rates. Original source completeness is separate from
period coverage, which is always unestablished.

## Authorization and bounds

Before opening storage, the Console confirms the verified session, current exact
source grant and current backend source identity. It repeats those checks around
awaited work and before returning. Exact canonical Portal, case-sensitive account,
kind, source and fingerprint filter the SQL query. A reused alias with a different
configured target cannot expose the old target's captures. Relogging into the
same authorized account can read its history; other accounts cannot.

The query has an 8 MiB aggregate stored-payload bound and the existing 2 MiB
per-snapshot bound. SQL counts UTF-8 bytes and withholds payloads before returning
an over-budget result to Python; the request fails safely without partial evidence.
Post-wait clock/retention checks and existing native-evidence sanitization prevent
expired values from reappearing. Invalid or regressing clocks withhold results.
No schema migration or new native operation is added.

Browser requests validate the selected source/hour and the rendered DTO before
displaying evidence. Account changes, expiry and sign-out cancel and remove this
private query family. Rereads, errors and changed selections hide previous results.
There is no polling, automatic retry, new native metric sample or source mutation.
The read does not create a native trace or extend the backend session idle timer.

## Local verification

Focused backend gate: `python scripts/backend.py check --slice metric-history`.
The initial run passed 87 tests in 24.76 seconds with Ruff/six-file formatting
clear. A subsequent PostgreSQL-only byte-count expression fix explicitly converts
text to UTF-8 before counting. Full backend verification then passed3206 tests,
13 environment skips and one existing TestClient warning in393.64 seconds, with
Ruff/322-file formatting clear. This full proof predates the later test-only seeded
UI fixture; its focused55 tests passed in19.52 seconds with Ruff/three-file formatting
and independent helper/test/wiring review clear. See
[implementation status](implementation-status.md).

Real migrated temporary SQLite tests cover half-open hours, native versus capture
timestamps, zero/unknown values, metadata corruption, privacy, exact ownership and
source identity, retention, caps, aggregate payload bounds including Unicode/NUL,
clock/source/session changes during waits and cancellation/connection release.
Actual ASGI tests prove grant checks precede SQL and native-free saved reads.
Independent local source/API/storage/test review found no remaining material issues
after the UTF-8 byte-count correction.

Frontend verification passed 97 tests, lint, formatting, TypeScript and production
build. Synthetic adapter/cache tests cover malformed rendered fields, exact counters,
selection mismatch, hour boundaries, account purge and late-result cancellation.
Independent frontend review cleared the strict parser and the catalog-gated error
state correction. Existing components/tokens are reused; no dependencies/assets
were added. Mounted, responsive and actual React lifecycle verification remains
pending under the existing browser restriction. PostgreSQL execution of this new
query and real environment verification are also pending. Synthetic tests do not
establish product-wide or deployment acceptance.

## Synthetic seed for manual testing

Only the test UI entrypoint recognizes `CONSOLE_FIXTURE_METRIC_HISTORY=true`.
It creates four explicitly synthetic owner-private captures in the latest completed
UTC hour: two database and two Windows captures. Examples include zero, an exact
signed-64-bit counter, a missing counter, CPU zero and an unavailable first CPU sample.
Some native timestamps deliberately precede the capture hour. No native source is
sampled during seeding. The scope label identifies synthetic capture history.

Use a dedicated ignored fixture database, preserving any existing preview database.
From the project root in the backend terminal:

```powershell
$env:CONSOLE_DATABASE_URL = 'sqlite+aiosqlite:///D:/Projects/Portal Console Administration/.runtime/fixture-metric-history.sqlite3'
python scripts/backend.py migrate
$env:CONSOLE_FIXTURE_DATABASE_URL = $env:CONSOLE_DATABASE_URL
$env:CONSOLE_FIXTURE_ORIGIN = 'http://127.0.0.1:5174'
$env:CONSOLE_FIXTURE_METRIC_HISTORY = 'true'
$env:CONSOLE_FIXTURE_USAGE_COMPARISON = 'true'
$env:CONSOLE_WORKER_ENABLED = 'false'
python scripts/backend.py ui-fixture --port 8001
```

In a separate frontend terminal:

```powershell
$env:CONSOLE_API_TARGET = 'http://127.0.0.1:8001'
npm --prefix frontend run dev -- --port 5174 --strictPort
```

Open `http://127.0.0.1:5174/monitoring/history` and sign in with
`fixture-owner` / `fixture-password`. Read the existing reports for **fixture-hosting**,
then read a visible report's series and select average response time in seconds.
Use the latest completed UTC hour already offered in the hour field. In the capture
section choose **synthetic-db-complete** or **fixture-host-complete**, then select
**Read saved captures**. The reader account has no grant for these two sources.
The comparison seed flag is independent and only supplies additional private usage
history; it does not prove an association with either metric source.

Seeding checks the current owner/source fingerprint and preserves any existing
capture in that matching hour. Reopening the fixture retains saved IDs and corrections.
Existing retention caps still apply. A new completed hour receives its own seed on
the next fixture start; no polling or native sample is added. Off, `TRUE` and `1`
do not enable the extension. Other fixture modes retain their existing behavior.
Choose another unused database/port pair if necessary; do not reset a shared preview.
These commands document manual startup. No preview was launched for this increment.

Focused seed verification uses
`python scripts/backend.py check --slice metric-history-fixture`. It passed55 tests
in19.52 seconds after correcting a new test's assumption about the unchanged existing
two-report catalog. No production behavior was changed to satisfy that assertion.
