# Forward service lifecycle observations and probe cohorts

Original design, preserved from2026-10-17. The bounded manual lifecycle read and
forward observed query comparison are now implemented; their actual scope, local
proof and pending real-environment acceptance are in [the lifecycle guide](service-lifecycle.md)
and [comparison guide](observed-query-cohorts.md). The implementation seams below
describe the original proposal rather than current code status. The declared
`baseline_since` cutoff remains an operator choice, not verified lifecycle evidence.

## Smallest useful next capability

First expose a manual current-lifecycle read for an already configured service
probe. Then add opt-in forward captures before and after its fixed empty-count
query, alongside matching registration, current configuration and selected
metadata. Compare only newly captured measurements in the same observed segment
and probe version. Old probe rows and retrospective native usage hours remain
unclassified.

Call the result an **observed lifecycle-marker cohort**, not a deployment revision
or a physically continuous target. Matching observations can miss changes between
reads, restored metadata, routing changes and an unobserved A-to-B-to-A sequence.

The smallest first increment is a manual current-lifecycle view for an already
configured service probe, with no new history store. Forward capture/segment
storage and baseline activation are subsequent increments.

The manual read is implemented for configured `MapServer` probes and explicit
same-named administrative mappings for `FeatureServer` probes, with before/after
enabled-extension evidence. See [current scope](service-lifecycle.md). A public
`FeatureServer` kind alone does not establish its administrative service type;
unmapped selections are refused before native contact. Forward cohort capture,
storage and baseline activation now follow the separately documented bounded
comparison workflow; broader lifecycle/change coverage remains unfinished.

## Native evidence and its limits

