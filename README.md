# Portal Console Administration

Custom administration and monitoring workspace for ArcGIS Enterprise 11.4.
Target environment: `https://portal.example.com/portal`, Windows.

The full product scope is in [the specification](docs/Data%20About%20Idea/portal-console-full-spec.md).
Current implementation includes an API-backed overview and
health probes, built-in Portal sign-in and local sessions, Content & Apps search
and item details, Dependencies inspection, membership-aware Access Investigation,
Users & Groups with a permitted custom-role catalog, private durable operation
history, Enterprise inventory with private snapshots, public health collectors,
authenticated inventory and monitoring collectors using separate backend credentials,
protected Portal/Server logs, private Console/IIS diagnostics and service
statistics, private UTC usage history,
and separately granted database/Windows/IIS metrics with saved native snapshots,
plus private Console operation performance diagnosis and an opt-in governed temporary
logging workflow and explicit private alerts over saved public-health observations.
Broader Portal administration and alert/incident management are unfinished.
Retained [host/database capture history](docs/metric-capture-history.md) adds
explicit private context for a selected UTC hour alongside response-time comparisons.
Monitoring remains a partial increment; later sections are explicitly marked
Planned. See the [ordered roadmap](docs/roadmap.md).

## Architecture

- FastAPI: API routes → domain services → fixed-origin ArcGIS clients.
- React + TypeScript + Vite: pages → feature components/hooks → typed API client.
- Domain services and external clients use constructor-injected OOP.
- Read [development instructions](docs/ai-guidance/Development-Instructions.md)
  and [security checks](docs/ai-guidance/Security-Checks.md) before changes.
- Follow [the extracted design system](DESIGN.md) when adding UI screens.

## Windows setup

Quick startup and troubleshooting: [Run the development environment](RUN-DEV.md).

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

Open **Content & apps** to load the first visible page automatically. Use Search
to narrow it; optional owner/type/sharing choices are under Filters. Type and
sharing selections apply immediately. **Show all** resets the filters and draft.
Cards lead with name, type, owner and sharing. **Check access** starts a named
investigation; **More** has item details, dependencies and Open in Portal.
Access Investigation defaults to your verified signed-in username. Choosing
another item preserves the selected user. Public-audience investigations require
an explicit advanced choice; choosing a username does not sign in as that user.
Restart the development backend after Python changes; the launcher has no reload.

The browser starts anonymously. A successful search with zero results means no
indexed items were visible to that identity; it does not mean the organization
has no content. Select **Sign in** and enter a built-in Portal username and
password in the local Console. The backend exchanges them with the fixed HTTPS
Portal, verifies the actual identity, and scopes content reads to that session.
Signing in to a separate Portal tab does not sign in to the Console.

Portal tokens stay on the backend. Passwords are not retained or renewed. Sessions
end after 15 minutes without a content or directory read, after at most one hour, or earlier
when Portal rejects/expires the token. Settings & security shows the verified
account and current expiry. Switching accounts, signing out, or expiry clears
the previous content, directory, inventory, operation and monitoring caches.
**Continue with public content** explicitly returns to anonymous reads. Console
sign-out does not sign out a separate Portal tab.

`CONSOLE_PORTAL_TOKEN` is optional **CLI-only** configuration for
`python scripts/backend.py content`; it is never a shared browser identity or a
fallback for an ended session. Never paste passwords/tokens into chat or commit
`.env`. Public health probes do not use account credentials. An investigation
username is still a subject, not an impersonated login.

### Users, groups, and roles

Open **Users & groups** after signing in to the Console. Visible accounts load
automatically as cards. Sort and filter the list, expand reported privileges,
or open the account and its memberships. Groups also open as browsable cards.
**Exact username lookup** remains available for a known profile missing from
the search index. Content & Apps uses the same cards-first browsing pattern.
Profile privacy, account permissions, and indexing determine the returned results;
this is not a guaranteed complete organization roster.

