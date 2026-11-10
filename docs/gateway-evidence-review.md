# Gateway evidence review — 2026-10-22

## Implemented and locally verified; independent fallback review queued

Claude core implementation was interrupted by the actual session limit, so no
author gate report is claimed. Codex's authorized fallback reviewed all changed
production/tests/runner, preserved the original TLS/admission/observer/privacy
assertions while correcting old Down expectations, and finished the final delta:

- Healthy gateway summary also requires observed availability and no failure,
  alongside exactly one healthy required source; contradictory fields cannot
  make the row green. Legacy wording no longer claims Unknown when a separate
  TLS/expiry warning remains. The row explicitly scopes its badge to DNS/TLS/leaf.
- Real SessionStore lease as well as collector revocation is tested at the three
  relevant stages; a stalled wait_closed is bounded separately and cannot change
  successful TLS or inflate its measured duration.
- Measured main chunk500.22kB triggered the existing warning. A whole-page lazy
  experiment increased shared chunk merging and was reversed. Final narrow resource
  table boundary keeps routes/keys/auth/cache/Data Store children intact; main497.94kB,
  lazy InventoryResources2.80kB, no warning. App/InventoryLayout are unchanged.
- Feature/security docs now state exact behavior and pending native/mounted proof.

Final backend owned52496 TERMINAL0:573 passed/52.17s, Ruff/six-file format clear,
no warning. Earlier569/51.89s predates the added session/cleanup tests. Frontend278
passed/979.0335ms; final lint/format/types/build clear. No environment DNS/TCP/TLS,
Portal/host action or browser/server launch occurred. Native/mounted/full-product
acceptance and independent review of Codex's final fallback delta remain pending.
Queued minimal review manifest: claude-gateway-final-review.md, NEW read-only exact
Opus5.5 High only after05:20Africa/Cairo2026-10-22 (02:20UTC). No active job remains.
Local verification is not full independent acceptance. See gateway-evidence.md.

## Earlier design/implementation history (superseded above)

Prepared after accepted/staged IIS checkpoint. New Claude exact Opus5.5 High session
f43251c7-49ff-4dca-9f8b-be7166ba834c: read-only79103 hit31-turn cap with no report;
same-session closeout83723 TERMINAL0 returned complete source-grounded alternatives.
No product edits/gates/native calls during read-only fingerprint periods.

Codex accepted minimal facts + explicit derived certificate observation rather than
a new typed DTO/UI framework. Challenges directed in the concrete implementation
brief: strict actual calendar validation, no negative-expiry near-expiry claim,
healthy requires complete fixed evidence, required legacy interpretation note,
honest admission/operation/cleanup timing, source-based catalogue completeness and
configured-but-interrupted semantics. <7day remains degraded plus critical code,
not invented Down. TLS EOF/connect failures stay unknown. No user question needed
for these already authorized evidence policies.

Implementation is not yet accepted. Manifest and synthetic/frozen-source gates:
claude-gateway-evidence-implementation.md. Real gateway/certificate/mounted/full-
product acceptance remains pending. Existing certificate-catalogue inclusive30day/
missing7day policy is separately recorded remaining work, not silently changed.

Writer57457 TERMINALexit1 after51turns, actual provider session limit reset05:20
Africa/Cairo2026-10-22 (02:20UTC). No complete author/gate report; receive-only stdout
limit message is the evidence, not runtime artifacts. Partial source/tests/runner/UI
are saved. Codex takes the explicitly authorized ordinary-usage fallback now; no
Claude retry before reset, paid credits/API, account/model substitution or live calls.
Feature docs and final gates are unfinished. Existing source/test review has checked
native boundaries, strict dates, partial catalogue semantics and observer privacy.
