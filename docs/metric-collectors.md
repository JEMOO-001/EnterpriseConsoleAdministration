# Private native metric collection

The `metric_collection` job stores fixed database aggregate and Windows/IIS agent
reads as private native snapshots. It uses the same `DatabaseMetricRuntime` and
`HostMetricRuntime` instances as interactive reads. The collector creates no
independent connection adapters, SQL plans, source discovery or host configuration.

These snapshots preserve observed counters, gauges, reset/sample times, CPU sample
windows and projected IIS records. Repeated database counters and overlapping IIS
windows must not be summed. This feature does not calculate rates, historical
rollups, percentiles, baselines, saturation or a health verdict.

## Backend setup

Configure a separate collector username, token and aware expiry using the existing
`CONSOLE_COLLECTOR_USERNAME`, `CONSOLE_COLLECTOR_TOKEN` and
`CONSOLE_COLLECTOR_TOKEN_EXPIRES_AT` settings. A browser session token is never
copied into scheduled work. Every run verifies the exact account through the fixed
Portal `sharing/rest/community/self` request before native source contact.

Set `CONSOLE_METRIC_COLLECTION_PLANS` to a JSON array of fixed selections:

```json
[
  {"kind": "database", "source": "enterprise-db"},
  {"kind": "host", "source": "enterprise-host"}
]
```

The aliases above are examples. Every alias must already exist in the appropriate
`CONSOLE_DATABASE_METRIC_SOURCES` or `CONSOLE_HOST_METRIC_SOURCES` list. Configure
the native connection and the exact Portal/account/source read grant separately;
see [database metrics](database-metrics.md) and [agent readers](agent-readers.md).
The collector's owning username needs every selected source grant. Portal roles do
not substitute for these grants. Connections and credentials remain backend-only.

Selections accept only `kind` (`database` or `host`) and `source` (a configured
lowercase alias of at most 48 characters). At most eight unique kind/source pairs
are accepted. Duplicate selections, arbitrary destinations and additional fields
are rejected. Default selections are empty and contact no native source.

Availability means admission is configured: separate unexpired owning identity,
fixed selections, shared runtimes and exact grants. It does not prove that a
database driver, monitoring privileges, agent TLS, Windows source or IIS file is
ready. Authorized reads with missing setup retain that safe unavailable evidence
and finish with incomplete coverage.

## Operations and retained reads

The existing jobs and schedules APIs accept the fixed `metric_collection` kind.
Schedule intervals remain 60–3600 seconds. Jobs/schedules are isolated by the
configured Portal and exact case-sensitive owning account. Browser sign-out does
not stop a separately configured backend identity. Missed occurrences are
coalesced by the existing worker; schedules run while an enabled Console worker
process is running.

`GET /api/monitoring/metric-collector-status` returns the safe `available`/`message`
admission result. `GET /api/monitoring/metric-latest?kind=database&source=alias`
or the corresponding `kind=host` reads the asking account's latest retained
snapshot. The route accepts exactly one kind and one source, with no connection
options. It checks the current configured exact grant and shared runtime grant
before storage access and again before returning the result. A granted source
without a retained snapshot returns `null`; denied sources return a safe error.
Retained selection also matches the current authorized runtime's physical source
identity. Reusing an alias for another database or agent cannot return the old
target's snapshot as current evidence. Credential rotation alone retains the same
source identity.

Each job result contains the collection time, planned source count, saved private
snapshot IDs, fixed source kind/alias, per-source completeness and total
completeness. Source content remains in the private snapshot read. Traces record
the actual Portal identity request and fixed native step labels/endpoints;
database SQL, connection host, source paths, credentials and driver exceptions
are never recorded. A successful snapshot step establishes source completeness,
not component health.

