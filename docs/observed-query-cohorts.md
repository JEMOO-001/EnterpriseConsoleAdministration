# Compare forward observed service queries

Focused local verification passed on2026-10-18:339 backend tests, Ruff and35-file
formatting; frontend156 synthetic tests, zero-warning lint, formatting, TypeScript
and build. A fresh independent source review found no material issue. The stored
real-transport-phase JSON roundtrip is repaired without weakening strict Python
validation. Anonymous requests retain the established403/SIGN_IN_REQUIRED boundary;
expired sessions retain401. Full backend11229 passed3,554 tests with13 environment
skips and one existing TestClient warning in484.73s; Ruff/356-file formatting passed.
This checkpoint is locally verified. No real Portal, runtime database or service
was changed. [Review and acceptance limits](observed-query-review.md).

In **Performance**, choose an existing configured service probe and expand
**Compare with observed service queries**. **Run query with comparison checks**
executes one fixed empty-count query with supporting observations. It requires
current administrative lifecycle read access; a FeatureServer selection also
requires the explicit same-named MapServer mapping and enabled-extension evidence
described in [the mapping guide](service-lifecycle-mapping.md). An unsupported
selection does not silently fall back to an ordinary probe.

The ordinary empty-count probe remains available separately. Its duration includes
admission. This new measurement times only the query's request queue, transport,
response reading and validation, excluding supporting reads and progress recording.
It is a Console interval through the configured public route. It does not separate
service/database execution, Web Adaptor overhead or pure time to first byte.

One action performs at most12 native exchanges under a90-second overall budget,
including one query with its own10-second budget. Current configuration, original
session and exact registration are checked; administrative name/type, narrow layer
metadata and required lifecycle markers are sampled before and after. The strict
projection discards native usernames and arbitrary definition fields. Complete
equal observations can admit a successful query, subject to durable recording.
They cannot establish physical continuity, complete history or unobserved changes.

The capture response is explicitly provisional. The browser then reads that owned
trace's saved evidence once; it does not repeat the native query, poll or retry it.
If saved evidence is unavailable, the actual query summary can remain visible with
comparison eligibility unknown. Account/selection changes and cancellation hide
previous evidence. A genuine session expiry withholds both lanes.

Only newly reserved captures can form an observed segment. Different observations,
failed/missing captures, known overlapping attempts, superseded completion, clock
regression and retention gaps prevent joining through an uncertain boundary.
An observed A-to-B-to-A sequence does not resume the old A segment. Old ordinary
probes and native usage hours are never backfilled from today's metadata.

The separately named baseline requires five successful prior query-only samples,
uses at most50, and follows a bounded retained predecessor chain. The
window is at most30 days before the selected capture, intersected with configured
trace retention. The median and selected-minus-median are exact integer or
half-millisecond values; zero remains valid and no ratio, anomaly, health or cause
is inferred. Native transport intervals are distinct observations.

Protected routes:

- `GET /api/performance/cohort-probes/run?probe=<configured-alias>`: explicit native
  capture, ordinary private trace, provisional query summary.
- `GET /api/performance/cohort-probes/<trace-id>`: only the original Portal/account's
  retained capture and baseline; no native request.

Migration0010 adds private attempts and segment heads, without backfill. Attempts
cascade with trace retention; predecessor references preserve missing gaps. The
shared admission gate is acquired before trace/head locks, and no SQL transaction
spans HTTP. Successful segment admission seals atomically with the actual trace
finish and sampled session confirmation before commit. Unresolved attempts block
unsafe extension after a crash until their trace is recovered or retained evidence
is removed. Downgrade refuses unresolved attempts and requires an online inspection.
Only isolated test databases may be migrated during unattended implementation.

Synthetic proof does not establish mounted React behavior, actual PostgreSQL races,
Enterprise11.4 wire/privilege compatibility, deployment readiness or complete
Console implementation. These remain separate acceptance requirements.
