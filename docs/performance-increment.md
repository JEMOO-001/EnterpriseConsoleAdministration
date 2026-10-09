# Private Console operation diagnosis

The **Performance** page diagnoses a retained Console operation using its
recorded total span, ordered request steps and earlier comparable operations.
This is the first bounded implementation of roadmap step 7. End-to-end probes,
service baselines, resource correlation and incident timelines remain
implementation work.

## Operator flow and API

Sign in, open **Performance**, and choose an operation from the private retained
history. The chooser reuses the existing paginated trace catalog. A trace's
**Inspect performance evidence** link can also select it directly. Refresh is an
explicit read; the diagnosis links back to its private trace, referenced steps
and selected baseline records.

`GET /api/performance/{trace_id}` accepts the existing lowercase 32-hex record
identifier through the browser read boundary. The backend resolves the current
session before inspecting the identifier, then retrieves the trace together
with its exact canonical Portal and case-sensitive account. Steps and baseline
history are read only after that owned lookup succeeds.

Anonymous reads receive `403 SIGN_IN_REQUIRED`. Malformed, unknown, another
account's, another Portal's and expired retained identifiers share
`404 NOT_FOUND`. Session confirmation surrounds storage opening, owned lookup,
related reads, projection and transaction completion. Sign-out or expiry during
those stages withholds the result with `401 SESSION_EXPIRED`; no partial private
diagnosis is returned.

Diagnosis reads contact only the Console's existing operation database. They
make no Portal, Server, agent or database-metric requests, record no additional
operation trace or audit mutation, and do not extend the browser session's idle
deadline. Responses use `Cache-Control: no-store`. The frontend keys diagnosis
queries by the current session context; expiry, anonymous transitions and account
changes purge the performance query family and abort late reads.

## Timing and ranked evidence

The result exposes the measured Console operation span separately from its
wall-clock interval. Completed recorded steps expose their native measured spans,
UTC start/finish timestamps, safe catalog labels, status, allowlisted failure
classification and valid native HTTP/ArcGIS codes. Missing, invalid or unfinished
measurements stay unknown. A measured zero remains zero.

Durations, nearest-rank median and p95 are decimal strings in the API and browser,
preserving exact integer milliseconds through the signed 64-bit maximum.
No conversion to floating-point seconds, averaging of middle median values or
rounded browser number is used for those statistics.

Ranked findings distinguish observed evidence from historical comparison. They
prioritize an actual ArcGIS error code inside HTTP 200, the first recorded failed
step in Console step order, and recorded error classifications. Further findings
describe timing inconsistency, overlapping steps, a measured step spanning at
least half the measured total, or a total above the observed earlier p95. These
are recorded symptoms and comparisons; they do not establish an underlying cause
or prescribe a service, network or database remedy.

Wall-clock gaps come from uncovered timestamp intervals, using the union of
recorded intervals. Overlapping measured step durations are never added together;
gaps are never calculated as total duration minus step durations. Measured spans
and wall-clock intervals can disagree. Backward timestamps, intervals outside
the selected operation, missing completed timestamps or disagreement beyond
millisecond rounding prevent a consistent complete timeline claim. The native
measured value remains visible while gap coverage is withheld.

`timeline_consistent` and `recorded_steps_complete` describe separate evidence.
A coherent visible timeline can still omit stored steps. Known stored omission
metadata, steps beyond the bounded read and invalid projected steps contribute
to `omitted_step_count`; incomplete itemization also withholds gap coverage.
A gap never identifies which unmeasured phase occupied that interval.

DNS, TCP connect, TLS, load balancer, proxy, Web Adaptor, TTFB, download, service
execution, database execution and browser latency remain unknown. This increment
does not infer phase timings, saturation, counter rates, request percentiles from
aggregated Server reports, or correlations with host/database/log observations.

## Baseline selection and retention

One diagnosis reads at most **500 recorded steps** and **200 prior baseline
candidates**. SQL queries are parameterized, deterministically ordered and scoped
to the selected Portal/account. The diagnoser accepts no larger input sequences.

Baseline candidates must match the exact account and operation, have a recorded
terminal outcome and valid nonnegative native duration, and finish strictly before
the selected operation started. Running, missing/invalid timing, later or
equal-ending, different account/operation and selected-trace records are excluded.
Duplicate identifiers do not inflate the sample count; contradictory duplicate
timing evidence is excluded.

At most the newest **50 distinct eligible operations**, ordered by completion
time and identifier, enter the comparison. All recorded terminal outcomes
(`succeeded`, `failed`, `cancelled`, `interrupted`) are included. At least **five**
eligible samples are required before median/p95 become available. The statistic
is integer nearest rank: sorted sample index `ceil(n × percentile / 100)`, using
one-based indexing. Even-sized median therefore uses the nearest-rank convention
rather than averaging the two middle values.

