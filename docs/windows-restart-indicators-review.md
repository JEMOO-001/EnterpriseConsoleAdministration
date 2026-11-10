# Selected Windows restart indicators: controller review

Status2026-10-21: local implementation, source/test review, independent bounded
verification and feature/security documentation closeout are accepted.
This is not a completed Console or real Windows acceptance.

## Authorship and authorization

The human explicitly resumed after the saved pause checkpoint. The remaining-work
source boundary is approved; task manifests and all exclusions persist. Claude
authors production/tests/runner/feature docs, Codex guides/challenges/reviews and
independently verifies. Exact Opus5.5 High was requested in session
620bd830-4190-4db8-b69b-eaaa905e2368; Claude2.1.291 first-party claude.ai login was
verified before resume. No API-key/paid/reset/credit/model fallback was requested.

Phase A35349 completed with readOnlyViolation false. Interrupted Phase B69694 was
not treated as implementation proof. Resumed81964 completed exit0 with a complete
report returned directly by the execution tool. Round1 owned29929 is TERMINALexit0;
its complete closing report was returned through the owned process output.

Automatic approval review rejected a new execution-log read under .runtime. Codex
did not retry it, move/forward the file, inspect it through another tool or change
allowlists. Review uses authorized returned process output and project source/Git
checks. Actual-model init metadata for these resumed runs is not independently
claimed beyond the explicit model/effort invocation and verified account.

## Source, native semantics and privacy review

Codex inspected all new native/reader modules, DTOs, Windows composition, Console
parsing/status/note integration, retained projection, frontend parsing/components,
runner and both new backend tests plus the new frontend tests. All prior assertions
remain; the two existing test changes add default-False synthetic fixture/helper
arguments only. No protected test source or real environment data was read.

The selected method requests only three fixed local64-bit-view presences, with
minimal query access, lazy System32 loading, fixed-width signatures and correct
sign-extended HKLM. Value-query outputs are allNULL; no contents/type/size buffer.
Closed outcomes and per-check unknowns preserve other native evidence. Fixed count/
order/reasons/completeness are revalidated, and None remains unreported. Existing
authority, freshness, private retention and clock carrier guards are preserved.
No route, schema migration, dependency, worker or scheduler is added.

The API/privacy/call-budget design was checked against primary Microsoft references
in the Phase B decision. It does not establish restart need, beneficial action,
urgency, health, full restart coverage or cause. Calls are sequential, not atomic;
the containing sample time is not a per-call time. Native latency/ACL/view/link
behavior on deployment Windows remains unverified. No live registry was touched.

## Review round1

- Two held-request finally blocks release/cancel then await an unbounded gather.
  Arrival/response timeouts do not bound cleanup; require bounded settlement and
  accurate proof wording while preserving real route/signout/no-leak assertions.
- Retained capture UI collapses distinct named checks/reasons to identical counts.
  Make the same historical capture's fixed indicator evidence inspectable without
  a current/native request, new package, CSS or fabricated IDs.
- Source count is81 agent cases +43 Console cases =124, explaining811+124=935;
  the initial closing source estimate80 was off by one. Do not pad tests.

See claude-windows-restart-indicators-review-round-1.md. Codex inspected all rework.
The two finalizers use cancellation and asyncio.wait with a three-second bound,
retrieve a finished task's exception, preserve caller cancellation and assert an
unsettled result only after the original body succeeds. An arbitrary task ignoring
cancellation is not killed; event-loop shutdown can still wait for it. The shared
list renders each historical capture's own three fixed names/states/reasons in a
semantic details disclosure. The added frontend contract test distinguishes equal
summary counts with different named evidence and sample times. Existing-test edits
remain additive opt-in helpers only. Source/test review is accepted and ALL affected
source/tests are FROZEN for independent gates.

## Proof and pending acceptance

Initial author proof:935 backend tests/92.70s, one existing Starlette TestClient/
httpx warning, Ruff/13-file formatting clear. Frontend234 tests (7 new), lint/format/
TypeScript/build pass; main491.06kB, history96.04kB. Round1 author proof:935 backend/
95.83s, the same one existing warning, Ruff/13-file format clear;235 frontend tests
(8 new restart tests), zero-warning lint, formatting, types/build pass;
main491.19kB, history96.04kB.

Independent Codex proof: owned46266 TERMINALexit0,935 backend tests/95.95s with
one existing Starlette TestClient/httpx warning; Ruff and13-file format clear.
Frontend235 tests/673.261ms,0 failed/skipped/cancelled, zero-warning lint, Prettier,
TypeScript and build pass; main491.19kB, history96.04kB. Unstaged whitespace clear.
No full consolidated product verification ran for this increment. The same Claude
session completed docs-only closeout as owned6822 TERMINALexit0; brief:
claude-windows-restart-indicators-doc-closeout.md. No source/test/runner edit or
further gate was requested. Review requires exact support/view, presence and
output-privacy wording and the real independent results. Codex inspected the final
two documentation sections and accepted all corrections. No production/test/runner
change or gate rerun was made during closeout. The original staged work is preserved;
the explicit restart checkpoint is saved/staged without attempting a commit.

Real native API/service-identity ACL/OS-version/latency/link behavior, mounted
browser/keyboard/responsive proof and final full-product verification remain
pending. Thresholds, alerts and other restart sources are not implemented here.
Monitoring/performance remain partial; roadmap8–13 remains unfinished.
