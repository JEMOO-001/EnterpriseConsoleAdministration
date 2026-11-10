# Federation implementation review: distinct-site isolation proof and precise scope

Resume SAME sessionf67d9746-3e2a-41d4-af9f-f2052825c8a1, exact Opus5.5 High.
Phase B85876 TERMINALexit0. Author348 backend/36.29s (13-file format, Ruff, no
warnings),235 frontend/727.1ms plus quality gates/main492.49kB pass. Codex inspected
the full new275-line module, three-pass federation integration, registry/models/
collector/service, all500 lines of new tests,33 additive target cases, old-test/
fixture/runner deltas, UI and feature guidance. No generic target/trust assertion
changed; only the approved13→14 request fixture/count. Independent checks pending.
Broad source approval/exclusions persist; no human progression/source gate. Claude
authors corrections/tests/docs; Codex reviews and verifies only.

The production identity/admission/limit code has no identified blocker. The remaining
required proof gap is narrowly scoped; don't add generic fixtures or padding.

## 1. Two registrations of one configured site don't prove distinct-site isolation

Your explicit report correctly acknowledges two_registrations() points both IDs at
the SAME InventoryTarget and public/admin bases. That is suitable for the timeout/
request sequencing tests and may remain. It cannot catch an erroneous use of the
first configured site when admitting the second site's adminUrl or dispatching its
enrichment. This is material to the new configuration-derived association rule.

Add a compact actual-route integration test (a small two-case parametrization is
appropriate) with TWO distinct configured targets/aliases/public bases/admin roots,
two current registrations and separate expected native responses. Prefer existing
FakePortal overrides/minimal local handlers; no new general fake-Portal framework.

Prove:
- Both eligible IDs get only the fixed Portal GET; each result retains its OWN
  configured target and registered ID.
- One scoped refusal versus the other's properly associated reported failure
  remain independent, with unknown validation health and independent readiness.
- Critically, a response naming registration B but carrying A's valid admin site
  withholds B's status as VALIDATION_ADDRESS. It must not match just any configured
  site. Keep A's evidence and B's otherwise permitted independent enrichment.
- Actual Server reads stay under EACH original configured public/admin root;
  exchanged Server credentials belong to their respective target, never the Portal
  credential or a peer site's credential. No response-derived native destination,
  aggregate fallback or retry. Keep private sentinels/tokens out of returned/stored
  evidence as meaningful for this case.

No production change should be necessary if the inspected code is correct. Report
any actual failure rather than forcing a test expectation to match a broken scope.
Keep all existing cases/fixture defaults and outcome assertions. No tests merely
mirroring a formatter, source strings or the tiny UI-presence filter.

## 2. Tighten two bounded-scope explanations, with no behavioral redesign

In federation_validation.py _summarize, state counts are derived from self._rows
(retained rows), while eligible includes all candidates. The resource-bound test
retains one of two eligible rows before any read. Make that distinction explicit
in the fixed message/doc wording: not-started/unresolved counts refer to retained
rows, and omitted eligible rows are not silently counted as inspected. You may add
the known eligible-minus-retained count if it improves clarity; no raw omitted
identity/name or invented unknown outcome. Existing limit/complete semantics stay.
Prefer exact known constant membership over parsing an English prefix for the
private not-started state count if touching that line; no new state framework.

The comment at VALIDATION_SECONDS currently says the subdeadline means validation
"cannot consume all Server enrichment"; earlier work/outer cancellation can still
exhaust the remaining budget. Say it limits validation's allotted pass and leaves
only a chance for enrichment. Collector's comment "no Portal mutation" should be
"no Portal configuration change requested" while acknowledging Portal-side work.
Do not claim stopping the Console wait kills remote validation. Correct the
"Stopping to wait" typo in the feature doc to "Stopping waiting".

Update docs/federation-validation.md and ONLY the appended federation section of
Security-Checks with the exact distinct-target proof and scope wording, preserving
all real/native/mounted/full-product pending requirements. If inventory-increment
author numbers are updated, keep them explicitly author proof; independent remains
pending. No controller/continuation/status/roadmap/checkpoint edits.

## Gates and scope

Allowed rework: new test_inventory_federation_validation.py and narrow existing
synthetic helper ONLY if necessary for two distinct targets (justify exact path);
federation_validation.py scope labels/count explanation/constants membership and
comment only, collector.py comment only; listed feature docs. No target-trust or
native-admission relaxation, unrelated old-test/fixture/runner rewrite or new deps.

Through lean-ctx CLI run python scripts/backend.py check --slice inventory;
frontend npm test, npm run lint, npm run format:check, npm run build; whitespace.
Freeze all affected code/tests/runner after passing gates for Codex independent
verification. Return exact changed paths/any existing-test effects, the meaningful
new proof and disputed findings, actual counts/timings/warnings directly via stdout.
No full backend or overlapping checks.

No .runtime artifact read/denial workaround; no real.env/secrets/credentials/license/
customer/runtime/database/log/browser/session/profile/auth/ignored/outside-workspace
data or test_config.py. No nested agent/CLI, stage/commit, actual Portal/Server/SQL/
registry/host connection or mutation, deployment/host/security/service change,
browser/server/fixture start, notification or API-key/paid/reset/credit/model fallback.