The result discloses candidate, eligible, excluded and selected sample counts,
the sample ceiling, selected private trace identifiers and first/last selected
completion times. These are observations of earlier Console operations; they
are not a successful-request, service, seven-day, seasonal or time-of-week
baseline. Sparse or capped history stays insufficient rather than being filled
with synthetic observations.

Finished operation retention defaults to **30 days**, configurable through
`trace_retention_days` from one to **365 days**, with existing per-account row
caps. The service enforces the completion-time cutoff even before background
pruning: an expired finished selected trace receives the common private 404;
expired prior candidates cannot enter the baseline. Running retained traces may
be inspected, with unfinished timing and phase coverage remaining unknown.
Retention and finite query caps can shorten the available comparison history.

## Privacy and implementation boundaries

The diagnosis DTO uses explicit allowlisted projection. It exposes only already
private opaque trace/step identifiers, safe operation/endpoint catalog labels,
fixed finding wording, status/error enums, valid numeric codes and native timing
evidence. Stored summaries, step names/messages/recovery text, targets, subjects,
usernames, search text, URLs, configuration and credentials are omitted. Unknown
operation or error vocabulary produces a fixed generic label or unknown
classification rather than copying stored text.

`PerformanceDiagnoser.diagnose(detail, baseline_candidates, omitted_steps=...)`
is a bounded domain transformation. `PerformanceRepository` owns the finite SQL
reads; `PerformanceService` owns the consistent storage snapshot, retention and
fresh session checks; the API route orchestrates those collaborators. Small React
chooser, report and timeline components reuse the session-aware operation query
hook. The [performance surface contract](performance-surface.md) records the
interaction and accessibility requirements.

## Local verification — 2026-10-09

The domain gate `python scripts/backend.py check --slice performance-domain`
passed **27 tests** with lint/format checks; an independent reviewer separately
reran those cases. The connected
`python scripts/backend.py check --slice performance` gate passed **42 tests**,
also independently rerun with lint and ten-file formatting checks. Actual
migrated temporary storage and application sessions cover exact owner/Portal
isolation, common private refusals, retention before pruning, 500-step/200-candidate
ceilings, omission accounting, causal baseline order, exact large integers,
HTTP-200 ArcGIS errors, sign-out/idle expiry across storage/projection/commit,
no new trace/outbound contact and unchanged idle activity.

The combined backend gate passed **1,460 tests**, with **13 environment skips**
and one existing Starlette TestClient deprecation warning, in 168.11 seconds;
Ruff and 202-file formatting passed. This evidence predates the separate SQL
Server transport draft and does not validate that later work. Frontend
**19 tests**, lint, TypeScript and production build passed. Session lifecycle
tests include the actual performance query family in expiry, anonymous/account
transitions and late-read cancellation.

The root browser run used the real application, session and storage with synthetic
upstream peers. Its successful content-search trace showed **8 ms** measured total,
**10 ms** wall interval and a **0 ms** measured step, correctly retaining the timing
inconsistency. Eight strictly earlier samples showed nearest-rank median **13 ms**
and p95 **27 ms**. A recorded failed trace showed **48 ms** measured total,
**51 ms** wall interval, a **0 ms** step and native **HTTP 200 / ArcGIS 400**;
ranked body-error/first-failure evidence remained distinct from a proven cause.
Overlapping earlier failure starts did not create eligible baseline samples.

Private trace/diagnosis links were exercised. At 390 px width the document remained
390 px wide; the focusable step-table region contained its wider table, and a
focused ArrowRight produced positive horizontal scroll. Four local captures are
saved under `.impeccable/review/performance-traces`: success desktop/mobile and
failure desktop/mobile. Root browser checks recorded no browser warnings. Fresh
independent UI review cleared the bounded source and all four refreshed captures,
with no remaining material finding. It performed no browser interactions or tests
and claims no detector pass. The final pass reused existing table styles and code
wrapping for opaque references. At320px the pre-capture document measured305px
client/320px scroll width with a287/750px table region; no-overflow at that width
was not established. The viewport override was reset after verification.

No live Portal credentials, native environment connection, deployment, production
authorization or external Claude/Anthropic execution is established by this
increment. Step 7 remains in progress. Fixed end-to-end probes, actual network
phase measurement, service/time-of-week baselines, evidence-verified resource and
log correlation, investigation/incident timelines and the later administration
roadmap remain implementation work, separate from real-environment setup.