Account inspection displays safe profile facts and the memberships and privilege
codes Portal actually returns. **Not reported** is distinct from an explicit empty
list. Groups have separate metadata and paged member reads, so a visible group can
still have an unavailable member list. **Roles** shows the permitted custom-role
catalog, including any pre-built custom roles Portal reports; it does not invent
built-in role privileges. These views require a Console sign-in and have no edit
actions. See [directory boundaries](docs/directory-increment.md) and
[browsing and access guidance](docs/browse-and-investigate.md).

### Investigate a user's sharing prerequisites

The report starts with a short overview and items needing review. **Why this
result?** opens full evidence and next steps. **Review item** and **User & groups**
open the related inspection. Unknown private or group sharing requests review;
it does not establish that the user is denied access. Portal sharing changes are
still a planned administration workflow.

Open **Access Investigation**, select a visible user and an application, map or
layer from the cards. IDs are filled automatically; known-ID lookup remains an
advanced option. When signed in, the Console compares the selected user's
reported organization and memberships with the item's visible sharing. Matching
groups link to group inspection; the subject summary links to the observed profile.
All requests use your own Portal account. Entering another username does not
sign in as that user or test their session.

A positive match satisfies a sharing prerequisite. Missing profiles, hidden
groups, conflicting facts, and absent matches remain unknown. A reported disabled
account has a separate warning. Public sharing and ownership facts remain visible
when profile evidence is unavailable. No result establishes effective service
access. See [membership evidence boundaries](docs/access-membership-contract.md).

## Run locally

### Performance diagnosis

After sign-in, **Performance** lets you choose a retained private Console operation
or follow **Inspect performance evidence** from its trace. It shows recorded spans,
ordered steps, ranked observations and up to50 strictly earlier comparable private
operations. Native zero and missing timing remain distinct; unmeasured network,
service and database phases remain unknown. This is a bounded first capability of
step7. Two explicit fixed Portal reads also retain native exchange phases. Monitoring
**Usage history** can compare complete hourly response averages across prior UTC
weeks, with an optional [operator-declared change boundary](docs/usage-comparison-boundary.md)
to exclude older or straddling hours. The primary
[hour evidence view](docs/hour-investigation.md) combines independent observations.
A manual configured Server information read verifies current registration
before retaining final-exchange native timing. Backend-configured service layers
also have a manual fixed empty-count query after current capability admission.
Lifecycle-aware baselines, further service probes and
resource correlation remain unfinished. See [performance evidence and limits](docs/performance-increment.md),
[fixed Portal reads](docs/performance-probes.md) and
[hourly comparison](docs/usage-comparison.md) and
[configured Server read](docs/server-information-probe.md) and
[fixed service query](docs/service-query-probe.md).

### Monitoring and Logs Center

After sign-in, **Monitoring** separates existing service statistics, database
metrics, Windows/IIS telemetry and private **Usage history**. **Logs Center** reads
bounded Portal/Server events, your private Console operation history, explicitly
granted IIS agent snapshots and private saved warning collections. Explicitly
started recent-window tails support Portal/Server only. Source completeness stays
distinct from health. Native report gaps remain
missing; saved collections and overlapping tail windows are historical observations.

Console diagnostics use fixed recorded operation classifications and native total
operation durations; their trace links open your own operation records. IIS uses
safe native status/substatus/Win32 wording and milliseconds, preserving unknown
versus zero. Its bounded file snapshots always have incomplete historical
coverage. Unsupported filters disappear when the selected source changes.
See [Console/IIS setup, filters and limits](docs/log-center-native.md).

**Current logging settings** manually reads the selected Portal/configured Server's
native log level, retention and Server error-report limit. Missing/invalid values
stay unknown; OFF and zero are preserved. Failed rereads and account/source changes
withhold old results. Settings are not modified. See
[current settings setup and evidence](docs/log-settings-read.md). The separate temporary
logging API provides a preview, explicit single-use FINE change, saved status and fresh
recheck; it requires exact grants, current native authority and a separately configured
recovery identity/worker. Both enablement flags default false. Its backend is verified
with synthetic HTTP; its Logs Center UI has preview/confirmation/apply, saved status,
explicit recheck and reloadable action links. Frontend tests/build passed; mounted UI
and live11.4 verification remain pending.
See [temporary logging contract and limits](docs/log-debug-api-contract.md).

