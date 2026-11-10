# Synthetic temporary logging workflow

This test-only extension exercises the production preview, apply, saved status,
recheck and recovery worker against fixed mock Portal and Server responses. It
never edits a real Portal or Server. The source label identifies synthetic data.
Production logging feature and worker defaults remain disabled.

Only `CONSOLE_FIXTURE_LOG_DEBUG=true` enables it. The optional
`CONSOLE_FIXTURE_LOG_DEBUG_OUTCOME` accepts `reported` (default) or `timeout`.
With the extension off, all four logging configuration fields are explicitly
disabled or empty, and the existing Server missing-retention example is preserved.

## Start the fixture manually

Use the development prerequisites in [RUN-DEV.md](../RUN-DEV.md). In a backend
terminal at the project root, choose a new dedicated ignored fixture database:

```powershell
$env:CONSOLE_DATABASE_URL = 'sqlite+aiosqlite:///C:/projects/Portal Console Administration/.runtime/fixture-log-debug-reported.sqlite3'
python scripts/backend.py migrate
$env:CONSOLE_FIXTURE_DATABASE_URL = $env:CONSOLE_DATABASE_URL
$env:CONSOLE_FIXTURE_ORIGIN = 'http://127.0.0.1:5174'
$env:CONSOLE_FIXTURE_LOG_DEBUG = 'true'
$env:CONSOLE_FIXTURE_LOG_DEBUG_OUTCOME = 'reported'
python scripts/backend.py ui-fixture --port 8001
```

In a separate frontend terminal at the project root:

```powershell
$env:CONSOLE_API_TARGET = 'http://127.0.0.1:8001'
npm --prefix frontend run dev -- --port 5174 --strictPort
```

Open `http://127.0.0.1:5174/monitoring` and sign in as `fixture-owner` with
`fixture-password`. These are synthetic fixture credentials. The existing
`fixture-reader` account uses the same fixture password and has no logging-change
grant. Preserve existing preview databases; choose another unused database name
and matching origin/port pair when necessary. Stop foreground servers with Ctrl+C.
These are manual startup instructions; this increment did not launch a preview.

## Exercise the two scenarios

Under **Logs Center → Current logging settings**, select **Portal** or
**fixture-hosting**. Portal starts at OFF and Server at WARNING. Both expose complete
settings, including zero retention and zero Server error-report count. Preview
verifies the original account and a distinct synthetic recovery account. Review
the source-wide impact, confirm, then apply the fixed FINE level for 15 minutes.
The fixed mock edit requires preservation of every supported setting.

With `reported`, the mock acknowledges the edit. Saved status records the request
outcome separately from observed settings; **Recheck source now** reads fresh
evidence. The worker retains the original 15-minute restoration deadline. This
fixture does not shorten production deadlines.

For a separate timeout run, stop the fixture, choose a fresh dedicated database
(for example `fixture-log-debug-timeout.sqlite3`), repeat its migration/setup, and
set `CONSOLE_FIXTURE_LOG_DEBUG_OUTCOME=timeout` before starting. The first original
edit in that process changes the mock level to FINE, then loses its response.
The Console must show unknown request completion and require attention. Recheck
can observe FINE, but does not settle that unknown request or release its lock.
Reapplying the consumed preview must be refused without another native edit.

Mock native settings reset on each fixture lifespan; saved actions persist in the
selected fixture database. Restarting this mock cannot prove recovery continuity
against a real persistent source. Preserve unknown-action history and use a new
database for a new scenario; do not treat a reset mock as restored evidence.

## Verification and limits

`python scripts/backend.py check --slice log-debug-fixture` passed 49 tests in
23.11 seconds, with Ruff and five-file formatting clear. Actual ASGI/lifespan
tests cover Portal/Server flows, owner/reader boundaries, private saved reads,
fixed native forms, separate credentials, timeout-after-FINE, retained locks and
prevention of replay. Independent local source/test/runner review found no
material issues.

The preceding production API/UI checkpoint passed the full backend gate
(3140 tests, 13 environment skips) and frontend gate (88 tests, lint, formatting,
types and build). Those results predate this test-only fixture extension.
Mounted, responsive and actual React lifecycle checks remain pending under the
existing browser restriction. No live ArcGIS 11.4 compatibility, credential setup,
or deployment acceptance is established. See the [workflow contract](temporary-detailed-logging.md).
