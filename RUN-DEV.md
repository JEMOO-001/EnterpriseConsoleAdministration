# Run the development environment on Windows

Use two PowerShell terminals: one for the FastAPI backend and one for the React
frontend. Keep both terminals open while using the Console.

Your confirmed database monitoring target is **SQL Server**. The Console's own
local history store defaults to SQLite; PostgreSQL is an optional alternative,
not a prerequisite for this setup. See [the environment profile](docs/environment-profile.md)
and [SQL Server driver and monitoring setup](docs/sqlserver-transport.md).

## Daily startup

These commands assume dependencies are installed and the database is migrated.
For a new checkout, complete the first-time setup below first.

### Terminal 1 — backend

```powershell
cd 'D:\Projects\Portal Console Administration'
python scripts/backend.py serve
```

Backend address: **http://127.0.0.1:8000**. Wait for the application startup message.
The project helper automatically uses the root `.venv`; activating it is unnecessary.

### Terminal 2 — frontend

```powershell
cd 'D:\Projects\Portal Console Administration\frontend'
npm run dev
```

Open **http://127.0.0.1:5173** in your browser. Vite forwards `/api` requests and
WebSockets to the backend on port 8000.

The backend's `CONSOLE_ORIGIN` setting must match the exact browser address, with
no trailing slash. The default is `http://127.0.0.1:5173`. Use that address
consistently; `localhost` and `127.0.0.1` are different browser origins.

### Stop or restart

Press **Ctrl+C** in each terminal to stop its server. Run its startup command again
to restart. Restarting the backend ends existing in-memory Console sessions;
sign in again. Saved records remain in the configured database.

## First-time setup

Install Python 3.12+ and Node.js 22.12+ or 24. This workspace was verified with
Python 3.14 and Node.js 24. Check your installed versions:

```powershell
python --version
node --version
npm --version
```

From the project root, create the environment and install the locked dependencies:

```powershell
cd 'D:\Projects\Portal Console Administration'
python -m venv .venv
python -m pip --python .venv install -r backend/requirements-dev.lock
```

If the checkout has no root `.env` yet, create it with:

```powershell
Copy-Item .env.example .env
```

Preserve an existing `.env`; do not replace its settings or credentials. The
default Portal is `https://map.foe.gov.eg/portal`. Keep credentials in backend
configuration, never in frontend environment files or Git.

Inspect the configured database and apply its versioned migrations before startup:

```powershell
python scripts/backend.py storage-status
python scripts/backend.py migrate
```

The default database is `.runtime/console.sqlite3`. Migration updates its schema;
do not delete the database to fix a migration error. Custom PostgreSQL deployments
use their configured migration identity; see
[operation storage guidance](docs/operations-increment.md).

Install frontend dependencies:

```powershell
cd 'D:\Projects\Portal Console Administration\frontend'
npm ci
```

Then use the two daily startup terminals above. Optional Oracle/SQL Server drivers
and agent connections are not required to start the basic Console.

Optional Data Store validation stays disabled until a backend operator sets
`CONSOLE_DATA_VALIDATION_ENABLED=true` and adds exact grants (and, for one machine,
declared selectors) in `.env`; see [Data Store validation](docs/data-store-validation.md).
The `migrate` command above creates its storage table. Leave it disabled while the
native 11.4 behaviour of the target Server has not been accepted.

## Alternative ports

If the default ports are occupied, use a matched backend target and browser origin.
The following example uses backend 8002 and frontend 5175.

Terminal 1:

```powershell
cd 'D:\Projects\Portal Console Administration'
$env:CONSOLE_ORIGIN = 'http://127.0.0.1:5175'
python scripts/backend.py serve --port 8002
```

Terminal 2:

```powershell
cd 'D:\Projects\Portal Console Administration\frontend'
$env:CONSOLE_API_TARGET = 'http://127.0.0.1:8002'
npm run dev -- --port 5175 --strictPort
```

Open **http://127.0.0.1:5175**. These environment overrides apply only to their
terminal and its child processes. Closing the terminals discards these overrides.
Choose unused ports; do not stop an unrelated process to make room.

## Common problems

| Symptom | What to check |
|---|---|
| Backend says to create `.venv` | Complete the backend dependency setup from the project root. |
| Frontend cannot find Vite or a package | Run `npm ci` inside `frontend`. |
| Port is already in use | Keep an existing development server if appropriate, or use the matched alternative-port example. Vite uses strict ports. |
| UI loads but API requests fail | Confirm the backend started successfully and the frontend proxy points to its port. |
| Sign-in or write-protection checks reject the origin | Match `CONSOLE_ORIGIN` to the browser address exactly, including its port; restart the backend after changing it. |
| Storage is unavailable or migrations are missing | Read the backend error, inspect `storage-status`, then apply migrations using the correct configured database. |
| Startup rejects collector settings | Configure the separate collector username/token/timezone-aware expiry together, or leave all three unset when no collector identity is configured. |
| Search shows public results only | Sign in through the Console. Signing in to a separate Portal tab does not sign in to this app. |

Use a single backend process without reload or multiple workers for the current
in-memory session implementation. `npm run preview` serves a frontend build and
does not provide the development API proxy.

## Optional development checks

From the project root:

```powershell
python scripts/backend.py check
```

From `frontend`:

```powershell
npm test
npm run lint
npm run format:check
npm run build
```

The regular backend tests use synthetic upstream peers and temporary storage.
For a synthetic browser preview instead of the configured Portal environment,
use the separate [preview fixture guide](docs/service-probe-fixture.md); keep its
database and origin separate from normal development.
The [Server logs-for-hour preview](docs/log-context-fixture.md) uses a separate
opt-in flag and database for native hourly comparison with fresh synthetic logs.
