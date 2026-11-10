# Certificate catalogue validity and expiry

Codex's authorized ordinary-usage fallback implemented this correction2026-10-22
while Claude was session-limited. Local proof is complete. Independent source review
and doc closeout of this fallback and gateway's final delta are closed; controller
evidence is in gateway-independent-review-2026-10-22.md (owned27754/61192 TERMINAL0).

The existing bounded Portal/Server certificate catalogue continues reading safe
alias/issuer/subject/date metadata through the actual inventory client. No new
endpoint, credential, native store access, certificate download/import or request.

- A successful HTTP metadata read no longer leaves invalid/missing/reversed dates
  healthy. Validity is Unknown/unavailable, with a fixed safe reason.
- Exactly30days is healthy; less than30days is warning, less than7days critical.
  Both warning/critical use degraded health with distinct fixed codes/messages.
- Expired/not-yet-valid catalogue dates are concrete degraded validity evidence,
  not proof an application or TLS endpoint is Down.
- After a successful metadata response, the detail observation's checked_at is one
  aware UTC interpretation instant taken after that response, saved with its
  conclusion. When the detail read fails, no validity is interpreted and checked_at
  stays the request-start time from the existing CollectionRun read path. In both
  cases duration_ms still measures the HTTP operation and the native trace keeps
  its own request timing. Neither time is live TLS or trust evidence. Reopening
  saved reports never recalculates against the current date.
- Gateway and catalogue reuse a tiny inventory-only expiry-band function. Each
  independently checks its own date validity/scope first. The verified gateway path
  with contradictory dates still stays unknown; catalogue metadata can establish
  expired dates without establishing whether that certificate is used or trusted.
- Catalogue completeness still describes enumerated aliases, independently of
  detail availability/date validity. Existing20alias, resource/request/time bounds,
  trust/authority/privacy and actor/Portal snapshot ownership are unchanged.

Existing epoch-millisecond projection is retained without heuristics or changes to
other callers. These fields were introduced at11.1, so they cover the11.4 target;
millisecond interpretation follows the documented13-digit response examples:
[Server certificate](https://developers.arcgis.com/rest/enterprise-administration/server/certificate/),
[Portal certificate](https://developers.arcgis.com/rest/enterprise-administration/portal/ssl-certificate/).
Actual11.4 provider representations/permissions remain native acceptance items.

Historical catalogue-increment proof (not current-tree proof): owned35474 TERMINAL0,
593backend tests/59.43s, Ruff/nine-file format clear. This includes both actual Portal/Server app-route cases for exact
microsecond-adjacent thresholds, expired/future/bad/non-finite/oversized metadata,
native403 preservation, private saved equality/no new native calls and explicit
reinspection changing the later conclusion. Original45-day positive integration
and gateway regressions remain. This increment did not change frontend source/tests;
its frontend reference at that time was the historical278-test/main497.94kB
no-warning gateway proof. Later unrelated frontend work changed the tree; the most
recent recorded combined frontend proof is283 tests/main499.79kB with no bundle
warning, in dependency-sharing-review.md. No new gate run is claimed here.

No live connection or browser/server launch occurred. Catalogue metadata is not
live TLS trust, revocation/chain/import/rotation/all-cert coverage or application
health. Mounted/real-environment and consolidated whole-product acceptance remain
pending.
