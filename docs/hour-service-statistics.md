# Selected-hour resource statistics

Status: implemented and verified locally under the human's "Continue" on
2026-10-18. Focused and consolidated regression checks and independent source
reviews pass. This extends the existing selected-hour investigation with a fixed
summary of retained statistics. It does not complete the full performance roadmap.

## Operator workflow

Open the existing hourly usage comparison for a report resource with a currently
visible average-response series. Choose a completed UTC hour within the last
90 days, then select **Collect hour evidence**. The **Resource statistics for this
hour** table appears above the existing event timeline. Its values always describe
the whole selected interval; changing event types or a five-minute marker does not
recompute the statistics. Expand **Retained evidence** for coverage, native/missing/
excluded slice counts and observation time. Missing and excluded categories may
overlap; their sum is not an accepted-slice count.

| Native metric | Display | Unit | Retained aggregation |
|---|---|---|---|
| RequestCount | Requests | requests | Sum |
| RequestsFailed | Failed requests | requests | Sum |
| RequestsTimedOut | Timed-out requests | requests | Sum |
| RequestMaxResponseTime | Maximum response time | seconds | Maximum |
| ServiceRunningInstancesMax | Sampled maximum running instances | instances | Maximum |

A resource may represent a service, folder or site. The table does not relabel an
aggregated resource as an individual service. A value of zero is an observation;
an unknown value is not zero. A partial value describes accepted observations,
not a complete-hour total. A metric absent from the current report remains unknown
even if history exists. Missing history does not mean the metric is inapplicable.

## Scope and acceptance

- Show five existing supported metrics for the exact selected Server/report/resource
  and completed UTC hour: RequestCount, RequestsFailed, RequestsTimedOut,
  RequestMaxResponseTime and ServiceRunningInstancesMax. Use seconds for response
  time, requests for counts, and instances for sampled maximum running instances.
- Reuse current native report admission, retained capture and final visibility
  checks in the existing bounded log-context workflow. Add no extra native HTTP
  request, report create/edit, schema migration or background action.
- Confirm each metric is visible with its expected unit before SQL payload reads
  and still visible at final native recheck. Retained data cannot replace current
  authority. A disappearing metric withholds that metric's values and metadata.
- Read at most five owned hourly buckets, each at most 4096 actual UTF-8 bytes,
  scoped to exact Portal/account/configured source identity/report/resource/metric.
- Distinguish complete, partial, not retained, invalid evidence and not currently
  visible. Preserve genuine zero and valid partial sums/maxima; never label an
  incomplete value as a full-hour total or a missing metric as zero/not applicable.
- Match scalar headers and retained payload bounds/times/units, validate coverage
  and count integrality, reject duplicate/nonfinite/oversized/corrupt evidence,
  and repeat session/source/clock/window checks around waits and transactions.
  Positive coverage or a value cannot come from entirely missing/excluded slices;
  numeric-bound and ambiguous-bucket limitations withhold the value. Legitimate
  null partial buckets and partial zero values remain readable.
- Keep hourly statistics as interval evidence, separate from five-minute event
  marker counts. Add no request rate, failure percentage, percentile, saturation,
  health, physical association, lifecycle continuity or causal verdict.
- Run focused and full relevant backend/frontend checks, source/security review
  and update the checkpoint record. Browser, actual PostgreSQL and native 11.4
  acceptance remain separate pending requirements under existing restrictions.

Existing native usage readers and rollups already support these metric names and
sum/max semantics. The product specification's illustrative ServiceActiveInstances
name is not used; sampled ServiceRunningInstancesMax is the supported contract.

## Composition and review

The existing `/api/monitoring/history/log-context` response has an optional
`hour_statistics` section. A sibling model, domain projection and storage service
keep the existing context orchestrator small. Retained series are selected by
exact canonical Portal, case-sensitive account, backend source fingerprint, report,
resource and metric before payload reads. Grouped scalar admission rejects duplicate
series/buckets, wrong units and invalid timestamps. SQL bounds actual UTF-8 payload
output to five groups of 4096 bytes each; strict reopening then validates the
selected hour, unit, aggregation, value, coverage and limitations. PostgreSQL SQL
compilation and migrated SQLite execution are separate from actual PostgreSQL proof.

The source observation must follow the completed hour and precede the read clock
before SQL. The existing original-session, configuration, registration, wall-clock,
monotonic-clock and 90-second context fences remain. Final native visibility can
remove a metric's value and every retained metadata field; it cannot acquire
newly visible history. Cancellation releases the owned temporary transaction.

The browser independently projects only the rendered fields and checks exact
identity, UTC microseconds, read clocks, five fixed metrics, units, aggregates,
numeric bounds and evidence coherence. An absent legacy or malformed optional
statistics section becomes unknown without dropping independently verified average
and log evidence. No new request, cache family, dependency or event filter is added.

Independent backend review found and root's implementation corrected contradictory
partial evidence; regressions exercise both builder and migrated storage. Independent
frontend review found a misleading "Accepted slices" label; it now says "Native
slices" without subtracting overlapping categories. Both reviewers inspected the
actual fixes and reported no remaining demonstrated issue within their scope.
Final independent documentation review found no demonstrated mismatch between
these current checkpoint entries and the implemented code or verification limits.

Fresh focused backend checks: 323 tests passed in 48.64 seconds, with Ruff and
eight-file formatting clear. Fresh frontend: 172 tests passed, zero-warning lint,
formatting, TypeScript and production build passed. Final label-only correction
also passed lint, formatting and build; main chunk 451.38 kB, history chunk
80.30 kB, no size warning. Consolidated backend owned runner 38723 terminated
successfully: 3,660 tests passed, 13 environment-dependent tests skipped and one
existing TestClient/httpx deprecation warning in 462.36 seconds. Ruff and 362-file
formatting passed. This is fresh current-checkpoint proof, separate from the prior
3,554-test checkpoint. Both backend owned runners are terminal; no test process
from this checkpoint remains active.

The proposed new 18-file Claude review is awaiting separate scoped transfer
approval. No new source has been sent to Anthropic for this checkpoint. Local
independent review is complete; earlier Oracle/logging/lifecycle/timeline approvals
do not cover this implementation.

## Remaining acceptance

- Mounted React, keyboard/details/focus behavior, horizontal scrolling and narrow
  layouts remain unverified under the existing browser/startup restriction.
- Actual PostgreSQL query/transaction/cancellation behavior remains unverified.
- Native Enterprise 11.4 setup must provide current report/metric visibility and
  retained captures for the selected resource/hour under the intended account.
  No unattended live read/write acceptance or runtime migration was performed.
- Maximum running instances is a sampled maximum, not configured capacity or
  saturation. Lifecycle continuity, physical dependency and causes remain unknown.
  Request rates, failure percentages and percentiles are outside this checkpoint.
- Roadmap steps 6 and 7 remain partial; steps 8–13 remain unfinished. Report this
  checkpoint and wait for the next explicit human go-ahead; keep automation paused.

## Native contract references

ArcGIS Enterprise 11.4 documents response time in seconds and statistics by service,
folder or site. It also documents hosted-feature limitations for timeout and
maximum-running-instance statistics: [Work with server statistics](https://enterprise.arcgis.com/en/server/11.4/administer/windows/working-with-server-statistics.htm).
The REST contract supplies these fixed metric names and sampled-maximum semantics:
[Create usage report](https://developers.arcgis.com/rest/enterprise-administration/server/createusagereport/).
These references define interpretation only; this checkpoint never creates or edits
a native usage report.
