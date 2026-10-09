# Fixed performance probe increment contract

This defines the bounded fixed-probe increment. Current implementation and
verified evidence are recorded in performance-probes.md; the contract alone is
not acceptance proof. Reuse verified session admission, the configured HTTPS Portal,
bounded HTTP transport, operation recording and small Performance components.

Start with two explicit lightweight reads: configured Portal Sharing root information
and authenticated Portal search (`q=*`, `num=1`, `start=1`). Each has a distinct
fixed operation identity. Accept no browser URL, hostname, path, query text,
token, SQL, DSN or destination override. A read must confirm the current session
before admission/contact and after response parsing and durable trace completion.
Source output contains fixed labels/codes and timing only, never item results,
response headers/body, account details, search text or transport event information.

Observe actual pinned HTTP transport events through an asynchronous callback.
Use a bounded allowlist of event names and native monotonic intervals. Never retain
the callback's information dictionary: it can contain headers, requests, streams,
exceptions and credentials. Unknown, unmatched, duplicate, overlapping and missing
events remain incomplete; a measured zero stays zero. Reused connections do not
establish fresh DNS/TCP/TLS durations. A connection event that includes name lookup
and TCP is labeled as a combined connection observation, with separate DNS and TCP
unknown. Response-header waiting is not proof of service/DB execution or pure TTFB.
Body-read timing is not browser rendering latency. Do not subtract separate probe
round trips to attribute load-balancer, Web Adaptor, service or database overhead.

Preserve existing trust/TLS/no-redirect and credential-header behavior, shared
admission, total deadline, finite response size and fixed safe error handling.
Make probe execution explicit. No new unattended collector, token generation,
service query, direct database query, infrastructure discovery or live target test
is authorized by this increment. Further probes and service/time-of-week baselines
remain implementation work, not missing configuration.

Acceptance requires actual application/session/storage integration with synthetic
peers, causal private trace links, source isolation, cancellation/sign-out/expiry,
transport failure/body errors, finite work and safe projections. At least one
owned loopback HTTPS peer must prove real pinned transport callbacks and verified
TLS without changing host trust; simulated callbacks alone are domain evidence.
Test labels against the installed/pinned httpcore version. Reuse incumbent UI
tokens, accessible controls, exact duration display, error recovery and bounded
desktop/mobile capture/review. Keep native/live compatibility unverified.

Primary transport contract: [httpcore trace extension](https://www.encode.io/httpcore/extensions/).
The exact event vocabulary can vary by release; this project pins httpcore1.0.9
in requirements-dev.lock. Consult its tagged source when implementing event matching.

Information uses the documented [Sharing root GET](https://developers.arcgis.com/rest/users-groups-and-items/root/),
at `/sharing/rest?f=json`; the bounded version scalar is checked and discarded.
It never substitutes a read of an undocumented `/sharing/rest/info` path.
