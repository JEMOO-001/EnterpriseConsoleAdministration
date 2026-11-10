# Implement bounded gateway transport/certificate evidence

Resume SAME f43251c7-49ff-4dca-9f8b-be7166ba834c, exact Opus5.5 High, NORMAL WRITER.
Read-only design79103 hit a turn cap; report83723 TERMINAL0 is complete. Not a
provider limit. This is the sole product writer. Source scope is already approved;
no human progression/transfer question is needed. Original exclusions, ordinary
usage/no-paid/reset/API/extra credits, no native/live/browser/server/fixture launch,
no runtime artifact access/commit/process inventory/denied commands remain binding.
Use synthetic boundaries and isolated temp storage through approved fixed runners.
Codex owns controller/review/continuation records, then independently verifies.

## Decision and challenges to the design

Implement alternative A: existing facts + explicit certificate Observation, without
a new optional DTO/parallel framework. Dates are safe UTC display facts; closed
health/failure/message conclusions are decided/stored at the observation time and
never recomputed against the current time when reading old reports. Keep unrelated
catalogue certificate rules unchanged and document their remaining inconsistency.
These decisions resolve your questions; do not ask the human to decide them:

- <7d is a fixed critical-expiry code/message with degraded observation health, not
  Down. Exactly7d is warning; exactly30d healthy. No severity enum expansion.
- SSLEOFError and DNS/connection refusal/timeout remain Unknown/unavailable: they
  do not establish application health. Certificate verification rejection is
  concrete degraded TLS evidence, with unknown leaf dates; no verify_code-based
  leaf/chain attribution or unverified retry. Other SSLError may retain degraded
  handshake evidence, but never invent the cause or IIS/app health.
- A verified stream with missing ssl_object is NOT healthy; preserve close. Missing/
  malformed certificate metadata must not crash or leak raw text. Fixed failure.
- Reject dates contradicting the verified path: end<=observed, start>observed or
  start>end must leave certificate dates/conclusion unknown, not pretend expired
  leaf proof or label a negative remaining interval 'expires within7days'.
- ssl.cert_time_to_seconds may normalize invalid calendar components. Ensure
  strict actual calendar validation (including non-leap Feb29, Feb30, leap seconds,
  hours/ranges) using an explicit English-month grammar/datetime construction or
  equivalent strict roundtrip. No locale change, naive timestamps or float-day
  rounding. Support the standard padded one-digit day. Bound input and redact
  malformed raw text; only ISO UTC or fixed Unknown date facts are projected.
- The frontend legacy-Down explanation is REQUIRED, not optional for bundle size.
  If actual build crosses500kB, use a narrow logical InventoryPage lazy route/Suspense
  boundary following App.tsx's existing patterns; no threshold increase or giant
  refactor. Keep all keyed inventory pages, data validation children, session/cache
  boundaries, navigation and category behavior. Do not fabricate mounted proof.

## Required behavior

Reuse current GatewayInspector, InventoryService, Observer, private snapshots and
small inventory UI. Do not duplicate Portal/performance probes, add endpoint/config
or discover targets. One configured host/port and its presented verified leaf only.

1. DNS and connection failures are unknown/unavailable with fixed safe classifications.
   Distinguish shared-slot admission timeout from an attempted operation. Preserve
   overall4sDNS/8sTLS/1sclose bounds and no unbounded queued tasks. Reuse existing
   PROBE_ADMISSION_TIMEOUT vocabulary with _REPORTED_FAILURES TIMEOUT mapping.
   Time values exclude shared admission wait AND TLS cleanup, honestly include
   resolver-thread scheduling and that connection's own DNS/TCP/handshake. No phase
   separation, slow-DNS policy, same-DNS-answer or atomic-path inference. Use clear
   fixed messages. No address text exported; distinct address count, not row count.
2. Always retain explicit application/IIS/proxy unknown caveat. On successful verified
   TLS, dates are from that peer only. Certificate Observation has fixed source,
   current read time, strict <30d/<7d rules, safe unknown messages/failure for absent/
   invalid dates. It is a derived local check, not a third network request/span/admit.
   No raw upstream dates/protocol/exception object. Protocol remains bounded safe
   text under existing projection. DNS failure still short-circuits TLS.
