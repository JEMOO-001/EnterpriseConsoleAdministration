# Ordinary alert response projection

Implemented and self-reviewed by CODEX directly, 2026-10-24. The human requires
English communication and prohibits launching/resuming Claude.

## Behavior

The ordinary alert API projects successful JSON into bounded allowlisted values
before returning it to controllers: both fixed policy heads, evidence and up to
three observations, evaluations, explicit recent/archive history pages, evaluation
previews and receipts. Extra nested fields are discarded. Invalid identifiers,
enum values, counts, UTC calendar timestamps, active references, inbox/suppression
combinations and incoherent applied results are refused with a fixed safe error.

Current status requires retained/archive counts and maintenance state. It does
not guess retained counts from monotonic revisions after an archive. A head
revision may exceed the last evaluation revision. Evidence remains partial or
unknown; the projection does not recompute health decisions from samples.
Older optional notification/maintenance-revision/history-view/observation fields
retain their explicit defaults. Null booleans do not silently become false.

History binds the requested view and next20 offset, caps20 events and refuses
duplicate IDs. Applied receipts bind policy, next revision, evidence anchor,
proposed outcome, suppression and an exact two-minute half-open lifetime.
Microseconds are retained at that boundary, including equivalent UTC offsets.

Existing same-account verification, CSRF, abort checks, consent, lost-reply locks
and controller binding remain. Refusal never retries a POST or infers noncommit.
No backend, endpoint/schema, runner, dependency, CSS, native call or external
delivery behavior changed. This is response validation, not new collection.

## Minimal manifest

Production: frontend/src/api/alert-evaluation-contract.ts (new) and
frontend/src/api/alerts.ts.
Synthetic tests: frontend/tests/alert-evaluation-contract.test.ts (new) and
frontend/tests/alerts.test.ts.
Guidance/evidence: backend alert models/service, shared alert values, archive and
maintenance validators, development/security guidance and the specification alert
section. Protected test_config.py source was not inspected. Companion controller,
roadmap, status, security and continuation records describe this checkpoint.

## Verification and limits

Initial fixed suite4c98b9 TERMINAL1:379tests/378pass/1fail/1856.7965ms. Adding
actual-wire zero counts to the common fixture caused an older revision-fallback
capacity test to use the explicit zero. That test now explicitly omits the
optional retained count; capped fixtures explicitly use100/101. Every old
assertion is retained. This was a fixture mismatch, not an old-tree production
red. No claim that the new feature was run against the old implementation.

FINAL bf05ca TERMINAL0:379frontend/1789.0093ms. Seven added tests cover nested
allowlist privacy, malformed policy/evidence/evaluation/history, archive revision
separation, receipt microseconds and real API refusal across all five ordinary
routes without retry.
Lint90c92a, format5bd4a7 and types/build4bfb84 TERMINAL0; main497.04kB,
lazyAlerts63.21kB, reverse28.12kB, no warning. Build preceded the last fixture-only
changes; production remained unchanged. Formatter05979b/final39c655 exited0.

Full changed/new production and test source plus complete old-test diffs were
self-reviewed. Backend unchanged; prior195incidents/104.58s and467reverse/82.52s
are retained without settled reruns. Overlapping slices are never summed.
Node does not mount React or prove focus/keyboard/visual/StrictMode behavior.
Independent review, mounted/native execution, consolidated verification and full
product/deployment acceptance remain pending. No independent reviewer was started.

At15:47UTC automatic approval review could not finish the documentation edits
because ordinary usage was exhausted; none of those edits executed. The reported
reset was20:02Cairo. After17:11UTC the normal window was available again and the
same file tools/paths resumed; no credit purchase, reset or access-path workaround.

Step9 remains partial. Durable unresolved-reference recovery/picker, additional
rules/sources, dependency-aware deduplication, scheduling, synthetic notification
adapters, N7/N8 and the wider roadmap remain unfinished.