- The documented Server administrative GET
  `/services/<serviceName>.<serviceType>/lifecycleinfos` was introduced in 11.1.
  Its example includes `created`, `edited`, `stopped`, `started` and
  `lastmodified`. This is a suitable candidate for Enterprise 11.4, subject to
  actual 11.4 wire and authority verification. The resource does not document a
  complete, immutable event journal or a physical node identity.
  [Esri service lifecycle resource](https://developers.arcgis.com/rest/enterprise-administration/server/serivce-lifecycle-info/)
- The REST prose calls the time Unix format. Esri's current Python API explicitly
  describes event timestamps as epoch milliseconds; keep a versioned wire
  projection and verify 11.4 fixtures rather than guessing units from digit count.
  Do not equate the native clock with the Console clock or invent a restart time
  from a current state snapshot.
  [Esri Map service manager lifecycle property](https://developers.arcgis.com/python/latest/api-reference/arcgis.layers.toc.html)
- `serviceItemId`, where returned, associates a feature service with its Portal
  item. It can help detect a changed association, but is not a restart or publish
  epoch; absence must stay explicit. A layer's `editingInfo.lastEditDate` describes
  data edits and cannot substitute for service lifecycle evidence.
  [Esri feature service](https://developers.arcgis.com/rest/services-reference/enterprise/feature-service/),
  [Esri feature layer](https://developers.arcgis.com/rest/services-reference/enterprise/layer-feature-service/)
- Configured state and real-time state are current service observations. Even two
  `STARTED` responses cannot establish uninterrupted operation between reads.
  [Esri service status](https://developers.arcgis.com/rest/enterprise-administration/server/service-status/)
- Current documentation's detailed custom-role list must not be assumed to match
  11.4. A successful ordinary layer query does not grant administrative lifecycle
  access. Denied, unsupported, malformed, truncated or timed-out metadata means
  cohort evidence unavailable, not a healthy or unchanged service.

## First workflow: read current service lifecycle markers

Proposed endpoint: signed-in, Console-reader-admitted, traced
`GET /api/performance/service-lifecycle?probe=<configured-key>`. Accept exactly one
configured probe key, no arbitrary source, URI, folder or native parameter. A
small action beside the existing service-probe selection manually reads it once;
it does not execute an empty-count query, poll, mutate or start cohort collection.

Resolve current registration and retain its private witness; exchange the
credential only for the exact configured Server. Before and after the lifecycle
read, validate a narrow administrative service name/type projection through the
trusted admin base. This administrative read must not require the unrelated
feature-layer Query/Data capability or send an empty-count query. Finish with
fresh matching registration, exact current settings/probe configuration and
session confirmation. Fix the number of reads and a finite shared deadline;
withhold the whole result on source/configuration/identity drift. Do not render a
successful lifecycle result from the middle of a failed final fence.

Use new cohesive `backend/app/performance/service_lifecycle_models.py` and
`service_lifecycle.py`, wired through the existing connection factory and normal
trace operation catalog. Reuse `ConfiguredServiceProbe` and trusted target segment
construction: on the configured admin base, service paths are
`("services", *folder, "<service>.<type>", "lifecycleinfos")`, not a URL supplied
by the browser. The current inventory service traversal already uses that admin
service-path convention.

The public DTO should contain the selected safe probe/source aliases, Console
read time, a strictly bounded list of allowed event types and reported times, an
optional validated reported last-modified marker, and fixed interpretation text.
For example, cap the native list at 128 records and refuse an over-limit or
malformed projection atomically; do not silently discard unknown event types or
return raw extras. Exclude native `user`, raw service names, paths, endpoints,
registration IDs, digests and credentials. Keep native event times separate from
Console capture time. Implement the explicitly documented epoch-millisecond
contract with synthetic fixtures; record actual 11.4 wire/permission verification
separately. Do not invent a digit-count heuristic or block unrelated local
implementation while live setup is missing.

Always state event-history coverage and physical continuity as not established,
even when every returned record validates. Availability/permission failure uses
fixed messages and preserves unknown; it must not claim the ordinary feature
query is inaccessible. Account/source changes or cancellation dispose of the old
view. The first workflow adds only ordinary operation trace persistence; it does
not create lifecycle history, a baseline or a new ongoing scheduler.

## Capture contract

Keep this evidence backend-only, separate from `PerformanceProbeResult`'s public
allowlist. Use a typed private capture envelope, not browser-supplied cohort keys
or a serialized `ServerAdmissionWitness`.

| Capture fact | Matching rule and interpretation |
| --- | --- |
| Ownership | Canonical Portal and exact case-sensitive account from `Actor`; never pool different operators. |
| Probe shape | Versioned fixed query, configured service/type/layer and timing span. Any shape or interpretation change starts a new cohort. |
| Configuration | Exact configured public/admin bases and probe definition, checked against current settings at admission and final return. A startup registry alone cannot detect current settings drift. |
| Registration | Before/after organization, registration ID and exact public/admin pair from the existing resolver. Equality proves sampled registration agreement only. |
| Lifecycle | Strict bounded native event-type/timestamp projection plus `lastmodified`, captured before/after. Discard `user` before projection/hash/storage. Unknown event types or over-limit bodies make evidence unavailable. |
| Metadata | Versioned, narrow before/after layer projection: configured ID/type/capabilities. An optional service-item association needs the same documented service-root projection before/after; a layer response lacking that field does not establish its absence. Distinguish not-read, not-returned and present. This is an observed projection, not a complete service-definition fingerprint. |
| Authority | Original actor/session and successful native reads under that credential; confirmation around every await. No stored token, session ID, invented effective privileges, or claim that permissions stayed constant. |
| Time | Console capture start/end, ordered monotonic request durations, native event timestamps and retention/recording time remain separate. Clock inconsistency refuses ordered cohort admission. |

Use a domain/version-separated private digest of the allowlisted facts; do not
hash/store an arbitrary service definition. Raw administrative definitions can
contain addresses, connection details and file paths. Digests are not public IDs
or authentication, and hashing a credential is not acceptable permission evidence.
If a keyed digest is used, key rotation must start a new segment; its key stays
outside the operation database.

Initial metadata equality is deliberately narrow. If later work needs instance
configuration or schema change detection, add a separately versioned allowlist
from the documented service definition, with strict bounds. Do not silently
promote the existing ID/type/capabilities check into same-revision proof.

## Bounded capture and append-only segmentation

1. Begin a private owned attempt before native work. Record its selected configured
   probe and capture version so admission failure, cancellation or a process crash
   cannot disappear from segmentation just because no probe result was produced.
2. Under one finite total budget, read registration, lifecycle and selected metadata;
   run the existing fixed empty-count query once; read the final observations and
   confirm exact current configuration and session. All native calls use existing
   trusted clients, request gates, cancellation, TLS and safe endpoint templates.
   Never retry a failed query automatically. Metadata enrichment is opt-in; lack
   of lifecycle authority must not be presented as denied ordinary query access.
3. Retain a fixed observation status and changed axes, never arbitrary errors or
   native bodies. Equal complete before/after facts permit sampled admission;
   changed or incomplete facts preserve the query outcome but exclude its timing
   from the cohort. A failed query may still carry valid metadata; define and
   display whether the baseline includes all terminal queries or successes only.
4. Append observations and segment transitions; never rewrite older capture
   membership. An observed A-to-B-to-A sequence starts three distinct segments,
   even if A's digest returns. Unknown/incomplete attempts, overlapping captures,
   out-of-order completion or a lost predecessor break eligibility rather than
   joining through a gap. A later changed observation brackets discovery between
   observations; it does not locate the exact native event on the Console clock.
5. Serialize only the durable segment-head update with an owner/resource-scoped
   database compare-and-swap or lock. Do not hold a SQL transaction over HTTP.
   Concurrent or stale captures that cannot establish their predecessor are
   ineligible; process-local locking alone is insufficient across workers.
6. Store only scalar bounded private digests, versions, times, statuses and opaque
   segment references, linked to owned traces. Cascade with trace retention and
   row caps; predecessor eviction or an unresolved retained attempt starts a new
   unknown boundary. Never reattach surviving rows by matching a digest. No
   historical backfill or live schema migration runs as part of this design.

Adding supporting reads changes probe cost. Version the measured span and compare
only that version's retained `PerformanceProbeResult.duration_ms`; never substitute
generic trace duration, subtract metadata round trips, or call it service execution
time. Final-query transport phases remain separately measured. A later separate
query-only duration would require its own explicit versioned contract.

## Exact implementation seams

| Existing file | Responsibility of a later implementation |
| --- | --- |
| `backend/app/performance/service_probe_config.py` | Explicit default-off lifecycle capture policy and versioned fixed destination, bounded catalog. |
| `backend/app/performance/service_query_probes.py` | Keep `resolve_registration`'s private witness instead of discarding it via `resolve_target`; orchestrate bounded pre/query/post reads and emit an outcome envelope on all admitted attempt paths. Today it has one pre-query layer read and no final registration/metadata fence. |
| `backend/app/monitoring/sources.py` | Reuse exact registered-source matching. Do not turn its request-local witness into a public or physical identity. |
| `backend/app/inventory/client.py` | Reuse trusted admin/public targets, scoped credentials, response validation and per-exchange session checks. Use the admission observer for support reads so final-query transport phases stay isolated. |
| `backend/app/auth/connections.py` | Inject the private lifecycle reader, current settings/configuration callback and capture writer. The current callback captures the startup registry. |
| `backend/app/api/dependencies.py` | Extend the private writer contract beyond successful `on_result(result)`; bind attempt/envelope to the already owned trace and original actor. No browser-supplied identity or digest. |
| `backend/app/performance/probe_storage.py`, `backend/app/storage/schema.py`, a new Alembic revision | Add a private typed sidecar/attempt/segment store, owned scalar SQL lookup, append-only observations and retention-safe head handling. Existing result JSON remains valid; absent sidecars mean unavailable cohort evidence. |
| `backend/app/performance/service.py`, `backend/app/performance/repository.py` | After owned selected-trace lookup, read bounded same-segment/version candidates. Keep existing generic operation baseline unavailable for these Server probes until a separately named probe baseline is implemented. |
| `backend/app/performance/models.py`, `backend/app/api/performance.py` | Expose only safe cohort availability, basis, sample/exclusion counts, observation-time bounds and fixed limitations, preferably on the existing private trace diagnosis. No raw witness, paths, digests or global history catalog. |

New cohesive modules should own the strict lifecycle projection and private capture
models, then the segment repository and probe-baseline builder. Avoid adding this
logic to routes, entry points or a generic comparison framework. Start with the
configured service probe; Server-information probes have no service lifecycle
resource and must not inherit this cohort by alias.

## Acceptance before calling the capability implemented

- Strict synthetic 11.4-shaped native responses: supported events and exact time
  units; absent/denied/unknown/oversized/duplicate/nonfinite/invalid fields with
  safe failures and no usernames/raw bodies retained or returned.
- Exact before/after registration, endpoint/probe configuration, item association,
  lifecycle and metadata drift, including same-alias retargeting and A-to-B-to-A.
- Native read failure, permission revocation, deadline, cancellation, overlapping
  attempts, backward clocks, restart with an unresolved attempt, SQL wait/commit
  failure and independent worker races cannot create an eligible cohort.
- Real isolated database migration/downgrade, reopen, owner/case isolation,
  pre-payload row/byte caps, retention/cascade/head eviction and old-row absence.
- Deterministic baseline proof: bounded prior samples only, same segment/version,
  minimum useful count, explicit failure selection and gaps; compare like probe
  durations, not native usage intervals or generic operation durations.
- Consolidated backend/frontend validation and independent review, then separately
  record mounted UI and real Enterprise 11.4 wire/privilege evidence. Synthetic
  proof does not complete live compatibility or deployment acceptance.

Alternatives: an operator-declared epoch is simpler but remains a declaration;
hashing every current service definition is privacy-sensitive and unstable;
grouping old rows by alias or today's metadata is invalid. Native lifecycle marker
capture plus a narrow observed projection supplies the strongest small forward
slice supported by the inspected APIs, with physical continuity and unobserved
changes still unknown.
