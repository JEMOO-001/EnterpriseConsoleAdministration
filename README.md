# Enterprise Console

A self-hosted administration and monitoring console for **ArcGIS Enterprise Portal**.

It runs on your own machine, talks to your Portal's REST API, and puts the everyday
questions about a deployment in one place: is the Portal up, what content exists and
how is it shared, who can reach an item and why, which servers, machines, data stores,
gateways and certificates make up the site, what the logs and metrics say, and what the
console itself did.

Enterprise Console is **read-first**. Reads use the account you sign in with, and nothing
it collects leaves the machine it runs on. The few operations that can change a Portal
(item sharing, member administration, data store validation, temporary log levels) are
**off by default**, and each one needs explicit configuration, an exact grant, and a
preview before it runs. See [Write actions](#write-actions).

Status: early-stage. Reads are implemented and covered by tests. Writes are implemented
but disabled. The supported deployment is one machine on a trusted local network. The
[implementation status](docs/implementation-status.md) and the [roadmap](docs/roadmap.md)
separate what is finished from what is planned.

## Contents

- [What it does](#what-it-does)
- [How it works](#how-it-works)
- [The Esri Portal model it works against](#the-esri-portal-model-it-works-against)
- [Quick start](#quick-start)
- [Configuration](#configuration)
- [Write actions](#write-actions)
- [Requirements](#requirements)
- [Security model and limits](#security-model-and-limits)
- [Development](#development)
- [Repository map](#repository-map)
- [License](#license)

## What it does

**Health and reachability.** Probes the Portal health endpoint and the Sharing API
through the same network path an operator would use, with a fixed timeout, verified
TLS and no redirects. Results are cached briefly, manual refreshes are rate limited, and
a timeout, TLS failure, unexpected response or an ArcGIS error body is reported as
Unknown rather than as an outage. Health describes the console host's view of the
endpoint, not any individual user's access.

**Content and apps.** Searches the Portal index with query, owner, type and sharing
filters, and pages through results. Item detail shows the item's facts, its data
document, and the references it depends on: which maps, layers, services and other
items it pulls in. Dependency inspection is bounded by depth, node count, link count,
time and response size, and it records external or foreign URLs as unverified evidence
instead of fetching them.

**Access investigation.** Answers "why can this user reach this item" using evidence
the Portal actually returns: the subject's reported organization and group
memberships against the item's visible sharing. A positive match satisfies a sharing
prerequisite. Missing profiles, hidden groups, conflicting facts and absent matches stay
Unknown, and a result never claims effective service access. Entering a username does
not sign in as that user.

**People and groups.** Browses visible users, groups and the permitted custom-role
catalog, with exact username lookup for accounts missing from the search index. Profiles
show the memberships and privilege codes the Portal reports, with truncation marked
where the API caps a list. Member administration (creating users, roles, groups, and
changing membership) is implemented behind a local switch that is off by default.

**Servers and services.** Reads a bounded inventory of the enterprise: federated servers
and their services, machines, data stores, gateways and certificates. A federated server
must have both its configured public and admin bases match the Portal's reported
registration before the console will contact it, and discovered URLs never expand trust.
Inspections are saved as private snapshots, and the snapshot is what the screen reopens
later. The Services, Certificates and Gateways pages list what the latest
saved snapshot found, read-only.

**Logs and diagnostics.** Reads bounded Portal and Server log events, the console's own
operation history, granted IIS agent snapshots, and saved warning collections. Log
settings (native level, retention, Server error-report limit) are read, not changed, with
missing or invalid values kept as Unknown. An optional, default-disabled workflow can set
a temporary FINE level and restore it, under separate grants and a separate recovery
identity.

**Monitoring and metrics.** Usage history from Portal or Server reports, kept in
five-minute and hourly UTC buckets with raw slices retained for 14 days and materialized
buckets up to 365 days. Separately granted database metrics (native aggregate readers)
and Windows/IIS host metrics from HTTPS agent endpoints. Native gaps and missing weights
stay marked as incomplete, and no rate, percentile or health verdict is invented.

**Alerts.** Evaluates saved health observations against a fixed policy: three ordered
Down observations within 30 minutes open an alert, two newer Healthy observations settle
it, and missing or stale evidence leaves the state unchanged. Evaluation is local and
sends no external notification.

**Performance diagnosis.** Every console read is recorded as an operation with its spans
and steps. You can compare a retained operation with earlier comparable ones, inspect
fixed Portal read phases, and run configured service probes, keeping native zero and
missing timing distinct.

**Collectors and schedules.** Public health, inventory, log/report and native metric
checks can run as jobs, be retried as a new run, and be scheduled. Unattended work uses a
separate backend identity, never a browser session, and a collected environment result
stays separate from whether the job itself completed.

## How it works

```
browser (React SPA)  ──same origin──▶  FastAPI backend  ──fixed origin──▶  Portal / Server REST
                                            │
                                            └── private storage (.runtime SQLite or PostgreSQL)
```

- **Backend**: FastAPI, Pydantic settings, `httpx` clients, SQLAlchemy async storage,
  Alembic migrations, an in-process worker for queued jobs and schedules.
- **Frontend**: React, TypeScript and Vite, with a typed API client and no direct
  knowledge of Portal credentials.
- **Fixed origin.** Every outbound request goes to the one Portal base URL in
  configuration. Inventory targets are an explicit allowlist that discovery cannot
  extend. Outbound paths are drawn from a small allowlisted set of templates
  (`sharing/rest/search`, `content/items/{id}`, `community/users`, `portals/self`,
  `portaladmin/healthCheck` and similar), so recorded operations name a template, never a
  raw URL with a username or search text in it.
- **Sessions stay on the backend.** Sign-in exchanges credentials with the Portal,
  verifies the returned identity, and keeps the Portal token server-side in an in-memory
  session. The browser gets an HttpOnly, `SameSite=Strict` cookie scoped to `/api`, plus a
  CSRF token for mutations. By default sessions end after 15 minutes without a content or
  directory read, after at most one hour, or when the Portal rejects the token; **Settings,
  Session** offers longer presets (the idle limit applies at once, the maximum from the next
  sign-in, and the Portal token is requested for the same lifetime). Passwords are not
  retained, logged or renewed. A restart ends all sessions.
- **Storage.** `.runtime/console.sqlite3` by default, PostgreSQL through
  `CONSOLE_DATABASE_URL` for a durable deployment. Operation records, collector runs,
  schedules, inventory snapshots and alert evidence live there and survive restarts.
- **Failure is explicit.** Every capability distinguishes a known result, an explicit
  empty answer, and Unknown. An ArcGIS error inside an HTTP 200 body is a failed check.

## The Esri Portal model it works against

If you have never administered a Portal, this section is the shortest path to
understanding what the console is doing and why it is useful. Everything below is
standard ArcGIS Enterprise; the console only reads it, and writes to it only through the
gated actions described later.

### The Portal and its organization

An ArcGIS Enterprise deployment has a **Portal** that fronts an organization: users,
content, groups and the site's configuration. Its REST surface is the **Sharing API**,
rooted at `<portal-base>/sharing/rest`, and an administrative surface rooted at
`<portal-base>/portaladmin`. `portals/self` returns the view of the organization that
belongs to the calling identity, which is why the same endpoint answers differently for an
anonymous visitor, an ordinary member and an administrator.

The console keeps exactly one Portal base URL in configuration and never derives a second
one from a response.

### Items

Everything published is an **item**: a record with a 32-character hexadecimal ID, a
title, an owner, a type (web map, feature service, layer, application, file and so on),
tags, a thumbnail, and its sharing state. An item that describes a service carries the
service URL. An item that is a document (a web map, for example) also has a **data**
resource holding that JSON definition.

Items are the unit of both content search and sharing. Reading `content/items/{id}`
gives the record; `content/items/{id}/data` gives the document; `content/items/{id}/groups`
gives the groups it is shared with. Dependencies are the references inside item data and
service metadata: a web map referencing layers, a layer referencing a service, an
application referencing a map. That chain is what makes "what breaks if I change this"
answerable at all, and it is why the console bounds the traversal instead of following it
without limit.

### Sharing and access

Sharing is what makes an item reachable beyond its owner. There are two independent
mechanisms:

- **Access level**: private to the owner, shared with the whole organization, or public
  to everyone including anonymous users.
- **Group sharing**: an item can be shared with any number of groups. Group members can
  reach it even when the item's access level is private or organization-only.

So "can this person open this item" is not one flag. It is the item's access level, the
groups it is shared with, and whether the subject is actually a member of those groups,
with the subject's account state on top. That is the reasoning Access Investigation
performs, and it is why an unknown group membership produces Unknown instead of a guess.

### Groups

A **group** is a named collection of members used for sharing and collaboration. Groups
have their own ID, owner, members with member types (owner, administrator, member), and
an access level. Group metadata and group member lists are separate reads with separate
visibility rules, so a group you can see may still refuse its member list. Custom roles
can be shown or hidden from non-administrators in the same way.

### Services, federated servers and the rest of the site

Map, feature, image, geocoding and other services are published by **ArcGIS Server**.
When a Server site is **federated** with the Portal, its services appear as Portal items,
and the Portal stores that server's public and admin URLs. Beyond services, the site
includes **machines**, **data stores**, **gateways** and **certificates**, each with its
own admin resources.

This is where most day-to-day confusion lives: the Portal can be healthy while a
federated server is unreachable, a service can be registered but its data store invalid,
and a certificate can be valid but expiring. The console inspects these as separate
sections with separate evidence, and requires a server's configured addresses to match the
Portal's registration before contacting it, so a stale or malicious URL cannot pull the
console somewhere else.

### Users, roles, privileges and user types

Organization members are **users**. What a member can do is decided by two things that are
easy to conflate:

- The **user type** assigned to the account, which sets the ceiling of capabilities the
  license allows.
- The **role** assigned to the account: one of the built-in roles (Viewer, User, Publisher,
  Administrator) or a **custom role** that bundles a chosen set of **privileges**, the
  fine-grained capabilities such as creating content, sharing to a group, or publishing
  features.

The effective permission set is what the role and the user type allow together. The
console reads the privilege codes the Portal actually reports for a member and marks
"not reported" separately from "reported as empty", because those two mean different
things when you are diagnosing why someone cannot publish.

### Tokens and identities

Portal authentication returns a **token** for a verified identity, sent on later requests
as a bearer credential. Tokens expire, and a rejected or expired token ends the console
session instead of being silently renewed. Three identities exist in the design and they
are deliberately kept apart:

1. **The operator's browser session**, in memory on the backend, never written to storage.
2. **A configured CLI token**, used only by the command-line read helper.
3. **A separate collector identity**, used by unattended jobs and schedules, with its own
   expiry that an operator must replace by hand.

Keeping them apart is what stops a scheduled job from inheriting a person's session, and
what makes it possible to grant the console the least privilege it needs.

### How the console maps onto that

| Portal concept | Resource the console reads | What it does with it |
| --- | --- | --- |
| Portal health | `portaladmin/healthCheck`, `sharing/rest/info` | Reachability probes with timeout and TLS verification |
| Item | `content/items/{id}`, `/data`, `/groups` | Item facts, data document, visible sharing |
| Content index | `sharing/rest/search` | Query, owner, type and sharing filters, paged |
| Dependencies | item data and service metadata | Bounded reference graph, external URLs unverified |
| Organization | `portals/self` | Organization identity and portal facts |
| Users | `community/users`, `community/users/{username}` | Profiles, reported memberships, privileges |
| Groups | `community/groups`, `/{id}`, `/{id}/userList` | Group metadata, paged members |
| Roles | `portals/self/roles` | Permitted custom-role catalog |
| Federated servers | Portal registration plus configured Server bases | Inventory, service and machine inspection |
| Logs and settings | Portal and Server admin log resources | Read levels, retention, bounded events |

## Quick start

You need a machine with Python 3.12+ and Node.js 22.12+ or 24+, and network access to
your Portal. Everything runs from the project root.

```bash
python -m venv .venv
python -m pip --python .venv install -r backend/requirements-dev.lock
cp .env.example .env
cd frontend && npm ci && cd ..
```

Edit `.env` and set at least your Portal address:

```dotenv
CONSOLE_PORTAL_URL=https://portal.example.com/portal
```

Start the two development servers in two terminals:

```bash
python scripts/backend.py serve     # API on http://127.0.0.1:8000
npm --prefix frontend run dev       # UI on  http://127.0.0.1:5173
```

Open `http://127.0.0.1:5173`. On a first run the Home page links to the setup guide
(`/setup`): Portal address, sign-in, Server and gateway addresses. The same values stay
editable in **Settings, Connections**. A value in `.env` wins over the guide. Setup changes
are only accepted from the machine running the console (loopback peer and local Origin),
so nobody can redirect your sign-in remotely. Then sign in with a Portal
account, or keep browsing anonymously to see only public content.

Both servers listen on this machine only (`127.0.0.1`) by default. To share the console
with colleagues on a trusted local network, set `CONSOLE_LISTEN_LAN=true` in `.env` (or
start the servers with `--lan` and `dev:lan`). Each person signs in with their own Portal
account; setup changes still only work on the machine running the console.

For a team, production run mode serves everything over HTTPS from one process; see
[docs/PRODUCTION.md](docs/PRODUCTION.md). What each person sees and can do follows their own ArcGIS Enterprise role,
and **Settings, Activity** shows administrators what was changed.

`RUN-DEV.md` has the same steps with troubleshooting notes for a Windows workstation.

## Configuration

Settings come from, in priority order: explicit arguments, environment variables, the
root `.env` file, the console's own small settings store, and finally the defaults in
`backend/app/core/config.py`. Every setting is prefixed `CONSOLE_`.

Two values are kept in `.runtime/` rather than in environment variables because they are
per-machine choices: `app-settings.json` (the Portal address, Server and gateway addresses
and session length saved from the setup guide or Settings)
and `people-writes.json` (the member administration switch). Neither ever holds a secret.

### Core settings

| Setting | Default | What it does |
| --- | --- | --- |
| `CONSOLE_PORTAL_URL` | `https://portal.example.com/portal` | HTTPS base URL of your Portal, no trailing slash. The only destination the console will talk to. Set this first. |
| `CONSOLE_EXPECTED_ARCGIS_VERSION` | `11.4` | Version label shown in health and readiness reports. A declared expectation, never a detected version. |
| `CONSOLE_TARGET_OS` | `Windows` | OS label shown in health reports. Free text; it changes nothing about how probes run. |
| `CONSOLE_PROBE_TIMEOUT_SECONDS` | `8` | Per-probe timeout, 1 to 30. |
| `CONSOLE_HEALTH_CACHE_SECONDS` | `30` | How long an automatic health result is reused, 10 to 300. |
| `CONSOLE_SLOW_THRESHOLD_MS` | `2000` | Response time above which a check is reported Slow, 100 to 30000. |
| `CONSOLE_CA_BUNDLE` | empty | Path to a CA bundle on the console host when your Portal uses a private certificate authority. TLS verification is always on. |
| `CONSOLE_ORIGIN` | `http://127.0.0.1:5173` | The exact browser origin allowed to call the API, without a trailing slash. Local-network origins on the same scheme and port are accepted in addition. |
| `CONSOLE_LISTEN_LAN` | `false` | `true` makes both development servers listen on the local network as well as this machine, so colleagues can use the console. |
| `CONSOLE_PUBLIC_ORIGIN`, `CONSOLE_TLS_CERT_FILE`, `CONSOLE_TLS_KEY_FILE` | unset | Production run mode: the https address people open, and the certificate and key this process uses to serve it. See [docs/PRODUCTION.md](docs/PRODUCTION.md). |
| `CONSOLE_PORTAL_TOKEN` | unset | Optional token used only by the CLI read helper. The browser API never falls back to it. |

### Storage and background work

| Setting | Default | What it does |
| --- | --- | --- |
| `CONSOLE_DATABASE_URL` | unset | Unset uses the local `.runtime/console.sqlite3`. Set `postgresql+asyncpg://USER:PASSWORD@HOST:5432/DB?ssl=verify-full` for durable PostgreSQL. Treat the URL as a secret. |
| `CONSOLE_DATABASE_MIGRATE_ON_START` | `true` | Apply versioned migrations at startup. Set `false` when the runtime account is least-privilege and migrations run separately with `python scripts/backend.py migrate`. |
| `CONSOLE_WORKER_ENABLED` | `true` | Run queued jobs and enabled schedules inside this process. No network work starts until an operator queues or schedules it. |
| `CONSOLE_TRACE_RETENTION_DAYS` | `30` | Delete finished operations and jobs older than this, 1 to 365. |
| `CONSOLE_SESSION_IDLE_MINUTES`, `CONSOLE_SESSION_MAX_HOURS` | `15`, `1` | Console sign-in idle timeout (5 to 720 minutes) and absolute limit (1 to 12 hours). Also settable in **Settings, Session**; a value here wins. |
| `CONSOLE_COLLECTOR_USERNAME`, `CONSOLE_COLLECTOR_TOKEN`, `CONSOLE_COLLECTOR_TOKEN_EXPIRES_AT` | unset | A separate Portal identity for unattended collectors. Set all three together or none. The expiry must carry a timezone. Browser sessions are never reused for scheduled work. |

### Inventory and monitoring targets

These take JSON, are read by the backend only, and default to empty lists that grant
nothing and contact nothing. The exact shapes are documented in the linked pages.

| Setting | Default | What it does |
| --- | --- | --- |
| `CONSOLE_INVENTORY_TARGETS` | `[]` | Explicit HTTPS bases for servers and gateways to inspect. Each entry has `key`, `kind` (`server` or `gateway`), `label`, `public_url` and, for servers, `admin_url`. See [inventory setup](docs/inventory-increment.md). |
| `CONSOLE_SERVICE_PROBES` | `[]` | Fixed empty-count queries against a configured server, with an explicit service path, kind and layer. See [service query probes](docs/service-query-probe.md). |
| `CONSOLE_USAGE_RESOURCE_ASSOCIATIONS` | `[]` | Declared links between a service resource and the host or database metric sources that describe it. Declarations only, never inferred. |
| `CONSOLE_MONITORING_COLLECTION_PLANS` | `[]` | Fixed log and report selections for scheduled collection, at most eight. See [collector setup](docs/monitoring-collectors.md). |
| `CONSOLE_METRIC_COLLECTION_PLANS` | `[]` | Fixed database and host metric selections for scheduled collection, at most eight. See [metric collectors](docs/metric-collectors.md). |
| `CONSOLE_DATABASE_METRIC_SOURCES`, `CONSOLE_DATABASE_METRIC_READ_GRANTS` | `[]` | Privileged database readers and the exact account grants that allow reading them. See [database metrics](docs/database-metrics.md). |
| `CONSOLE_HOST_METRIC_SOURCES`, `CONSOLE_HOST_METRIC_READ_GRANTS` | `[]` | Windows/IIS agent endpoints (HTTPS plus a read key) and their exact grants. See [agent readers](docs/agent-readers.md). |

### Write gates

Nothing in this table is on by default. Each row is a separate, deliberate decision.

| Setting | Default | What it does |
| --- | --- | --- |
| `CONSOLE_GROUP_SHARING_ENABLED` | `false` | Enables the item sharing action (share and unshare). |
| `CONSOLE_GROUP_SHARING_READ_ONLY` | `true` | Keeps the sharing action at preview only, even when enabled. |
| `CONSOLE_GROUP_SHARING_GRANTS` | `[]` | Exact grants: Portal URL, case-sensitive verified username, item id, group id and operation (`share` or `unshare`). |
| `CONSOLE_DATA_VALIDATION_ENABLED` | `false` | Enables Data Store validation against a configured server. |
| `CONSOLE_DATA_VALIDATION_GRANTS` | `[]` | Exact grants for the validation operation. |
| `CONSOLE_DATA_VALIDATION_MACHINES` | `[]` | Named store and machine selectors the validation may target. |
| `CONSOLE_LOG_DEBUG_ENABLED` | `false` | Enables the temporary FINE logging workflow. |
| `CONSOLE_LOG_DEBUG_GRANTS` | `[]` | Exact grants for who may request a temporary level change. |
| `CONSOLE_LOG_DEBUG_RECOVERY` | unset | A restore-only identity, separate from CLI, browser and collector credentials. |
| `CONSOLE_LOG_DEBUG_RECOVERY_WORKER_ENABLED` | `false` | Runs the recovery worker that restores logging. Independent of the enable flags above. |

The member administration switch is not an environment variable. It is a local toggle in
the console, stored in `.runtime/people-writes.json`, off until someone turns it on from
the machine running the console.

## Write actions

Every capability that can change your Portal is listed here. All of them are off by
default, all of them require a preview that shows the exact native calls, and none of them
retry silently.

| Action | Gate | What it changes |
| --- | --- | --- |
| Item share and unshare | `CONSOLE_GROUP_SHARING_ENABLED` plus exact grants, and `READ_ONLY` off | Group sharing on an owned item, one saved preview applied once, with a fresh recheck afterwards. Recovery is a new explicit unshare preview, not a rollback. |
| Member administration | Local writes switch, off by default | Users, roles and groups: create, import from CSV, change role or user type, add to group, reset password, disable, enable, delete; group create, update, ownership, member type, delete; role create, update, delete. Each change is planned first, and the applied request must match the previewed one. |
| Data Store validation | `CONSOLE_DATA_VALIDATION_ENABLED` plus exact grants and named selectors | A single fixed validation call against one configured server and store. |
| Temporary FINE logging | `CONSOLE_LOG_DEBUG_ENABLED` plus exact grants, a separate recovery identity and the recovery worker | A short-lived log level change with a saved status and a fresh recheck. The recovery worker restores the previous level. |

What is never written: Portal content, item data, service definitions, certificates,
gateways, or anything the console was not explicitly configured to touch. There is no
generic "run this request" endpoint.

## Requirements

- **Python 3.12 or newer** for the backend. The development lock file is
  `backend/requirements-dev.lock`.
- **Node.js 22.12+ or 24+** for the frontend.
- **ArcGIS Enterprise Portal** reachable over HTTPS from the console host. The code is
  built and tested against 11.4; other versions are unverified, and
  `CONSOLE_EXPECTED_ARCGIS_VERSION` only labels what you expect.
- **Optional**: PostgreSQL for durable storage, a private CA bundle, an ArcGIS Server
  fleet for inventory, a SQL Server or Oracle data store for native database metrics, and
  Windows/IIS agents for host metrics. Each has its own setup page and none is required to
  start.

## Security model and limits

- **One destination.** The console talks only to the configured Portal base URL and to
  explicitly configured inventory bases. Discovery never adds a trusted host, and foreign
  or external URLs in item data are recorded as evidence and never contacted.
- **Local only by design.** Both development servers listen on this machine only unless
  `CONSOLE_LISTEN_LAN=true` (or `--lan` / `dev:lan`) is set. Use this on a trusted machine and a trusted local network, do not port-forward it, and do not
  expose it beyond the LAN. Remote administration needs authentication in front of it,
  HTTPS termination, authorization, durable audit storage and the applicable deployment
  checks.
- **Sessions and mutations.** Cookies are HttpOnly, `SameSite=Strict` and scoped to `/api`.
  Mutations require a local origin and a session CSRF token. Failed sign-ins are limited to
  five per 15 minutes. Sign-in rate limits are per client address, and the development proxy
  shares one address, so local browsers share that budget.
- **Evidence, not verdicts.** A healthy probe is not proof a machine is up. A successful
  search with zero results is not proof an organization has no content. A sharing match is
  not proof of effective service access. Unknown is a first-class answer throughout.
- **Log hygiene.** Request access logs are disabled so investigated usernames do not land
  in server logs, and outbound informational request logging is suppressed. Usernames and
  search terms do remain in local browser URLs.
- **Read scope follows the account.** The console can only see what the signed-in Portal
  account can see. It does not elevate, impersonate or test another user's session.

## Development

From the project root:

```bash
python scripts/backend.py check      # backend lint, types and tests
python scripts/backend.py probe      # two real read-only GET requests
python scripts/backend.py content    # one real search, allowlisted summary only
```

From `frontend/`:

```bash
npm run lint
npm test
npm run format:check
npm run build
npm audit --audit-level=high
```

The backend tests use migrated temporary SQLite storage and mocked HTTP transports. They
never change a real deployment. If the backend gate outlives your terminal budget, use
`python scripts/backend.py check --background`, which writes
`.runtime/backend-check-all.log`; completion is the final test summary plus the
`Backend all check completed successfully.` line.

Read [development instructions](docs/ai-guidance/Development-Instructions.md) and
[security checks](docs/ai-guidance/Security-Checks.md) before changing behaviour, and
follow [the design system](DESIGN.md) when adding screens. [CONTRIBUTING.md](CONTRIBUTING.md)
covers the code layout, the conventions and the checks a change must pass.

### Isolated UI fixture

For repeatable UI work without any live Portal, start the fixture backend:

```bash
python scripts/backend.py ui-fixture
```

and point a second dev server at it:

```bash
CONSOLE_API_TARGET=http://127.0.0.1:8001 npm --prefix frontend run dev -- --port 5174
```

The fixture serves mocked ArcGIS responses with synthetic names and `.fixture.test`
addresses, including a mixed app/map/service chain, a cycle, a private item, a missing item
and an unverified service URL. Sign-in there is synthetic only: `fixture-owner` and
`fixture-reader` with `fixture-password`. These are fixture credentials, never real
accounts, and the fixture never contacts a Portal. An optional
[synthetic service probe preview](docs/service-probe-fixture.md) adds clearly labelled
manual probes when `CONSOLE_FIXTURE_SERVICE_PROBES=true`.

## Repository map

```
backend/app/        FastAPI app: api routes, auth, clients, domain services, operations
backend/migrations/ Versioned storage migrations
backend/tests/      Backend test suite with synthetic upstreams
frontend/src/       React app: api client, features, layout, design system
frontend/tests/     Frontend tests
scripts/            Development runners: backend, frontend, TLS fixture
CONTRIBUTING.md     Code layout, conventions and the checks a change must pass
docs/               Engineering notes, contracts, limits and per-increment evidence
```

`docs/` is the deep end: each capability has a page that states what it does, what it
refuses to claim, and how it was verified. Start with
[implementation status](docs/implementation-status.md), the [roadmap](docs/roadmap.md) and
the [full specification](docs/spec/enterprise-console-full-spec.md).

## License

MIT. See [LICENSE](LICENSE).
