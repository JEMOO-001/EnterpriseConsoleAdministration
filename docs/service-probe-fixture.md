# Synthetic Server and service probe preview

The test-only UI fixture can expose the configured Server information and service
empty-count controls without contacting a live Portal or Server. Set
`CONSOLE_FIXTURE_SERVICE_PROBES=true` before starting the fixture. Only the exact
lowercase value enables it; the default preserves the existing fixture.

The selector names are **Synthetic owned HTTPS probe Server** and **Synthetic
owned HTTPS empty-count layer**. They target a bounded ephemeral localhost HTTPS
peer. Its public test certificate is trusted only by the isolated fixture client;
host trust and production configuration are unchanged. Portal registration and
Server credential exchange are fixed synthetic admission responses. The final
Server information, layer metadata and query reads use the owned HTTPS peer.

The synthetic Server selection advertises no logs, live tail or usage reports.
The original inventory, report, collector and private comparison sources retain
their existing identities. The optional usage-comparison fixture can be enabled
alongside this extension.

Sign in using the existing synthetic accounts. `fixture-owner` / `fixture-password`
gets an actual integer zero from the fixed empty-count query. `fixture-reader` /
`fixture-password` gets an HTTP200 ArcGIS400 query failure while its Portal session
remains valid. Console recording completion and query success remain separate.
Server information is anonymous only after current synthetic admission.

Layer metadata establishes the reusable HTTPS connection before the query. The
query therefore omits unobserved connection/TLS phases rather than borrowing the
metadata timing. Zero count establishes neither zero database work nor source
health. Private retained evidence survives storage reopening without another
source read; accounts cannot read each other's retained results.

For a manual preview, use a dedicated ignored database and available loopback
ports. From the project root in the backend terminal:

```powershell
$env:CONSOLE_DATABASE_URL = 'sqlite+aiosqlite:///C:/projects/Portal Console Administration/.runtime/fixture-service-probes.sqlite3'
python scripts/backend.py migrate
$env:CONSOLE_FIXTURE_DATABASE_URL = $env:CONSOLE_DATABASE_URL
$env:CONSOLE_FIXTURE_ORIGIN = 'http://localhost:5175'
$env:CONSOLE_FIXTURE_SERVICE_PROBES = 'true'
$env:CONSOLE_WORKER_ENABLED = 'false'
python scripts/backend.py ui-fixture --port 8002
```

In a separate frontend terminal:

```powershell
$env:CONSOLE_API_TARGET = 'http://127.0.0.1:8002'
npm --prefix frontend run dev -- --port 5175 --strictPort
```

Open `http://localhost:5175/performance`. Stop existing foreground previews if
they already occupy these ports; preserve their databases. These setup commands
are guidance and have not been executed for this extension.

The focused fixture gate is `python scripts/backend.py check --slice service-fixture`.
The builder gate passed35 tests in14.01s, including the existing Portal, operation
and usage-comparison fixture checks. Ruff and all four fixture files passed.
Real ASGI/TLS checks cover exact opt-in/default-off behavior, safe local catalogues,
fixed final requests, query reuse, private reload/reader refusal, actual cancellation,
handler/client cleanup and rejected arbitrary paths, parameters and credentials.
Independent source review cleared the extension; its35-case rerun passed in13.94s
with Ruff and four-file formatting. Retained expiry uses existing production/API
proof and was not newly reproduced in this fixture. These checks do not establish
mounted browser, keyboard, double-click or responsive acceptance. Those remain
pending under the saved-page browser-security block; no blocked action is retried.