Server reads require the existing configured federation trust boundary. Database
and agent reads also require independent backend source credentials and exact
Portal/account grants; empty default lists grant no access. PostgreSQL has an
actual native aggregate reader. Oracle 19c has an optional isolated transport;
its driver is not installed and live TLS/native compatibility remains unverified.
See [Oracle setup and limits](docs/oracle-transport.md). SQL Server15–17 has an
optional isolated pyodbc/ODBC18 aggregate transport, with fixed verified TLS/name
options and explicit startup ownership. Both optional overlays remain uninstalled;
native driver/TLS/query compatibility is unverified. See
[SQL Server setup and limits](docs/sqlserver-transport.md). Further Logs Center
sources and workflows remain unfinished.

The collector screen schedules fixed Portal/Server/Console/IIS log selections,
existing Server reports and native
database/host selections using a separate backend identity. Database/Windows
pages can explicitly read the latest private saved metric snapshot. See
[log/report collector setup](docs/monitoring-collectors.md) and
[metric collector setup](docs/metric-collectors.md).
Fixed Console/IIS plans reuse the same private readers. Local-only runs make no
Portal request; current Portal account/token validity remains unverified. See
[native log collector setup and evidence bounds](docs/native-log-collectors.md).

Usage history verifies the selected report/series with the current account before
showing private five-minute/hourly UTC buckets. Raw slices retain 14 days and
materialized buckets up to 365 days, subject to finite caps. Native gaps, coarse
intervals and missing weights stay incomplete; no rates, percentiles or health
verdicts are invented. See [history setup, API and limits](docs/usage-history.md),
[current monitoring bounds](docs/monitoring-increment.md),
[database setup](docs/database-metrics.md) and [agent setup](docs/agent-readers.md).

The loopback development launcher/proxy supports bounded WebSocket tailing.
Production HTTPS, agent deployment and real least-privilege credentials still
need environment verification. No live changes have been executed.

### Enterprise inventory

After sign-in, open **Servers & services**, **Machines**, **Data stores**, **Gateways**
or **Certificates**. **Inspect environment** performs one bounded inspection for all
five sections and saves a private snapshot. Opening another section reads that snapshot;
it does not automatically inspect the environment again. Catalog visibility/completeness
and individual resource health remain separate.

Set `CONSOLE_INVENTORY_TARGETS` to a backend-only JSON list of explicit HTTPS bases.
For a federated server, both configured public and admin bases must match the Portal's
reported registration before exchange or contact. Discovered URLs never expand trust.
The default `[]` still permits Portal/federation reads but leaves unconfigured Server
and gateway checks Unknown. See [inventory setup and limits](docs/inventory-increment.md)
for the exact configuration shape, supported 11.4 endpoints and credential requirements.

### Operation history and collectors

After sign-in, open **Operation history** to inspect your recorded Console reads
and their actual request steps. The **Collectors** tab runs public Portal health
and configured Enterprise inventory, monitoring log/report and native metric
checks, cancels work, retries as a new run, and manages schedules. Collected
environment health is separate from whether a job
completed. Schedules keep running after sign-out while the Console worker is running.
Private collectors require `CONSOLE_COLLECTOR_USERNAME`, `CONSOLE_COLLECTOR_TOKEN` and
timezone-aware `CONSOLE_COLLECTOR_TOKEN_EXPIRES_AT` together. Its exact owning account
is verified by Portal on every run. Browser tokens are never saved for schedules;
expired backend credentials require operator replacement, with no automatic renewal.

Records use `.runtime/console.sqlite3` by default and survive restart; browser
sessions still end on restart. Unavailable storage shows Unknown queue counts and
refuses recorded private work. For PostgreSQL, separate migration/runtime accounts,
retention, capacity bounds, and verification requirements, see
[operation storage and execution](docs/operations-increment.md).

Check the configured store from the project root:

```powershell
python scripts/backend.py storage-status
python scripts/backend.py migrate
```

