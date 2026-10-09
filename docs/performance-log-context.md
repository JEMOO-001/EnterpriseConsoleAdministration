# Planned Server log context for a usage hour

Status: acceptance contract for the next step 6/7 increment. This capability is
not implemented or verified. The full investigation timeline remains unfinished.

The existing private hourly response comparison will offer an explicit **Server
logs for this hour** action. It should show useful adjacent evidence for the same
currently admitted Server and UTC window, without claiming a cause of latency.

## Inputs and admission

Use a configured Server alias, current visible report/resource and one completed,
aligned UTC hour within the supported 90-day log window. Preserve the existing
opaque references, exact selected metric/unit, native-hour coverage and comparison
bounds. Missing retained native values remain missing; a fresh log read cannot
reconstruct an absent hourly average.

Bind both evidence reads to the same currently verified configured public/admin
endpoint and registration cohort. Confirm current source identity, resource
visibility and exact session around admission waits, native reads, persistence
and final projection. Changed or unverifiable admission withholds a combined
result. Endpoint equality does not establish physical machine identity, historical
service continuity, absence of resets or uninterrupted availability.

Read only that Server's WARNING/SEVERE logs for `[hour_start, hour_end)`, using
the existing three-page/600-row bound and safe native log projection. The request
is manual; it creates no polling loop or default background contact. No new
destination, raw path, query language, token or host/database mapping is admitted.
Enforce the half-open interval on typed event timestamps; do not assume the native
API's end boundary is exclusive. Preserve scan/retention omissions and coverage
when boundary filtering removes an event. Use one bounded overall request budget
covering admission, both reads, retained lookup and final revalidation, rather than
adding separate 90-second inspections indefinitely. If final admission cannot be
established within that budget, withhold the combined payload and retain only the
actual safe failure trace and any previously committed private evidence.

## Meaning and presentation

Present the native hourly average and earlier-hour comparison beside timestamped
safe log summaries, their coverage limits and capture times. Explicitly describe
these logs as same-Server/time context. Service association, causality, report/reset
continuity and clock synchronization remain unknown. Empty and partial reads
retain their existing distinct observations; neither establishes a healthy source.

Retained Server log collections currently identify only a configured alias. Their
`service_ref` and usage `resource_ref` use different namespaces. Do not join those
old references or infer a historical source identity. Host/database snapshots also
lack an evidenced mapping to a selected service and are excluded from this slice.
Do not subtract independent probe durations or infer database/resource saturation.

Link only actual owner-private Console operation/trace IDs from this read. Native
Server request references are not Console trace IDs. Reuse existing session-aware
manual hooks and small comparison/log components; preserve cache purge and abort
when the account context changes.

## Storage and proof

Reuse scoped credentials, safe projections, exact Portal/account isolation and
bounded transaction cleanup. A cancelled request returns no combined payload;
already committed snapshots may remain private history. A retained combined
artifact must carry verifiable private source provenance. If that cannot be
established with existing storage, start with an explicit transient result and
record its limitation rather than fabricating a durable join.

Required proof: actual migrated application/session/storage boundaries, current
source retargeting and registration changes, absent resource visibility, complete/
partial/empty log coverage, inclusive/exclusive UTC boundaries, foreign account,
expiry/sign-out, cancellation during reads and persistence, storage failure and
overall deadline/admission exhaustion, plus zero host/database contact. External
peers remain synthetic. Run focused checks
and independent review before a Git checkpoint; mounted visual acceptance and
live compatibility remain separate verification requirements.

Source inspection established an additional prerequisite: current
`MonitoringSourceResolver.resolve_target` validates the Portal organization and
unique registration ID but returns only `InventoryTarget`. The usage
`history_source_ref` hashes configured public/admin endpoints, and `logs()` returns
no corresponding source witness. Introduce a private request-local admission
witness through these boundaries before comparing them; do not treat the existing
endpoint hash as a registration or lifecycle identity. Keep raw IDs, endpoints,
tokens and the witness out of public DTOs and diagnostic messages. A before/after
match describes observations at those instants, not continuously observed external
configuration or proof that no intermediate change occurred.

The existing `visible_report` also captures a private report before selected
resource admission. Preserve its existing behavior without promising an atomic
combined artifact. The initial context result should be transient unless verified
provenance and private combined retention are deliberately implemented and tested.

Likely reuse boundaries: monitoring source resolution, service/log readers,
comparison storage, collection storage and API visible-report admission. Introduce
only a small context model/service/route and corresponding manual UI composition.
Investigate exact owner contracts before editing; this file is not permission to
expand source trust, weaken current grants or execute live requests unattended.
