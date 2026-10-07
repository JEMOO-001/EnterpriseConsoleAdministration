# Operation records and workers: acceptance contract

This is the implementation contract for roadmap step 4. It does not mark the
step implemented. The full specification's tracing, storage, collector, and
safety requirements remain authoritative.

## Storage and privacy

PostgreSQL is the production database specified by the product. The implementation
must include a PostgreSQL connection path and versioned schema. A local embedded
database can support development and repeatable tests, but its passing tests do
not establish PostgreSQL compatibility, shared deployment, or production readiness.
Real database/configuration requirements must appear in the final setup record.

Persist operation identity, verified actor, timestamps, terminal state, ordered
steps, durations, sanitized request metadata, HTTP and ArcGIS error codes,
classification, retry count, and recovery guidance. Preserve partial progress
across a Console restart. Record HTTP-200 ArcGIS errors as failures. A missing
database must remain a visible Console failure rather than silently discarding
required records or substituting an in-memory success.

Never store Portal tokens, passwords, cookies, CSRF secrets, authorization
headers, or arbitrary private response bodies in traces. User lookup paths and
search text require deliberate minimization. Audit actors are necessary for
accountability and require restricted access and retention. Do not present raw
upstream error text unless it can be safely redacted; a safe classified failure
is preferable to exposing a secret embedded in an error message.

Operation history is identity-scoped. A regular Portal reader must not gain
another operator's private history, snapshots, subjects, or targets by changing
a trace ID. Administration and cross-actor history require verified Console
authorization, not an assumed role from a username or a stale sign-in snapshot.

## Worker execution

A worker must claim a durable job, write progress before and after each supported
step, and finish with an explicit success, failure, cancellation, or interrupted
state. Schedule definition, next run, last result, and an execution lease must
survive process restarts. Prevent duplicate simultaneous claims. Recover only
work whose operation contract supports safe replay; Portal writes must not be
blindly repeated after an uncertain network outcome.

The first real collector can use the existing independent health probes. It
must run actual probes, persist their measured result, and show its last success
and failure. Further collectors join this execution boundary in their roadmap
increments. Do not register an unimplemented handler as an operational collector.
Browser session tokens remain transient; unattended authenticated collectors
need separately configured backend credentials with a documented secret boundary.

Cancellation, shutdown, timeout, and retry policy are observable outcomes. A
scheduled invocation must not create unbounded orphan tasks or bypass the
existing outbound concurrency limit. The Console's worker health includes
queue state, last successful execution, failure, and interrupted-job recovery.

## User workflow and proof

Provide a trace list and detail viewer with actor, operation, time, state,
individual steps, measured duration, evidence, and actionable failures. Provide
job/schedule controls and visible durable progress for implemented collectors.
Use the existing visual system and session recovery; empty history and storage
failure are distinct states.

Acceptance evidence must include real migrated test storage, process/store
restart persistence, competing worker claims, interrupted execution, cancellation,
ArcGIS failure classification, redaction sentinels, authorization isolation, and
the running UI. Focused development checks precede the user's single consolidated
final verification. Live PostgreSQL and target-environment checks are separately
identified when their required infrastructure or credentials are unavailable.
