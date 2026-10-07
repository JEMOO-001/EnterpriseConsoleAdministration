# Portal Console Administration

Custom administration and monitoring workspace for ArcGIS Enterprise 11.4.
Target environment: `https://portal.example.com/portal`, Windows.

The full product scope is in [the specification](docs/Data%20About%20Idea/portal-console-full-spec.md).
Current implementation: a read-only Console with an API-backed overview and
health probes, Content & Apps search and item details, Dependencies inspection,
and Access Investigation. The remaining sections are explicitly marked Planned.

## Architecture

- FastAPI: API routes → domain services → fixed-origin ArcGIS clients.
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

### Content visibility

The default identity is anonymous. A successful search with zero results means
no indexed items were visible to that identity; it does not mean the organization
has no content. To inspect protected content, set `CONSOLE_PORTAL_TOKEN` locally
in the root `.env` to an existing token authorized for the target Portal, then
restart the backend. Leave it empty for anonymous access. Do not paste tokens
into the Console UI or commit `.env`.

The backend sends this token only in the `X-Esri-Authorization` header to the
configured Portal; it never returns it to the browser or forwards it to referenced
services. Token acquisition, renewal, Console sign-in, and per-user authorization
remain planned. Public health probes continue to run without this token.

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
python scripts/backend.py content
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
The content command performs a real search and prints only the allowlisted item
summary and visibility scope.

### Isolated UI fixture

For repeatable UI verification without live private content, start the fixture
backend from the project root:

```powershell
python scripts/backend.py ui-fixture
```

In a second terminal at the project root:

```powershell
$env:CONSOLE_API_TARGET = 'http://127.0.0.1:8001'
npm --prefix frontend run dev -- --port 5174
```

Open **http://127.0.0.1:5174**. The fixture backend uses mocked ArcGIS responses
on port 8001 and identifies itself as synthetic data on every result screen.
It includes a mixed app/map/service chain, a cycle, a private item, a missing item,
and an unverified service URL. It does not contact the real Portal. Stop both
foreground processes with Ctrl+C.

## Scope and security

- Health results describe endpoint responses from the Console host. A timeout,
  connection/TLS failure, authentication requirement, or unexpected response is
  Unknown; it is not proof that a Portal machine is down.
- HTTP 200 ArcGIS error bodies are treated as failed checks. Successful public
  probes do not establish another user's access to protected content.
- Automatic health requests share a 30-second cache per backend process. Manual refresh
  runs new probes after a five-second minimum interval and coalesces concurrent retries.
- Expected version 11.4 is user-supplied configuration, not a detected version.
- Content search supports query, owner, type, sharing filters, and 20-item UI
  pages. It reads the Portal search index, not a complete organization inventory;
  narrow the filters when the 10,000-start paging limit is reached.
- Dependencies inspect common item-data references from mixed app types, maps,
  and service metadata. Inspections are bounded to depth 3, 25 nodes, 80 links,
  20 seconds including queue time, and 2 MB per response. Cycles, duplicate links,
  unavailable items, unsupported data, and truncation stay explicit.
- External service and foreign Portal URLs are recorded as unverified evidence
  and never fetched. Custom code, resources, relatedItems, and reverse dependencies
  are outside this increment.
- Access reports identify public sharing restrictions and named-user sharing
  prerequisites. Entering a username does not authenticate or impersonate that
  user. Group membership, account state, service authorization, and an actual user
  session are not tested; no result claims effective user access.
- The Console has no Portal writes, durable history, database, Console user
  authentication, or background scheduler. Optional Portal credentials remain
  on the backend. Startup helpers disable request access logs to keep investigation
  usernames out of server logs; usernames remain in local browser URLs.
- Both servers listen on loopback. Do not expose this development setup to other
  machines. Remote administration requires authentication, HTTPS termination,
  authorization, durable audit storage, and the applicable deployment checks.
- Keep TLS verification enabled. For an internal certificate authority, configure
  `CONSOLE_CA_BUNDLE` with the trusted CA bundle path on the Console host.

See [implementation status](docs/implementation-status.md) for the implemented
boundaries and the remaining roadmap.