The second command applies versioned schema changes; use the migration identity
for PostgreSQL. Keep database credentials in backend secret configuration.

### Private alerts from saved health jobs

After sign-in, open **Alerts & incidents** and load local status. Choose a fixed
endpoint policy, preview its latest saved health jobs, review the observations
and confirm the local evaluation. Three distinct, ordered Down observations
within 30 minutes open an alert; two newer Healthy observations settle it.
Missing, old or unknown evidence leaves alert state unchanged. The page evaluates
retained jobs and makes no new Portal request or external notification.
Use **Inspect receipt** after a lost response; history and open-alert evidence
survive job pruning and a Console restart. Other rules, maintenance, incidents,
external channels and safe management of the first 100-evaluation policy cap remain
unfinished. See [the exact workflow and limits](docs/alerts-saved-health.md).

### Start the development servers

Use two terminals. In the project root:

```powershell
python scripts/backend.py serve
```

In the frontend directory:

```powershell
npm run dev
```

Open **http://127.0.0.1:5173** on this machine, or **http://&lt;LAN-IP&gt;:5173**
from another device on the same local network. Find this machine's LAN IP
with `ipconfig` in PowerShell (the `IPv4 Address`, usually 192.168.x.x).
Both servers listen on all local interfaces; the page and the API stay
same-origin on either address, so sign-in, Portal health, and the item page
work the same on both. Stop each foreground server with Ctrl+C.
`CONSOLE_ORIGIN` must match the loopback browser origin (`http://127.0.0.1:5173`
by default); use no trailing slash. Local-network origins on the same scheme
and port are accepted in addition to it — no setting is needed for the LAN IP.
The fixture has its own origin and cookie name. Use one backend process without
reload or multiple workers; restarting it ends all in-memory Console sessions.
The Vite server proxies `/api` to the localhost backend on port 8000.
`npm run preview` only serves the built frontend; it does not provide the API proxy.

