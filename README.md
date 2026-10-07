# Portal Console Administration

Custom administration and monitoring workspace for ArcGIS Enterprise 11.4.
Target environment: `https://portal.example.com/portal`, Windows.

The full product scope is in [the specification](docs/Data%20About%20Idea/portal-console-full-spec.md).
Current implementation: a read-only foundation with an API-backed overview,
Portal health and Sharing API probes, connection settings, and navigation for the
agreed sections. Other sections are explicitly marked Planned.

## Architecture

- FastAPI: API routes → health service → Portal client.
- React + TypeScript + Vite: pages → feature components/hooks → typed API client.
- Domain services and external clients use constructor-injected OOP.
- Read [development instructions](docs/ai-guidance/Development-Instructions.md)
  and [security checks](docs/ai-guidance/Security-Checks.md) before changes.
- Follow [the extracted design system](DESIGN.md) when adding UI screens.

## Windows setup

Prerequisites: Python 3.12+ and Node.js 22.12+ or 24+. Verified locally with
Python 3.14 and Node.js 24. Start in the project root.

```powershell
python -m venv .venv
python -m pip --python .venv install -r backend/requirements-dev.lock
Copy-Item .env.example .env
cd frontend
npm ci
```

The public Portal URL is already the default. Environment overrides are loaded
from the root `.env`. Never add ArcGIS secrets to a frontend environment file.

## Run locally

Use two terminals. In the project root:

```powershell
python scripts/backend.py serve
```

In the frontend directory:

```powershell
npm run dev
```

Open **http://127.0.0.1:5173**. Stop each foreground server with Ctrl+C.
The Vite server proxies `/api` to the localhost backend on port 8000.
`npm run preview` only serves the built frontend; it does not provide the API proxy.

## Verify

From the project root:

```powershell
python scripts/backend.py check
python scripts/backend.py probe
```

From the frontend directory:

```powershell
npm run lint
npm run format:check
npm run build
npm audit --audit-level=high
```

The backend tests use mock HTTP transports and never change the real deployment.
The probe command performs two real read-only GET requests with an eight-second
timeout, verified TLS, and no redirects.

## Scope and security

- Health results describe endpoint responses from the Console host. A timeout,
  connection/TLS failure, authentication requirement, or unexpected response is
  Unknown; it is not proof that a Portal machine is down.
- HTTP 200 ArcGIS error bodies are treated as failed checks. Successful public
  probes do not establish another user's access to protected content.
- Automatic requests share a 30-second cache per backend process. Manual refresh
  runs new probes after a five-second minimum interval and coalesces concurrent retries.
- Expected version 11.4 is user-supplied configuration, not a detected version.
- The first increment has no credentials, Portal writes, durable history, database,
  user authentication, or background scheduler.
- Both servers listen on loopback. Do not expose this development setup to other
  machines. Remote administration requires authentication, HTTPS termination,
  authorization, durable audit storage, and the applicable deployment checks.
- Keep TLS verification enabled. For an internal certificate authority, configure
  `CONSOLE_CA_BUNDLE` with the trusted CA bundle path on the Console host.

See [implementation status](docs/implementation-status.md) for the implemented
boundaries and the remaining roadmap.
