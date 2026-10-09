# Fixed Portal performance reads

The backend foundation exposes two explicit signed-in reads of the configured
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

At this checkpoint, the actual request and parent trace are durable and private;
native phase collections are response-only. Durable native-phase payloads and
React controls/results are the next implementation work. The contract in
[performance-probes-contract.md](performance-probes-contract.md) still requires
that integration and UI acceptance. The combined1460-case backend gate predates
this foundation and SQL/shared-startup changes. Whole-roadmap verification and
the broader service/time-of-week baseline, correlation and probe paths remain
unfinished. Live Portal compatibility is unverified.

Primary contracts: [Sharing root](https://developers.arcgis.com/rest/users-groups-and-items/root/),
[search](https://developers.arcgis.com/rest/users-groups-and-items/search/) and
[httpcore trace extension](https://www.encode.io/httpcore/extensions/).
