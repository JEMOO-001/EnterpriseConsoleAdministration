# Operation history, storage, and collectors

This document records the step 4 checkpoint. Step 5 subsequently adds authenticated
inventory collection and snapshots; see [inventory implementation](inventory-increment.md).
The step 4 local increment adds private durable Console
records and a real public-endpoint health collector. Whole Enterprise inventory,
authenticated unattended collectors, Portal changes, and shared deployment remain
later work. The review verdict is recorded separately in `operations-review.md`.

## What the operator can do

After Console sign-in, open **Operation history**. Filter the account's records
by status or operation, then inspect a record's actual requests, measured duration,
HTTP and ArcGIS error codes, classified failures, and recovery guidance. Supported
content, dependency, access, directory, and role reads are recorded. Anonymous
reads, sign-in credentials, history polling, and public overview refreshes are not.
Completed inspection work can contain failed requests and partial findings; its
summary says so. This is a record of Console requests, not a packet trace through
IIS, Portal, services, and a user's database connection.

The **Collectors** tab runs two public Portal health probes and stores their
measured observations. Run status and observed environment health are separate:
a completed collection can report degraded health, and a failed collection can
retain completed checks alongside Unknown ones. Cancellation stops current work;
retry creates a new run and keeps the original record. Schedules can be created,
paused, enabled, and edited between 60 and 3,600 seconds. Definitions and next-run
times survive restart. Missed occurrences coalesce into one run. Enabled public
schedules continue after sign-out while a configured Console worker runs; they
retain no browser token. Authenticated scheduled collectors are not implemented.

Storage/worker facts and queue counts are account scoped. An unavailable store
shows Unknown counts and unavailable history, rather than an empty result. Public
liveness and independent public health remain observable. Recorded private reads
fail before Portal work if their required history cannot be started.

## Storage setup

The default is the ignored durable file `.runtime/console.sqlite3`. Development
startup applies the initial Alembic revision. In-memory SQLite is rejected.
SQLite is for local development; production storage uses SQLAlchemy and asyncpg
against PostgreSQL. No production database or shared deployment was configured.

Set the secret backend `CONSOLE_DATABASE_URL` to a PostgreSQL URL, for example
`postgresql+asyncpg://USER:PASSWORD@HOST:5432/DATABASE?ssl=verify-full`. Encode URL
reserved characters in credentials. Never commit the URL, expose it in frontend
configuration, or put it in shell command arguments. Only the `ssl` query option
and documented asyncpg TLS modes are accepted. Use certificate verification for
production; the loopback disposable verification fixture used plaintext locally.

Use a dedicated database/schema and separate migration and runtime identities.
Run `python scripts/backend.py migrate` with the migration identity configured
through the process environment or local secret configuration. Then configure the
runtime identity with schema USAGE and SELECT/INSERT/UPDATE/DELETE on the Console
tables, including `alembic_version` reads; it needs no schema CREATE or table DDL.
Set `CONSOLE_DATABASE_MIGRATE_ON_START=false` for that runtime. Check it with
`python scripts/backend.py storage-status`. These commands report safe engine,
revision, and error descriptions, never the connection URL. Apply future migration
privilege grants deliberately; backing up and restoring the database is deployment
work, not a claim established by this local increment.

`CONSOLE_WORKER_ENABLED=false` preserves queued work and schedule definitions but
does not execute them. Keep the current development server single process because
browser sessions are in memory. PostgreSQL claim/admission tests do not make those
sessions shareable across processes.

## Execution and privacy limits

- The worker claims at most two jobs at once, checks due work every five seconds,
  renews a 30-second lease every ten seconds, and rejects stale owner completion.
  Expired work becomes Interrupted. Only the implemented idempotent GET collector
  is automatically replayed, at most three attempts; operator retry is bounded to
  five attempts. A committed cancellation prevents automatic replay even when
  committed after recovery selected an expired snapshot. Portal writes are neither
  implemented nor replayed.
