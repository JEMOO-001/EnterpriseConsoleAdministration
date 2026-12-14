# Run the development environment

Use two terminals: one for the FastAPI backend and one for the React frontend. Keep
both open while using the console. The commands below work in bash or zsh; the
PowerShell equivalents are noted where they differ.

## Daily startup

These commands assume dependencies are installed and the database is migrated. For a
new checkout, complete the first-time setup below first.

### Terminal 1, backend

```bash
cd /path/to/enterprise-console
python scripts/backend.py serve
```

Backend address: **http://127.0.0.1:8000**. Wait for the application startup message.
The project helper uses the root `.venv` automatically; activating it is unnecessary.

### Terminal 2, frontend

```bash
cd /path/to/enterprise-console/frontend
npm run dev
```

Open **http://127.0.0.1:5173** in your browser. Vite forwards `/api` requests and
WebSockets to the backend on port 8000.

The backend's `CONSOLE_ORIGIN` setting must match the exact browser address, with no
trailing slash. The default is `http://127.0.0.1:5173`. Use that address consistently;
`localhost` and `127.0.0.1` are different browser origins.

### Share it with colleagues (optional)

By default both servers accept connections from this machine only. To let other people on
a trusted local network use the console, add this line to `.env` and restart both servers:

```dotenv
CONSOLE_LISTEN_LAN=true
```

(For a one-off, `python scripts/backend.py serve --lan` and `npm run dev:lan` do the same.)
Colleagues browse to `http://<this-machine-LAN-IP>:5173` and sign in with their own Portal
account, so each person can do only what their Portal role allows. Setup and connection
changes still only work on this machine. The console has no roles of its own yet, and
the connection is plain HTTP. Do not do this on an untrusted
network, and never port-forward the console to the internet.

### Stop or restart

Press Ctrl+C in each terminal to stop its server, then run its startup command again.
Restarting the backend ends existing in-memory console sessions, so sign in again. Saved
records remain in the configured database.

## First-time setup

Install Python 3.12+ and Node.js 22.12+ or 24. Check the installed versions:

```bash
python --version
node --version
npm --version
```

From the project root, create the environment and install the locked dependencies:

```bash
python -m venv .venv
python -m pip --python .venv install -r backend/requirements-dev.lock
```

If the checkout has no root `.env` yet, create it:

```bash
cp .env.example .env            # PowerShell: Copy-Item .env.example .env
```

Set your own Portal address in `.env`:

```dotenv
CONSOLE_PORTAL_URL=https://portal.example.com/portal
```

Keep credentials in backend configuration, never in frontend environment files or in
Git.

Inspect the configured database and apply its versioned migrations before startup:

```bash
python scripts/backend.py storage-status
python scripts/backend.py migrate
```

The default database is `.runtime/console.sqlite3`. Migration updates its schema; do not
delete the database to fix a migration error. PostgreSQL deployments use their configured
migration identity; see [operation storage guidance](docs/operations-increment.md).

Install frontend dependencies:

```bash
cd frontend
npm ci
cd ..
```

Then use the two daily startup terminals above. Optional Oracle or SQL Server drivers and
agent connections are not required to start the basic console; see
[SQL Server setup](docs/sqlserver-transport.md) and
[Oracle setup](docs/oracle-transport.md) if you want native database metrics.

Optional Data Store validation stays disabled until a backend operator sets
`CONSOLE_DATA_VALIDATION_ENABLED=true` and adds exact grants (and, for a single machine,
declared selectors) in `.env`; see [Data Store validation](docs/data-store-validation.md).
The `migrate` command above creates its storage table. Leave it disabled until the native
behaviour of the target server has been accepted for your deployment.

## Alternative ports

If the default ports are occupied, use a matched backend target and browser origin. This
example uses backend 8002 and frontend 5175.

Terminal 1:

```bash
CONSOLE_ORIGIN=http://127.0.0.1:5175 python scripts/backend.py serve --port 8002
```

PowerShell: `$env:CONSOLE_ORIGIN = 'http://127.0.0.1:5175'` before the same command.

Terminal 2:

```bash
cd frontend
CONSOLE_API_TARGET=http://127.0.0.1:8002 npm run dev -- --port 5175 --strictPort
```

PowerShell: `$env:CONSOLE_API_TARGET = 'http://127.0.0.1:8002'` before the same command.

Open **http://127.0.0.1:5175**. These overrides apply only to their terminal and its child
processes; closing the terminal discards them. Choose unused ports and do not stop an
unrelated process to make room.

## Common problems

| Symptom | What to check |
|---|---|
| Backend says to create `.venv` | Complete the backend dependency setup from the project root. |
| Frontend cannot find Vite or a package | Run `npm ci` inside `frontend`. |
| Port is already in use | Keep an existing development server if appropriate, or use the matched alternative-port example. Vite uses strict ports. |
| UI loads but API requests fail | Confirm the backend started successfully and the frontend proxy points to its port. |
| Sign-in or write-protection checks reject the origin | Match `CONSOLE_ORIGIN` to the browser address exactly, including its port, and restart the backend after changing it. |
| Storage is unavailable or migrations are missing | Read the backend error, inspect `storage-status`, then apply migrations against the configured database. |
| Startup rejects collector settings | Configure the separate collector username, token and timezone-aware expiry together, or leave all three unset when no collector identity is configured. |
| Search shows public results only | Sign in through the console. Signing in to a separate Portal tab does not sign in to this app. |

Use a single backend process, without reload or multiple workers, for the current
in-memory session implementation. `npm run preview` serves a frontend build and does not
provide the development API proxy.

## Optional development checks

From the project root:

```bash
python scripts/backend.py check
```

From `frontend/`:

```bash
npm test
npm run lint
npm run format:check
npm run build
```

The regular backend tests use synthetic upstream peers and temporary storage. For a
synthetic browser preview instead of a live Portal, use the isolated UI fixture in the
README and the [service probe fixture](docs/service-probe-fixture.md); keep its database
and origin separate from normal development. The
[Server logs-for-hour preview](docs/log-context-fixture.md) uses its own opt-in flag and
database for native hourly comparison with fresh synthetic logs.
