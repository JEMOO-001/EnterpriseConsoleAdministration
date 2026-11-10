# Database metric reader boundary

This increment adds protected Console routes, backend source/grant configuration,
composable readers and synthetic driver proof. It does not configure a real
Enterprise database, install native drivers, grant source privileges, persist
metrics or claim live database verification.

## Integration contract

Construct `DatabaseMetricService` with an `ExactDatabaseReadPolicy`, a backend-only
configuration lookup, optional adapter mapping and a shared admission semaphore.
Call `read(source_ref, DatabaseActor(canonical_portal, verified_username),
confirm=lease.confirm)`. Explicit `DatabaseReadGrant` tuples bind exact canonical
Portal, case-sensitive username and source reference. No grant exists by default.
Neither Portal role-at-login nor a browser Portal token is a database permission
or credential. The service checks permission before configuration lookup, before
connection after queueing and before delivery; a denied actor has zero source or
credential contact. The caller supplies the current verified-session identity and
confirms the lease. The lookup must return only preconfigured source settings.

`DatabaseConnectionSettings` separates host, port, database, account and secret;
there is no request SQL or DSN input. Configuration is never a result DTO. The
public result includes only a bounded source alias, engine, sample/reset times,
scope, fixed metric names and units, integer values, missing-value classification,
availability and fixed failure text. It excludes SQL, database/account names,
connection hosts/IPs, passwords, private paths and underlying exception text.

`DatabaseMetricRuntime(Settings(...))` composes the shared source registry/policy and
reader. The new protected router uses existing `Reader`/`Ops`; the current actor is
built from `operations.actor(lease)`, then the Portal base is canonicalized without
changing username case. These GETs do not extend session inactivity. Startup adds
`app.state.database_metrics = DatabaseMetricRuntime(configuration)`, includes
`app.api.database_metrics.router` and registers that router's fixed `INPUT_ERROR`
with `register_input_errors`. No route reads a Portal role or copies its token into
the database connection. Current database reads do not create operation traces or
store metric history; those require separate collector/storage integration.

GET `/api/monitoring/database-sources` returns `{sources, message}`. Entries contain
only granted source aliases, engine, configuration/setup availability and a fixed
setup code. An account with no grants sees no sources and causes no source lookup
or contact. GET `/api/monitoring/database-metrics?source=gdb-a` accepts exactly one
validated alias and rejects extra fields, duplicate aliases, SQL, DSNs, destinations
and credentials with a fixed safe 422. An ungranted/unknown alias has the same safe
403. Missing connection or optional driver is `setup_required`, never empty success.
Responses inherit Console no-store headers; expiry/sign-out withholds late results.

The user's confirmed database target is SQL Server; see
[the environment profile](environment-profile.md) and
[SQL Server setup](sqlserver-transport.md). Database monitoring targets are separate
from the Console's own history storage. The example below is synthetic and does
not configure or contact the user's server.

Backend environment configuration uses JSON arrays, with defaults `[]`:

```text
CONSOLE_DATABASE_METRIC_SOURCES=[{"key":"gdb-a","engine":"sqlserver","connection":{"engine":"sqlserver","host":"db.example","port":1433,"database":"enterprise-gdb","username":"monitoring-reader","password":"replace-with-backend-secret"}}]
CONSOLE_DATABASE_METRIC_READ_GRANTS=[{"source":"gdb-a","portal_url":"https://portal.example.com/portal","username":"ExactPortalUsername"}]
```

A configured source may set `connection` to null to keep its explicit granted setup
state. Grants require an existing source key; duplicate source/grant tuples,
mismatched source/connection engines, hostile Portal bases and unbounded lists fail
private startup validation. There are at most 16 sources and 256 grants; passwords
are bounded backend-only `SecretStr` values and source/grant settings are excluded
from `Settings` representation and serialization. Provision credentials in the
backend process environment; never submit them to the Console browser. Configuration
validation and application startup perform no database contact.

Each metric also includes computed `exact_value` decimal text. Browser consumers
must use that field for lossless signed-64-bit counter display; JSON numeric values
above JavaScript's safe-integer range can otherwise round during parsing.