Only use the LAN address on a trusted local network: anyone on that network
can open the Console. Do not port-forward it and do not expose it beyond the
LAN.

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
npm test
npm run format:check
npm run build
npm audit --audit-level=high
```

The ordinary backend tests use migrated temporary SQLite storage and mock HTTP
transports; they never change the real deployment. PostgreSQL integration tests
are explicitly opt-in against a disposable loopback fixture.
When the foreground tool's time budget is shorter than the backend gate, use
`python scripts/backend.py check --background`; it writes
`.runtime/backend-check-all.log`. Completion requires the final test summary and
`Backend all check completed successfully.` line, not just successful launch.
Focused development gates include `--slice history` and `--slice metric-collector`.
The probe command performs two real read-only GET requests with an eight-second
timeout, verified TLS, and no redirects.
The content command performs a real search and prints only the allowlisted item
summary and visibility scope.

### Isolated UI fixture

The opt-in [temporary logging fixture](docs/log-debug-fixture.md) adds complete
synthetic settings and reported/timeout scenarios for the governed logging workflow.
It uses the existing fixture accounts and leaves production logging disabled.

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
on port 8001, with synthetic scope labels, fixture names and `.fixture.test` addresses.
It includes a mixed app/map/service chain, a cycle, a private item, a missing item,
and an unverified service URL. It does not contact the real Portal. Stop both
foreground processes with Ctrl+C.

Synthetic sign-in only: `fixture-owner` / `fixture-password` sees eight items;
`fixture-reader` / `fixture-password` sees six, and anonymous browsing sees four. These are
fixture credentials, never real Portal accounts. Invalid credentials exercise
the safe error state. Backend tests use a controlled clock to verify expiry,
rate limits, session isolation, stale-cookie replay, and late responses after logout.

The directory fixture has 26 owner-visible users and 25 reader-visible users,
three owner-visible groups, 24 planning-group members, and three custom roles.
Inspect `fixture-analyst` for attributed and unconfirmed membership details, or
`fixture-user-01` for omitted memberships and privileges. The reader can see the
public group's metadata but cannot read its member list or the custom-role catalog.
Search `fixture-unavailable` to exercise a safe request failure. All names are
synthetic; fixture matching is only a UI test aid, not a replica of Portal indexing.

Investigate **Fixture review application** (`ffffffffffffffffffffffffffffffff`)
as `fixture-analyst` to compare group and organization sharing alongside unknown
restricted references. `fixture-private` exercises the disabled-account warning,
and `fixture-missing` exercises unavailable profile evidence. Anonymous reports
do not read profile or group membership evidence.

Inventory uses the real clients, registry, inspection, traces and snapshot storage
against synthetic upstream responses. It includes one trusted and one unconfigured
server, started/stopped service runtime, a denied folder, unknown OS/connectivity,
and valid/expired certificate metadata. No gateway is configured. The fixture owner's
separate synthetic backend credential supports a real durable inventory collector;
the reader cannot see the owner's stored snapshot. These are not live measurements.

The fixture uses a separate ignored `.runtime/fixture-operations.sqlite3` file
with the real storage and worker. Collector probes take two seconds each: the
first run returns valid responses, the second retries a transient HTTP 503, and
the third reports an HTTP-200 ArcGIS error; the cycle repeats within that process.
These timings can classify otherwise valid responses as Degraded. Queued runs,
trace history, and paused/enabled schedule definitions survive fixture restarts;
sign-in sessions do not. Pause test schedules when finished.

An optional [synthetic Server/service probe preview](docs/service-probe-fixture.md)
adds clearly labelled manual Performance selections when
`CONSOLE_FIXTURE_SERVICE_PROBES=true`. It uses an owned localhost HTTPS peer and
fixed synthetic admission; default fixture behavior and source identities are
preserved. The guide includes an isolated database setup and focused test gate.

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
  user. Signed-in reports compare observed profile memberships and account state,
  this Portal's organization ID, and visible item groups. Privileges, service
  authorization, and an actual user session are not tested; no result claims
  effective user access. Evidence adds at most 15 seconds to the graph's 20-second
  budget, including queue time, and retains partial results with explicit limits.
- Directory observations join Access Investigation only as reported evidence.
  Users/groups search and members/roles use 20-row pages, with a 10,000-start limit.
  Profiles retain at most 100 returned groups and 256 privileges with explicit
  truncation; each item's visible shares retain at most 100 unique groups. Missing
  facts remain unknown. Group bucket names describe the operator, not the subject.
- The Console has no Portal writes or separate Console role controls. Private
  durable history, private inventory snapshots and collector jobs/schedules use
  versioned storage. Native service history and metric snapshots are private to
  the exact Portal/account and current configured source identity. Authenticated
  collectors require separate backend credentials;
  shared deployment remains future work.
  Browser sign-in uses the Portal account's
  read permissions. Startup helpers disable request access logs to keep investigation
  usernames out of server logs; outbound HTTP informational request logging is also
  suppressed. Usernames and search terms remain in local browser URLs.
- Both servers listen on all local interfaces (localhost and this machine's
  local network). Use this development setup only on a trusted local network:
  anyone on that network can open the Console. Do not port-forward it and do
  not expose it beyond the LAN. Remote administration requires authentication,
  HTTPS termination, authorization, durable audit storage, and the applicable
  deployment checks.
- Cookies are HttpOnly, SameSite=Strict, restricted to `/api`, and rotate on
  identity changes. Mutations require a local (loopback or local-network)
  Origin on the configured scheme and port, and a session CSRF token. The HTTP
  local setup omits Secure; local services share host cookies across ports.
  Local-network traffic is visible to other hosts on that network, so use this
  setup only on a trusted computer and a trusted local network. HTTPS origins
  set Secure.
- Sessions are bounded to 16 authenticated and 256 other contexts. Failed
  sign-ins are limited to five per 15 minutes. The development proxy shares one
  local client address, so this failure budget is shared by local browsers.
- Keep TLS verification enabled. For an internal certificate authority, configure
  `CONSOLE_CA_BUNDLE` with the trusted CA bundle path on the Console host.

See [implementation status](docs/implementation-status.md) for the implemented
boundaries and the remaining roadmap.
