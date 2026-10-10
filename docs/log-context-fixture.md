# Synthetic Server logs-for-hour preview

This test-only preview exercises the connected hourly comparison and fresh Server
logs through the production source resolver, scoped readers, sessions, traces and
private storage. `CONSOLE_FIXTURE_LOG_CONTEXT=true` enables it and also enables the
existing owner-only comparison seed. Only exact lowercase `true` enables the
extension. Seeding skips existing retained buckets and never overwrites corrections.

Use **fixture-hosting**, the **Synthetic hourly average comparison** report and
its average-response series in Monitoring. The latest completed UTC hour has a
2.1-second native average, ten eligible private prior hours and a 0.48-second median
for the synthetic owner. **Read Server logs for this hour** scans three native
rows and keeps codes 7202/7201 at 250/0 ms. The native upper-boundary row 7203 is excluded
from the half-open hour; coverage is explicitly incomplete. Three weeks earlier,
code 7210 appears beside a missing retained usage hour. The prior day has genuinely
empty complete logs; this does not establish source health.

The scope label identifies synthetic fresh context. Safe fixed messages and opaque
references replace raw log text, machine, request and service names. Service
association, causality, clock synchronization and historical continuity remain
unknown. Native request references cannot open Console traces. The actual Console
response header links to the owner-private operation recorded for this request.

`fixture-owner` / `fixture-password` has seeded private comparison history.
`fixture-reader` / `fixture-password` can read fresh synthetic evidence but has no
owner baseline, saved collections or private operation access. Existing inventory
and report identities are preserved. The separate owned HTTPS service-probe source
continues to advertise no logs or usage reports and cannot be selected as context.

To run manually, use available loopback ports and a dedicated ignored database.
From the project root in the backend terminal:

```powershell
$env:CONSOLE_DATABASE_URL = 'sqlite+aiosqlite:///D:/Projects/Portal Console Administration/.runtime/fixture-log-context.sqlite3'
python scripts/backend.py migrate
$env:CONSOLE_FIXTURE_DATABASE_URL = $env:CONSOLE_DATABASE_URL
$env:CONSOLE_FIXTURE_ORIGIN = 'http://localhost:5176'
$env:CONSOLE_FIXTURE_LOG_CONTEXT = 'true'
$env:CONSOLE_WORKER_ENABLED = 'false'
python scripts/backend.py ui-fixture --port 8003
```

In a separate frontend terminal:

```powershell
$env:CONSOLE_API_TARGET = 'http://127.0.0.1:8003'
npm --prefix frontend run dev -- --port 5176 --strictPort
```

Open `http://localhost:5176/monitoring`, sign in with a synthetic account and read
the comparison report/series. Preserve existing preview databases and use another
port pair if these ports are occupied. These commands document manual startup;
this increment did not launch or reset a preview.

The focused gate is `python scripts/backend.py check --slice log-context-fixture`.
The owner gate passed 40 tests in 17.40 seconds and the independent rerun passed
all 40 in 17.61 seconds, with Ruff and three-file formatting clear. Source review
is clear. The
fixture adds no live contacts or source trust. Mounted/manual/responsive browser acceptance
remains pending under the saved-page security block; API/source proof does not
establish visual acceptance.
