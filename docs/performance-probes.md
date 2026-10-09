# Fixed Portal performance reads

The backend exposes two explicit signed-in reads of the configured
HTTPS Portal: Sharing root information and search with `q=*`, `num=1`, `start=1`.
Each has a distinct private trace operation. Caller query parameters cannot
override the destination, token, query, path or page size. No live target was
contacted during implementation.

The response contains fixed labels, HTTP/ArcGIS codes, classified failures,
actual aware UTC capture timestamps and exact decimal-string millisecond spans.
Version and search results are validated inside the recorded request and then
discarded. HTTP 200 ArcGIS failures remain failures. A completed read does not
establish health, service execution time or another user's access.

Native observations use the pinned httpcore1.0.9 asynchronous trace callback.
Its information argument is never accessed or retained. At most64 supported
events and16 cycles are projected. Missing, repeated, overlapping or unmatched
events remain limited evidence. Zero is preserved. Connection observations
combine name lookup and TCP; reuse can omit connection and TLS entirely.
Response-header waiting is not pure TTFB, and body streaming is not rendering.
Separate probe durations are never subtracted to attribute infrastructure cost.

The attempt budget is10 seconds and includes shared admission. A queue timeout
before an exchange is attempted is classified as a Console `TIMEOUT`, with
unobserved network phases. Actual attempted connection/read failures retain their
network classification. Required durable request/trace finalization can wait
outside the attempt budget; results are withheld if storage fails or the current
session ends during that wait. Sign-out, expiry and external cancellation keep
their existing boundaries. Default TLS trust, no redirects, backend credential
headers, the shared four-slot gate and2MiB body bound are preserved.

Foundation verification:22 phase cases plus independent22,207 focused probe and
existing-read cases,5 actual owned HTTPS cases plus independent5, and85 connected
application/session/storage cases (18 new). Ruff and formatting passed. An
independent review found and cleared response-shape recording and admission-
timeout classification defects. The localhost TLS fixture is a public PSF test
key, trusted only by a dedicated test context; ordinary CA and wrong-hostname
connections are refused before application HTTP credentials are received.

The actual request, parent trace and native phase collection are durable and
private. Migration0006 adds one immutable bounded typed payload per trace, with
deletion cascading from the existing trace retention/pruning policy. Exact
Portal/account ownership, operation matching and retention are checked before
reading the payload. Invalid, duplicate-field, oversized or incompatible stored
payloads are withheld; missing evidence never becomes a zero measurement.
Retained diagnosis includes the original collection without another Portal read.

Storage/API acceptance passed103cases, including52new storage cases, and an
independent103case rerun/source review. Migration downgrade/reupgrade preserves
earlier rows and admission gates. Actual ASGI cancellation exposed a connection
cleanup leak; bounded shielded completion within PerformanceService now releases
connections for cancelled writes and retained reads. No global Database behavior
was changed. PostgreSQL execution of this migration remains unverified.

React controls, exact evidence and private retained links are implemented. The
query is disabled until an explicit action; identity changes, focus and reconnect
cannot start a probe automatically. Existing session cancellation/purge applies.
Frontend22tests/lint/format/types/build and independent source review passed.
The production-composition fixture uses an owned localhost HTTPS peer and an
isolated certificate trust context. Its110focused cases prove native fresh/reused
callbacks, exact retained evidence after reopening storage, private ownership,
expiry withholding, finite input/work and bounded TLS-stream cleanup. No host
trust setting is changed.

Actual browser checks proved no initial/refresh/account-switch replay, one fixed
operation from a double click, fresh seven-phase and reused five-phase evidence,
measured zero, HTTP200/ArcGIS400 failure, private404 after switching identities,
and retained reload. Four desktop/390px captures passed independent review.
The native table is contained at357/750px with focused ArrowRight movement40px.
At320px the inherited body minimum and15px scrollbar produce305px client width
and320px scroll width; complete narrow-width no-overflow is not established.

Review identified a misleading inherited success label for a failed read.
The final source now labels Console recording status separately and shows the
fixed Portal read outcome/codes beside it; the chooser also labels recording
status explicitly. Source review, lint/format/types/build passed after correction.
Those four captures predate the wording correction. Final text/layout and clean
fresh browser logs remain unverified: browser security refused the saved internal
error page after resumption, and the operator was asked to reopen the allowed
local preview. No blocked browser action was retried. Historical logs contain one
transient HMR error while related modules were edited; this is not a clean-log claim.
The combined1460-case backend gate predates
this foundation and SQL/shared-startup changes. Whole-roadmap verification and
the broader service/time-of-week baseline, correlation and probe paths remain
unfinished. Live Portal compatibility is unverified.

Primary contracts: [Sharing root](https://developers.arcgis.com/rest/users-groups-and-items/root/),
[search](https://developers.arcgis.com/rest/users-groups-and-items/search/) and
[httpcore trace extension](https://www.encode.io/httpcore/extensions/).
