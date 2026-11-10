# Gateway DNS, TLS and certificate evidence

Implemented locally2026-10-22 with synthetic verification. Claude Opus5.5 High wrote
the core reader, certificate projection, service integration, summary and initial
tests/runner. Its session limit interrupted the final report. Codex completed the
human-authorized fallback: reviewed the full delta, tightened healthy-summary
conditions, clarified legacy wording, added real-session/stalled-close regressions,
and split the resource table for the measured bundle warning. Independent source
review and doc closeout of that final fallback delta are closed; controller evidence
is in gateway-independent-review-2026-10-22.md (owned27754/61192 TERMINAL0). No
native or mounted acceptance.

## What is checked

The existing inventory inspector uses only configured gateway HTTPS hosts/ports.
It performs one DNS resolution and one certificate/hostname-verified TLS connection
from the Console host. A third certificate observation is derived locally from that
connection, without another request, admission or trace span. No discovery, port
scan, credential acquisition, mutation or certificate import is added.

- Failed DNS, connection refusal/timeout and TLS EOF leave reachability Unknown.
- Certificate verification rejection and other reported handshake errors are
  degraded TLS evidence, without attributing a cause or declaring IIS/app health.
- A connection exposing no verified SSL object is unknown, never healthy.
- DNS success counts distinct resolved address strings, not resolver rows. Addresses
  themselves are not exported. The separately opened TLS connection may resolve
  again; it is not associated with a specific earlier DNS answer.
- Gateway rows say “DNS, TLS and presented certificate only”. Application/IIS,
  proxy and load-balancer internals remain explicitly unknown.

## Dates and expiry

Only the presented verified peer certificate's notBefore/notAfter fields are used.
The small inventory helper accepts fixed English-month GMT text with padded or
two-digit days and validates actual calendar components using aware UTC datetime
construction. Impossible dates, leap seconds, wrong types/grammar and oversized
text are refused without leaking raw input. No locale or TLS-verification change.

Dates are exported as ISO UTC strings or fixed Unknown facts. Missing/malformed
dates, reversed intervals, a start after the read, or an end at/before the read
leave expiry unknown: contradictory metadata is not proof of an expired leaf on
a verified connection. Certificate verification failure does not expose leaf dates
and is never retried with weaker verification.

| Remaining at the read time | Evidence |
|---|---|
| 30 days or more | Healthy validity window |
| Less than30 days, at least7 days | Degraded, CERTIFICATE_EXPIRY_WARNING |
| Less than7 days, still positive | Degraded, CERTIFICATE_EXPIRY_CRITICAL |
| Missing, malformed or contradictory dates | Unknown/unavailable |

Comparisons use exact timedeltas, without rounded days. Exactly7 days is warning;
exactly30 days is healthy. Critical expiry is a distinct fixed code/message, not
Down: the verified handshake succeeded. The conclusion and its timestamp are saved
at read time and never recalculated against the current clock on historical reads.
This does not establish chain/revocation/rotation status or coverage of all
environment certificates. The separately corrected Portal/Server catalogue now
shares the exact expiry bands, with its distinct metadata-only validity semantics;
see certificate-catalogue-validity.md. Independent source review is closed.

## Bounds, authority and tracing

Existing4sDNS/8sTLS bounds include waiting for the shared slot. The separate1s
writer-close bound remains. Observed durations begin after admission and TLS timing
stops before cleanup; DNS still includes resolver-thread scheduling and TLS includes
its own DNS/TCP/handshake. No per-phase or atomic-path measurement is invented.

A timeout before admission is separately labelled DNS_ADMISSION_TIMEOUT or
TLS_ADMISSION_TIMEOUT with no operation duration. Its span uses the existing
PROBE_ADMISSION_TIMEOUT vocabulary, classified TIMEOUT rather than NETWORK.
Actual attempted timeouts/failures retain fixed safe classifications. Private
exceptions, addresses and certificate text never enter facts/messages.

Current credential checks remain before collection/inside the shared slot, after
the handshake and before returning. Interactive SessionStore leases and collector
credential revocation propagate as session failures rather than unavailable data.
Writer close and slot release occur on success, errors, cancellation and revocation.
No request is replayed to obtain missing evidence.

## Partial and saved reports

Gateway catalogue completion requires exactly one of each fixed DNS, TLS and derived
certificate source. Once TLS is attempted, an unusable finding still counts: a
failed/unverified TLS check with certificate "not observed" leaves the catalogue
complete. A DNS failure (including DNS admission timeout) skips TLS and the
certificate check, so only DNS is recorded and the catalogue stays incomplete; that
is missing coverage, not a negative TLS finding. Its summary observation remains
DNS/TLS transport, never the local certificate check. An interrupted
configured inspection is limited/unknown, not labelled “not configured”. Existing
90s/120-request/300-resource bounds and safe partial retention remain unchanged.

The gateway row is healthy only when each required check occurs once, is healthy,
has observed availability and no failure. Missing/duplicate/partial evidence cannot
make the row green. Known negative TLS/expiry findings remain visible. Other
resource categories keep their existing selection policy.

Old saved rows are not rewritten or backfilled. Legacy failed DNS/connection Down
values are interpreted as unknown reachability in the row, with an explanation;
the expanded checks retain their recorded historical values. A separate TLS/expiry
warning still applies. Old rows without the new certificate observation cannot
gain a healthy gateway summary. Saved dates/conclusions retain their original time.
Existing exact actor/Portal ownership, retention and save-time authority remain.

The resource evidence table loads lazily within the existing InventoryPage, with
an accessible status fallback. Routes, keyed filters, account/cache boundaries,
inspection actions and nested Data Store controls retain their existing structure.

## Verification and remaining acceptance

The fixed gateway-evidence backend slice covers inventory/client/service/snapshot,
health, trace, probe and storage regressions with synthetic network peers and migrated
temporary storage. Historical gateway-increment proof (not current-tree proof): it
passed573 tests/52.17s with Ruff/six-file formatting clear; frontend278 tests
passed/979.0335ms, lint/format/types/build clear; resource-table split main497.94kB,
InventoryResources2.80kB, no bundle warning. The later catalogue increment is in
certificate-catalogue-validity.md. Later unrelated frontend work changed the tree;
the most recent recorded combined frontend proof is283 tests/main499.79kB with no
bundle warning, in dependency-sharing-review.md. No new gate run is claimed here.
Mounted keyboard/responsive/navigation verification was not run.

No environment DNS/TCP/TLS/Portal call, browser/server launch, deployment or host
action occurred. Real endpoint certificates, expiry/provider behavior, permission/
configuration, mounted UI and whole-product consolidated acceptance remain pending.
Final fallback-delta independent source review and doc closeout are closed; see
gateway-independent-review-2026-10-22.md.