## PostgreSQL implementation

`PostgresMetricAdapter` uses the existing asyncpg dependency and a new connection
for every read, with verified TLS and no retry. PostgreSQL versions 14–18 are
accepted; later or earlier versions require a verified plan. A fresh read-only
transaction explicitly executes `SET TRANSACTION READ ONLY`, a local 3000 ms
statement timeout and a 1000 ms lock timeout before the fixed preflight/aggregate
SELECTs. No tables, records, database settings or privileges are changed. The
preflight requires inherited `pg_read_all_stats` capability, `track_activities`
and `track_counts`; missing privileges or disabled statistics remain setup/unknown.

The aggregate is scoped to client backends in the connected database and excludes
the reader PID. States partition the total into active, idle, idle in transaction,
aborted idle transaction, fastpath, disabled and unknown. Blocking counts blocked
sessions once when `pg_blocking_pids` is nonempty, including prepared-transaction
blockers; returned blocker arrays and PIDs never leave the query. This function
briefly locks shared lock-manager state, so the reader is intended for bounded
on-demand/low-frequency collection, not a rapid polling loop.
[PostgreSQL statistics and visibility](https://www.postgresql.org/docs/17/monitoring-stats.html),
[blocking function semantics](https://www.postgresql.org/docs/17/functions-info.html).

Active queries older than 30 seconds are a count, not a failure/health verdict.
Committed/rolled-back transactions, deadlocks and block hits/reads remain raw
cumulative counters with the source statistics reset time when reported. Block
hits describe PostgreSQL buffers and do not measure the OS cache or disk reads.
`pg_database_size` reports bytes. No rate, cache ratio, free disk space, growth or
threshold health is inferred. Statistics can lag and reset; a null reset time is
explicitly unknown. [Statistics definitions](https://www.postgresql.org/docs/14/monitoring-stats.html),
[database size](https://www.postgresql.org/docs/17/functions-admin.html),
[transaction access modes](https://www.postgresql.org/docs/17/sql-set-transaction.html),
[timeout units](https://www.postgresql.org/docs/17/runtime-config-client.html).

## Optional native contracts

`NativeMetricAdapter` contains fixed documented SQL Server 15–17 and Oracle 19
aggregate plans and accepts an injected `NativeConnectionFactory`. It returns
`DRIVER_NOT_CONFIGURED`/`setup_required` when an applicable transport is absent.
Optional isolated [Oracle](oracle-transport.md) and [SQL Server](sqlserver-transport.md)
transports are now implemented locally; neither optional dependency is installed
or natively verified. Installed exact Python distribution metadata composes each
transport independently; SQL Server checks actual ODBC18 availability inside its
supervised child. Catalog configuration is not a native-driver or health attestation.
Every transport must accept only applicable
`DatabaseQuery` IDs, map them to the fixed SQL, enforce a two-row response ceiling,
verified TLS, three-second query timeout and cancellation/cleanup, use a new short
transaction and translate denied views into `DatabaseSetupRequired` with the fixed
`PRIVILEGES_REQUIRED` code. A generic arbitrary-SQL or browser-supplied connection
adapter is outside this contract. Native versions outside those plans remain unknown.

SQL Server plans require `VIEW SERVER STATE` on 15 or `VIEW SERVER PERFORMANCE
STATE` on 16–17 before reading metrics. Sessions and request counts remain separate
views; sessions exclude the collector. Blocking counts distinct request sessions
with positive blocker IDs; negative internal/unidentified IDs are not treated as
identified session blockers. Long requests use native elapsed milliseconds above
30000. ROWS/LOG file allocation converts native 8 KiB pages to bytes, not used/free
storage. SQL Server has no `SET TRANSACTION READ ONLY` equivalent; SELECT/VIEW-only
account grants and the query allowlist must enforce this boundary.
[Session/permission definitions](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-objects/sys-dm-exec-sessions-transact-sql?view=sql-server-ver16),
[request definitions](https://learn.microsoft.com/en-us/sql/relational-databases/system-dynamic-management-objects/sys-dm-exec-requests-transact-sql?view=sql-server-ver17),
[file allocation units](https://learn.microsoft.com/en-us/sql/relational-databases/system-catalog-views/sys-database-files-transact-sql?view=sql-server-ver16).

Oracle plans return this instance's user sessions for the current container,
excluding the current SID; they do not establish coverage of all RAC instances or
containers. Native ACTIVE/INACTIVE/KILLED/CACHED/SNIPED states remain distinct.
`VALID` blocking and `UNKNOWN` blocking are separate counts. Long active execution
uses `SQL_EXEC_START`, not the age of the last session state. The optional driver
must start with `SET TRANSACTION READ ONLY` and use grants only to the required
views. PostgreSQL counters/size are not substituted for unavailable native metrics.
[Oracle session semantics](https://docs.oracle.com/en/database/oracle/oracle-database/19/refrn/V-SESSION.html),
[Oracle read-only transactions](https://docs.oracle.com/en/database/oracle/oracle-database/19/sqlrf/SET-TRANSACTION.html).

## Bounds and proof

The shared gate defaults to two reads. Queueing, configuration, connect and reads
share a ten-second deadline; driver connection/query timeouts are three seconds.
Cancellation propagates and the PostgreSQL close has a one-second hard cleanup
ceiling with terminate fallback. Fixed PostgreSQL queries return at most two rows;
exactly one aggregate row is accepted and at most 24 columns are projected. Native
drivers must enforce their two-row fetch ceiling. Output contains at most 32
allowlisted metrics; no source strings or arrays are retained. Numeric projection
accepts nonnegative integers/integral finite Decimals through signed 64-bit maximum,
without coercing strings/floats/booleans or converting enormous numbers first.
Missing/invalid values stay null, never zero. Aware source timestamps are required
for complete samples; impossible session partitions are rejected. Statistics reset
absence does not invalidate the observed raw counters or invent their start time.

`test_database_metric_readers.py` exercises real service, SQL plan selection,
transaction/TLS/timeout setup and projection with only external database drivers
replaced. Cases cover exact actor/Portal/source denial before configuration/contact,
missing setup, unsupported version/privileges, fixed SQL scope, native units, huge
numbers, malformed/null aggregates, row/column ceilings, timestamps, raw counters,
privacy sentinels, cancellation/deadlines and sign-out while queued/after sampling.
Root's combined backend check provides the recorded result; live DB proof remains
unperformed. Focused runs must use `.runtime/pytest-db-metrics` as their basetemp to
avoid concurrent test-directory cleanup.

`test_database_metric_api.py` composes the actual router, Console session/browser
boundary, operations actor and runtime, replacing only external Portal/database
transports. It checks anonymous/case/actor/Portal denial before configuration/contact,
granted catalog isolation, separate backend credentials, safe input/driver failures,
explicit missing/native setup, real source plan reads, late expiry/sign-out,
configuration JSON/uniqueness/bounds and exact decimal counter output.

The browser helper `tests/fixture_database_metrics.py` exposes
`DatabaseMetricsFixture(PORTAL, ORIGIN).runtime`. Its external connector alone is
synthetic; the actual PostgreSQL adapter, transaction/preflight/query plan, grants
and projection run unchanged. `fixture-owner` sees `synthetic-db-complete`,
`synthetic-db-missing` and `synthetic-db-reset`; `fixture-reader` has only an explicit
grant for the missing case. Complete includes the exact signed-64-bit maximum
counter, missing retains null counters/reset, and reset provides low raw totals
with a fresh source reset timestamp. Fixed aliases identify this as synthetic
browser evidence; no live database or health is claimed. Fixture helper tests cover
actual API/account switching, denied contact, precision, missing/reset semantics,
fixed transaction setup and cleanup. Native cleanup-failure/time-limit regressions
also retain Oracle's instance/current-container scope for partial observations.

Pending integration: Console UI,
metrics storage/retention/rollups and collector jobs. Grant/source provisioning is
backend environment configuration; browser grant management is not implemented.
Pending external setup: actual least-privilege accounts, verified TLS, native driver
implementation/installation, native view grants and real read-only connectivity proof.
