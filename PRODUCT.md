# Portal Console

<!-- impeccable:product-schema 1 -->

## Platform

web

## Stack

User-approved: FastAPI backend and React + TypeScript + Vite frontend.
The full specification selects PostgreSQL for production storage. Versioned
operation storage supports PostgreSQL and local-development SQLite. A durable
worker executes public Portal health and separately authenticated Enterprise
inventory jobs/schedules. Production deployment remains a future increment.

## Users

ArcGIS Enterprise administrators investigating and managing an existing deployment.
Mixed app types are part of the scope.

## Product Purpose

Unify administration, health, performance diagnosis, access investigation, and
content dependencies across the entire Enterprise environment.

## Operating Context

Portal address and target OS are deployment configuration (`CONSOLE_PORTAL_URL`,
`CONSOLE_TARGET_OS`). Nothing in the code assumes a particular Portal host, and the
Console itself runs on any platform that supports Python 3.12+ and Node 22+.
The current increments run on localhost and provide read-only health probes,
content search, dependency evidence, sharing prerequisites, built-in Portal
sign-in, authenticated users/groups/custom-role inspection, and membership-aware
sharing investigation, private operation history, Enterprise inventory/private
snapshots, public health collectors and separately authenticated inventory collectors.
Monitoring adds protected Portal/Server log and existing-statistics views, private
saved collections, session-bound recent-window tail, PostgreSQL aggregates and
separately granted Windows/IIS agent evidence. Fixed log/report jobs and schedules
use a separate backend identity and retain private projected snapshots.
Scheduled database/host metrics, long-term rollups and additional sources/transports
remain unfinished.
Browser reads use
anonymous visibility or the verified account's own
in-memory session. Remote access and privileged operations require HTTPS,
Console role controls, and the later deployment/administration increments.

## Capabilities and Constraints

Full target scope is in docs/Data About Idea/portal-console-full-spec.md.
Implemented capabilities must be distinguished from planned ones. Unknown health
must never be presented as Down or Healthy without evidence. Probe results describe
the Console's network vantage point, not an individual user's access.
Content search is indexed and identity-scoped. Dependency extraction covers common
item-data references with explicit bounds; external URLs are recorded but never
contacted. Access reports do not establish effective access for a named user.
Directory searches follow Community visibility and indexing, not a guaranteed
complete organization roster. Profile memberships and privilege codes are only
the facts Portal returns to the operator. Group metadata and member-list visibility
are separate. Custom-role catalogs may be unavailable to non-administrators.
Access Investigation compares the selected subject's reported memberships and
organization with visible item sharing, using the operator's verified session.
Positive matches are sharing prerequisites; absent or conflicting evidence stays
unknown. Disabled-account observations are separate from sharing restrictions.

Operation records are private to the verified exact actor and configured Portal;
they describe Console requests rather than a user's physical network path.
Collector completion and collected environment health are different facts.
Schedules persist and continue after sign-out while a worker runs; they save no
browser credentials. Authenticated inventory uses a separately configured backend
credential for its owning account and verifies the exact identity on each run.
Reported infrastructure URLs never become connection authority; Server targets
require exact configured public/admin base matches. Catalog completeness, runtime
health, registration metadata, certificate validity and OS visibility remain distinct.
Storage outages are distinct from empty history.

Log patterns are fixed inferred symptoms, with raw messages/identities/paths
withheld. Existing usage values retain native units, endings and missing gaps;
they do not establish percentiles, saturation or a first-slice width. Saved
collections and tail windows may overlap and must not be summed. Warning/error
retention is 90 days; raw usage retention is 14 days, subject to collection caps.
Database and host sources need independent backend credentials and exact
Portal/account grants before contact. Empty configuration grants no access.
Native sample coverage, health and missing setup are separate facts. These
privileged read boundaries do not authorize remote deployment or Portal writes.

## Evidence on Hand

The user supplied the Portal address and version; no credentials or real
performance measurements were provided. Do not invent live operational data.
Live anonymous search returned zero visible indexed items. UI inspection of mixed
app paths uses an isolated fixture explicitly labeled as synthetic data.
The user confirmed Portal username/password sign-in. Successful live sign-in is
unverified without credentials; isolated tests cover the implemented flow and
directory reads. Synthetic owner/reader accounts verify visibility changes,
membership attribution, permission denial, pagination, logout, and expiry.
Actual local PostgreSQL verification covers migrations, restricted runtime CRUD,
claims/admission, leases, persistence, and concurrency regressions. Synthetic UI
workflows use real local storage and workers. This is not production PostgreSQL
deployment, live authenticated Enterprise proof, or shared-session readiness.

## Product Principles

- Separate responsibilities from the beginning.
- Explain findings with evidence and actionable context.
- Apply supported changes to the actual ArcGIS deployment.
- Track operations and protect credentials on the backend.