3. Current/final authority is not swallowed. Preserve safe resource cleanup on every
   success/error/cancel/late revocation; do not add a false succeeded span when no
   native operation was attempted. Saved partial/timeout rows remain honest.
4. Service completeness must use explicit required sources rather than len==2 or
   arbitrary last entry. Catalogue observation remains DNS/TLS transport, not the
   certificate-derived check. Fix within this flow the interrupted gateway catalogue
   incorrectly labelled not_configured: it was configured but not completed, so
   unknown/limited or unavailable with fixed wording. Keep unchanged request/resource/
   wall bounds and partial-retention behavior. No unsupported completeness claim.
5. Tiny tested gateway-summary helper, only category gateways. Require the fixed DNS,
   TLS and certificate sources for healthy; partial/DNS-only/missing/duplicate source
   evidence cannot be green. Ignore arbitrary unrelated observation success. Preserve
   known negative TLS/expiry evidence without fabricating a cause. For legacy
   DNS_UNAVAILABLE/CONNECTION_UNAVAILABLE recorded Down, summary Unknown with a plain
   explanation; details may retain historical recorded value, clearly distinguished.
   Legacy missing cert check remains unknown; no historical date recalculation.
   Other categories keep current selection rules, no broader health refactor.

## Minimal read/edit manifest

Original task's necessary guidance/read manifest persists. Correct path:
backend/app/inventory/snapshots.py, not nonexistent storage.py. Existing inventory
slice IS present scripts/backend.py:100, but it omits gateways. Add a bounded
gateway-evidence check/test slice including changed source and relevant inventory/
observer/classification/snapshot/service regressions. Do not run blanket all merely
because you did not see a slice. Protected test_config.py is never read/edited.

Expected edits:
- backend/app/inventory/gateways.py; small new gateway-certificate helper if clarity
  requires it, no generic utility/framework
- backend/app/inventory/service.py
- backend/app/operations/catalog.py (one reported-failure mapping)
- backend/tests/test_inventory_gateways.py and a small task-specific service/snapshot
  synthetic regression file or actual relevant existing inventory tests
- scripts/backend.py (bounded check/test slice only, keep other choices)
- frontend/src/features/inventory/gateway-summary.ts (new)
- frontend/src/features/inventory/InventoryResources.tsx
- frontend/tests/inventory-gateway-summary.test.ts (new)
- frontend/src/App.tsx ONLY if a measured bundle warning requires a logical route split
- docs/gateway-evidence.md (new feature doc), scoped Security-Checks.md entry

Do not change other categories' certificate policy, API auth/storage semantics,
dependency versions, env/config or IIS code. Necessary imported project source is
read-only within broad approval; report any justified extra edit, no silent scope.

## Meaningful verification and report

Preserve existing assertions while intentionally changing old Down expectations
with the Unknown-vs-Down reason. Test real inspector with injected DNS/TLS/writer/
clock/observer/credentials, no socket or host. Include exact boundaries/microsecond
adjacency, impossible dates/oversized or non-string metadata, absent ssl object,
TLS EOF/verification/generic failures, admission vs operation timeout, duplicate
DNS rows, duration excluding queue/cleanup, writer cleanup/cancel/late real lease
revocation, privacy and service complete vs partial. New certificate derivation
must not consume an extra span/admit/network call. Roundtrip old/new saved report
with isolated storage: no rewrites/recomputed dates, ownership remains private.
Frontend helper tests must exercise the function used by rows, partial/missing/
duplicate sources, legacy explanation, fixed failures and unchanged non-gateway
selection. No source-string assertions, implementation-mirroring test boilerplate,
mocked implementation, new test dependencies or invented DOM/mount checks.

Run approved backend bounded slice, frontend npm test/lint/format:check/build;
capture exact counts/warnings/bundle sizes. Never raise bundle warnings limit.
Return a COMPLETE stdout report: choices/challenges, exact edited files including
existing-test changes, actual tests and warnings, remaining native/mounted/catalogue
policy/whole-product limits. Freeze production/tests/runner for Codex independent
review. If turn budget is near, report unfinished work through stdout rather than
run out without a result. A turn cap alone does not authorize provider fallback.