- Shared admission serialization limits an actor to three active jobs and five
  schedules; database-wide limits are 50 pending jobs and 100 schedules. Caps also
  apply during schedule dispatch and interrupted-job replay. Each worker processes
  only its configured Portal namespace, while capacity remains database wide.
- The collector has a 90-second total budget, bounded transient retries with
  backoff/jitter, and the shared four-request outbound gate. TLS verification,
  no redirects, response ceilings, and fixed configured Portal targets apply.
- Request spans are stored before and after actual HTTP exchanges. The allowlist
  stores endpoint templates and validated item/group IDs; parameters, search text,
  investigated usernames, credentials, arbitrary upstream errors and bodies are
  excluded. Safe health DTOs are the only implemented job result, limited to 16 KiB.
  Actor identity is retained for accountability and isolated by verified exact
  username plus canonical Portal, never by an entered investigation subject.
- Finished jobs/traces older than `CONSOLE_TRACE_RETENTION_DAYS` (default 30,
  allowed 1–365) are pruned. At most 5,000 finished traces remain per actor.
  Retention records the applied policy. Open work is retained for recovery.
  Pruned trace pointers are cleared from surviving jobs; retained schedules may
  reference an older last-job identifier whose record has expired.
- Job and schedule mutations require the verified browser session, exact Origin,
  and CSRF value. Actions recheck the initiating account context; switching
  accounts refuses the old action before its write. Late session invalidation
  withholds private results, including during the final durable trace write.
  Polling history and self-health does not extend session inactivity.

## Verification and its scope

Root verification on 2026-10-08: 387 backend tests passed, with eight explicit opt-in
PostgreSQL skips; Ruff lint and 84-file formatting passed. Ten frontend Node tests,
lint with no warnings/errors, formatting, TypeScript, and production build passed.
Backend dependency audit found no known vulnerabilities.

Separate eight-test verification used an owned disposable local PostgreSQL 17.11
container with no host data mount. It proved actual migrations match metadata,
CRUD/collection under a runtime identity without schema CREATE, store reopen,
case-sensitive actor isolation, serialized admission/claims, schedule dispatch,
lease recovery, concurrent running-span counts, and sign-out while final trace
storage was blocked. The latter two tests reproduced real failures and proved
the fixes. PostgreSQL TLS, production backup/restore, shared sessions, and the
real Enterprise deployment remain unverified.

Independent code review found two additional issues: recovery replayed cancelled
work, and a failing body read discarded received HTTP headers. Real SQLite/HTTP
regressions and PostgreSQL lock tests reproduced them; both fixes were then scored
Resolved by the reviewer. Response-limit and stalled-body failures retain the
observed HTTP 200 alongside failed/Unknown outcomes.

The ordinary test suite migrates temporary SQLite files and substitutes only the
outbound Portal HTTP boundary and controlled clocks. It covers caps, budgets,
cancellation, shutdown/recovery, retention, malformed/forbidden/HTTP-200 errors,
redaction, late responses, owner isolation, and unavailable schemas. Existing
324 backend regressions remain passing; their assertions were not weakened.

The optional PostgreSQL tests require an explicitly disposable loopback database
named `pca_ops_check_<32 lowercase hex characters>`, a migration URL in
`CONSOLE_TEST_POSTGRES_URL`, a restricted runtime URL to the same database in
`CONSOLE_TEST_POSTGRES_RUNTIME_URL`, and `CONSOLE_TEST_POSTGRES_OWNED=1`. Run the
specific test module only in that owned fixture; it resets test tables and creates
a test trigger. It never reads the application's database configuration as a test
target. The owning harness must create/grant and clean up this database and role.

Synthetic browser verification exercised private read traces, real worker jobs,
cancellation/new-record retry, schedule state/interval changes, failure details,
restart persistence, foreign-record denial, sign-out, empty own records, and an
actual unmigrated-storage outage. Ten valid saved captures cover desktop 1,440px,
mobile 390px, and user width 643px. Two bounded root screenshot rounds were used;
every capture was saved from document top and opened. No live credentials or
Portal mutations were used. The unavailable Impeccable detector has no pass claim.
