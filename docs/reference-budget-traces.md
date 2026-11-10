# Reverse-reference observation budget traces

Implementer: Claude SAMEc3f9a879-22c2-4638-9a7a-bb151c37e4b3 authored the tests
(owned62464 TERMINAL0/10turns) and saved all five production edits before actual
session limit owned24804 TERMINAL1/16turns. Its complete final stdout contained
ONLY the limit: reset12:10pm Africa/Cairo2026-10-24 =09:10UTC. No completed
implementation report or artifacts were recovered. Codex inspected the complete
saved source/test diffs and owns fallback verification, the existing admission
test's intentional wire-assertion alignment, this feature record and closeout.
No silent model/account/provider/API-key/billing/credit/reset change.

## Bounded behavior and intentional reason-code change

Four own-expiry refusal paths now use JSON code REFERENCE_OBSERVATION_TIMEOUT:
item-ID lookup before target/candidate selection; index batch before a verified
search page; one-source refresh observation; URL check before saved-page selection.
They retain HTTP504 and exactly the existing fixed user messages. The operations
catalog maps only this closed reason to TIMEOUT. Native SharingError TIMEOUT still
maps to NETWORK; the native client, reported failures map and TRANSIENT set are
unchanged. A bare unrelated TimeoutError still becomes the safe unexpected failure,
not a false budget report.

Each branch still requires its retained deadline.expired() witness. Actual partial
lookup/batch/URL reports remain partial reports with their prior semantics, not
failed-budget refusals. No timer, request, gate, cursor, storage/index, retention,
owner/run/revision, session/final authority, CSRF, trace drain or commit behavior
changed. A cancelled native step stays CANCELLED with no HTTP status; a budget
expiring at traversal admission has zero native steps. Neither kind establishes
a completed HTTP exchange or health/cause of any native component.

This is an intentional JSON reason-code compatibility change for those four
refusals only. The Console frontend consumes status/detail, not that reason string,
so no frontend implementation change is needed. Native timeout code TIMEOUT is
retained. No automatic resend/action replay is introduced.

## Actual synthetic evidence and limitations

The test phase changed only the two existing API test files before production.
The persisted actor-owned failed trace is queried by operation and actor in the
isolated synthetic database; its real trace ID selects its actual ordered steps.
No fake trace rows or patched classifier are used.

- First check65c89d TERMINAL1 stopped at a formatting-only difference; NO behavioral
  red is attributed to it. Approved format changed one test wrapping only.
- Actual red owned12750 TERMINAL1:3failed/56passed/12.03s. Lookup, batch and refresh
  traces were NETWORK rather than TIMEOUT, before any new JSON-code assertion.
  Existing maxfail3 stopped before URL admission and the two new controls; no
  old-tree runtime claim for those later cases.
- After Claude saved production, intermediate owned87385 TERMINAL1:
  1failed/466passed/78.46s. All strengthened actual-route cases and new controls
  passed; one older direct admission test still expected the former wire code.
  Codex aligned only those two expected reason tuples in test_reverse_references.py;
  every504/zero-native/private-read/commit assertion stays exact. This is the same
  intentional contract change, not removal of a failing safety expectation.
- FINAL fixed reverse runner owned4862 TERMINAL0:467passed/82.52s/Ruff23-file
  format/lint clear. Actual URL zero-step gate refusal and three cancelled-native
  refusal paths have TIMEOUT operation class/new reason/504. Genuine httpx.ReadTimeout
  preserves codeTIMEOUT/NETWORK step+operation; unrelated raw500CONSOLE_INTERNAL
  withholds private text and every whole saved run stays unchanged. All older
  partial/cursor/commit/authority assertions remain. Codex reviewed the full exact
  five-file production and three-test delta, including old assertions. No settled
  frontend or separate content/alerts slice was rerun.

Production EDIT manifest: dependencies/reverse_lookup.py/reverse_index.py/
reverse_refresh.py/reverse_url.py and operations/catalog.py one mapping.
Synthetic tests: test_reverse_references_api.py/test_reverse_url.py, plus the
concrete existing test_reverse_references.py wire assertion exposed by the fixed
runner. No runner/schema/frontend/native action change. Protected test_config.py
SOURCE and real env/secrets/runtime/customer/DB/log/browser/session/profile/auth
data, ignored/outside/unrelated source were excluded. Fixed runner internally uses
synthetic peers and isolated temporary storage; no live/native/browser/server/
fixture launch or artifact recovery.

Frontend336/1852.0103ms/quality/types/build main497.04kB/reverse28.12kB/Alerts11.35kB
is retained unchanged, no settled rerun. Earlier465reverse/298content/142alerts and
all accepted checkpoints are preserved; overlapping slices are never summed.
After local proof, SAMEf19 and SAME08 exactOpus5.5High READ-ONLY must review this
ONE combined new delta after ACTUAL09:10UTC ordinary availability/no writer.
No early retry, source-only approval reuse or native/mounted/consolidated/product/
deployment acceptance. N7/N8, alerts recovery/capacity and broader6–13 remain.