The total batch budget is 90 seconds within the worker's 110-second job budget.
Existing runtime read budgets, gates, TLS boundaries and response bounds remain
in force. Cancellation checkpoints surround reads and saves. Before committing a
snapshot, the owning transaction checks the job's cancellation flag, then confirms
the backend credential, current fixed selection and exact source grants again.
Expiry, token replacement, removed selections/grants and changed Portal identity
stop further reads. Already committed snapshots remain private historical evidence
when a later source times out or loses authorization.
The snapshot transaction locks its current running job row before metric admission
and checks the exact lease owner, unexpired lease and cancellation both before the
write and before commit. A recovered worker cannot save late native evidence under
an old attempt. Lease loss interrupts the attempt with the existing replay policy;
operator cancellation remains a separate outcome.

## Storage and retention

Alembic revision `0005_metric_collections`, following `0004_usage_history`, creates
the separate `metric_collections` table and `metrics` admission gate. Rows are
partitioned logically by canonical Portal, exact account, metric kind and source
alias and a backend-only source fingerprint. Each row holds one bounded projected
snapshot; it is not an event ledger.

The fingerprint is SHA-256 of a versioned canonical source tuple, read only after
exact grant checks from the injected runtime's actual authorized configuration.
Database tuples include engine, host, port, database, monitoring username and the
expected Oracle server certificate subject when configured; agent tuples include
the canonical HTTPS base URL. Passwords and agent read keys are excluded. A source
without connection setup has a separate namespace. Neither the fingerprint nor
the underlying private tuple appears in responses, request fields, logs or job
arguments. A source remap during a read/save or retained lookup stops that operation
before the result is returned; the fingerprint is rechecked before commit.

Projected payloads are capped at 2 MiB. At most 80 snapshots per account and kind
and 1000 per Portal and kind remain. Admission and idle pruning share the metrics
lock on PostgreSQL; SQLite uses the existing transaction serialization. These
count caps can shorten the available history below 14 days.

Snapshot age and native sample/IIS record age are both limited to 14 days. Values
more than 60 seconds in the future and undated observations are omitted. Database
reset timestamps retain their source meaning and do not determine value age.
Retained database counters preserve exact signed-64-bit text; genuine zeros remain
zero, and unknown values remain null. Old IIS records are removed without
rewriting rows-seen into a new claim of empty coverage. Retention omissions mark
the saved report incomplete and add a fixed limitation. Saves copy reports before
retention, so the native result is not changed in place.

## Implementation wiring and verification

`operations_runtime` accepts optional `database_metrics` and `host_metrics`
keyword arguments. Production and synthetic fixture composition should pass their
existing app runtimes, rather than construct new adapters. Omitting a required
runtime makes metric collector admission visibly unavailable. The runtime exposes
`operations.metric_sources` for fresh retained-read authorization and registers the
metric retention hook alongside existing inventory/log/report hooks.

Focused verification on 2026-10-08 passed Ruff lint, formatting for the 13 owned
files, and 30 tests in 9.89 seconds using
`python scripts/backend.py check --slice metric-collector`. Tests use real app
sessions/routes, jobs, schedules, traces and migrated SQLite storage; only Portal,
native PostgreSQL connection, agent HTTP and selected clock boundaries are
synthetic. Coverage includes after-sign-out collection, exact counters, null/zero
values, fixed/private traces, missing configuration and exact grants, queued
expiry/identity mismatch, held-read cancellation/revocation/token rotation,
partial source evidence, batch timeout with earlier snapshots, grant checks before
retained lookup, caps/age/isolation, restart/pause/coalescing and competing workers.
Additional source-namespace and lease regressions cover database/agent alias remaps,
credential rotation, source changes during held reads, recovery by another worker
with no old-attempt snapshot, and an expired still-owned attempt remaining
interrupted/replayable rather than falsely labelled operator cancellation.

Independent bounded backend review cleared the final namespace and lease-fence
changes with no remaining material findings, and separately reran the 30-case
focused gate in 9.80 seconds with lint/format checks passing.

These checks establish local implementation proof. Consolidated backend/frontend
verification and browser checks belong to the controller's final handoff.
Real database/agent credentials, native Windows setup, live Portal
validation and shared deployment are separate required environment checks.
