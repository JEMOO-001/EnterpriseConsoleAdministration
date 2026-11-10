# Gateway observations: next-scope source review

Controller review only, 2026-10-22. Do not dispatch or edit product code while the
IIS pool writer is active. This is a remaining-work record, not implementation.

Existing coverage is real and must be reused:

- backend/app/inventory/gateways.py already performs configured-host DNS resolution
  and a hostname/certificate-verified TLS connection to the configured port. It
  projects certificate notBefore/notAfter strings and protocol metadata. It uses
  fixed4s DNS/8s TLS bounds, the shared gate, current/final session confirmation and
  bounded writer close. The collector and private inventory snapshots already carry it.
- backend/app/clients/portal.py already has fixed public Portal health and Sharing
  info probes. Transport failures remain unknown there; HTTP server-error responses
  are actual observed endpoint responses. Do not duplicate these readers.
- Performance probes already collect bounded transport phases for actual requests;
  source/request association, shared-slot wait and resolver/TCP/TLS timing must not
  be conflated or invented when extending gateway evidence.

Concrete remaining issue found in current source:

GatewayInspector.inspect() labels DNS OSError/TimeoutError and TLS connection
OSError/TimeoutError as health='down'. These establish that this Console check could
not obtain the observation, not that the gateway/application is down. The full spec's
Unknown-versus-Down rule and the human's evidence policy require honest unknown
availability here. A verified TLS handshake is transport evidence only, not IIS,
Web Adaptor, reverse-proxy or application health. Keep explicit existing caveats.

Further gaps to verify before a new brief:

- Certificate dates are unstructured strings, without typed exact expiry evidence
  or threshold/coverage semantics. Inspect model/UI/tests first; do not add duplicate
  plain-text dates or infer all certificates from one verified peer certificate.
- DNS and TLS are separate operations; open_connection can resolve the configured
  hostname again. Do not claim the observed certificate or TCP phase belongs to a
  specific earlier DNS result or that these reads are an atomic path measurement.
- Existing DNS/TLS durations start before shared admission and can include waiting.
  Any per-phase presentation must preserve this distinction instead of attributing
  queue time to DNS or TLS latency.
- 'Resolved address count' currently uses len(getaddrinfo(...)) rows; assess whether
  duplicates require a clearer row-count label before asserting distinct addresses.

Next step after IIS acceptance: inspect the relevant inventory models/gateway tests/
UI and remaining specification requirements, prepare a minimal Claude task manifest,
then challenge the proposed correction and bounded synthetic regression plan. No
live DNS/TCP/TLS/host/Portal call, browser/server launch or deployment is authorized.
Real gateway/TLS acceptance remains pending; monitoring6/7 and8–13 remain partial.

Primary references checked without network access to any environment endpoint:

- https://docs.python.org/3.14/library/ssl.html#ssl.cert_time_to_seconds documents
  parsing certificate notBefore/notAfter GMT text into UTC epoch seconds (UTC
  interpretation since3.5). Parsing failure must leave certificate timing unknown;
  do not change the process locale or weaken certificate verification to get dates.
- https://docs.python.org/3.14/library/asyncio-stream.html#asyncio.open_connection
  documents the stream connection boundary and writer ownership. Keep configured
  hostname validation and resource cleanup; a separate TLS probe does not prove it
  used a particular earlier resolver answer. No live probe was performed.

Existing synthetic gateway regressions are in backend/tests/test_inventory_gateways.py.
Their old assertions explicitly expect down on DNS/connection failure; a future
policy correction must update those expectations with a clear before/after reason,
not delete the checks. Preserve error classification, privacy, admission and close
assertions, and add the missing timeout/late-authority/invalid-certificate cases.
