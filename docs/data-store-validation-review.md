# Governed Data Store validation: controller design review

Status2026-10-21: implementation saved but UNVERIFIED. Initial implementation51304
ended TERMINALexit1/error_max_turns91 with NO final report; no author gate success
or independent acceptance is claimed. Source findings below need same-session
correction/finish under claude-datastore-validation-review-round-1.md. Historical
design sequence: initial read-only54838 ended at31turns;
same-session closeout3133 TERMINALexit0 returned complete report. Session
786bac44-25b6-4398-8294-41c952802e31, requested exact Opus5.5 High, signed-in first-party
Claude Code. Git-visible unstaged/untracked checks stayed clear; no runtime artifact
or unavailable readOnlyViolation/actual-model metadata claim.

Accepted direction: cohesive validate-all and configured-selector machine validation,
default-disabled explicit operator workflow, fresh authority, private durable intent/
audit/status, no retries/hidden inventory POSTs or logging-recovery dependency.

Codex independently inspected current inventory Data Store/gateway/machine/client/
registry/run/source resolution, action routes/authority/writer/private identity,
session/CSRF/operation and schema boundaries, current full specification/status and
public Esri Windows11.4 and Server API pages. The report contains material gaps:

- Native id/path mismatch and unjustified machine enumeration/type conclusions.
- Documented status-less tile-cache and nodes-only spatiotemporal responses, omitted
  graph/object Windows paths, machine/store/cluster evidence conflation risks.
- Physical exclusion identity changes on re-registration; ambiguous digest concatenation.
- Intent timestamp versus actual dispatch, stale claim/clock rewind truth and release
  policy, late signout withholding means no response remains for projection.
- Generic timeout override, missing schema/audit fields and exact finite retention;
  test must preserve existing federation GETs, feature docs stay Claude-owned only.

Revised read-only assignment: claude-datastore-validation-design-review.md. No product
change or independent gate before resolving it and an internal Phase B decision.
Every prior source/live-action/tool denial persists. No human per-step/source gate
within the approved remaining-work boundary.

Primary pages checked:
- https://developers.arcgis.com/rest/enterprise-administration/server/validateallitems/
- https://developers.arcgis.com/rest/enterprise-administration/server/validatedatastore/
- https://developers.arcgis.com/rest/enterprise-administration/server/finddataitems/
- https://developers.arcgis.com/rest/enterprise-administration/server/dataitem/
- https://enterprise.arcgis.com/en/portal/11.4/administer/windows/data-store-function-reference.htm

These establish documented contracts only, not target/native acceptance. Monitoring/
performance remain partial,8–13 and consolidated/native/mounted proof unfinished.

Revised read-only79052 TERMINALexit0, complete report through owned stdout, same
session/requested Opus5.5 High. No Git-visible source changes. It resolves path/ID,
canonical digests, irreversible stale-claim fencing, separate intent/send/response
states and receipt-based uncertainty. Claude also correctly challenged that a15s
send lifetime in post-response confirmation would discard slow60s responses; Codex
accepts separate authority_current and final send_fence without weakening session checks.

Internal Phase B: claude-datastore-validation-phase-b.md. BOTH operations accepted
with all five Windows11.4 configured kind/root mappings, declared-kind honesty and
no invented root-type checks. Explicit native shape/case/association policy resolves
freeze placeholders. Shared configured admin aliases must collide rather than
invalidating existing configuration; claims/uncertainty/schema/UI/gates stay narrow.
The checked .env.example optional-controls section contains placeholders only.
This is an internal implementation decision, not feature completion or native proof.

Implementation51304 is TERMINAL at the internal turn cap, requested exact Opus5.5 High;
no independent gates during author work. Codex has read the initial model/projection/
store/authority/dispatch/service/API/migration and current config/client/composition
diffs as preliminary review, not final acceptance. All source must be rechecked
after author freeze, including every existing-test delta. Source can still change.
No runtime artifact was read and no live native action occurred.

Preliminary points to verify against FINAL source before requesting any rework:
- ASCII configured selectors versus unrestricted Unicode casefold in native-name
  association; recognized unavailable-list contradictions currently handled only
  for tile-cache declarations.
- Response observation timestamp currently assigned during settlement SQL; preview
  checked_at is silently clamped on reversal. Preserve actual observation provenance
  and explicit clock uncertainty rather than inventing times.
- claim confirmation currently precedes several SQL awaits without a final guard
  before CAS/commit; claim monotonic time is stamped after commit; record_intent
  checks monotonic expiry before waiting for the transaction/gate, not again after.
- Stored facts invariants must bind the native carrier/fields to operation AND kind,
  not just validate-all versus machine; a corrupt nodes/cluster payload must not be
  admitted as a relational machine result.
- Dispatch catches BaseException but currently propagates only cancellation/ended
  session; process-control exceptions must not be swallowed as an ordinary outcome.
These are source-review candidates on incomplete code, not claimed reproduced final
failures. Ask Claude for meaningful failing regressions/corrections only if they
remain after the complete report and final-source inspection. Codex writes no tests
or product fixes. No change to acceptance of the earlier federation checkpoint.

Frontend source review additionally found scope dropdown changes retain earlier
preview/checkbox consent; old records are relabelled through current options;
whole-string identifier checks allow final newline/coercion; response time checks
lose microsecond/calendar truth; context hydration can be aborted by saved-URL
changes and leave no refresh; arbitrary JSON error detail can become visible.
These have been scoped for author verification, meaningful regression and correction,
not asserted as independently reproduced test failures. Existing real-route tests
cover both fixed POSTs, original session/grant/witness drift, owner privacy, native
failure/late signout and no inventory POST; these protections must be preserved.

Correction during review: the suspected JavaScript final-newline `$` defect was
incorrect. ECMAScript's non-multiline end assertion requires the actual input end;
the current author's rebuttal/comment is valid. Codex checked the primary runtime
semantics at https://tc39.es/ecma262/multipage/text-processing.html#sec-compileassertion.
Do not require a redundant regex rewrite or claim this suspicion as a fixed bug.
Explicit string guards remain necessary to prevent RegExp coercion; strict calendar/
microsecond ordering is a separate valid finding. No independent Data Store gate
has run yet. Author46198 later terminated successfully; see the current state below.

Round146198 TERMINALexit0: author523 backend/68.88s,251 frontend/~648ms and quality
gates except521.99kB main warning. Controller max-output truncated the report middle;
no runtime recovery attempted. Source review found remaining pre-commit authority/
monotonic guards, a confirm-call-count test, options/preview race, generic read-retry
trace hint and eager bundle growth. Narrow round2 assignment was dispatched SAME
session owned6088. It ended TERMINALexit1 at the signed-in session limit, reporting
reset12am Africa/Cairo; NO completed rework or new gate report.

Saved partial source now has final claim/intent guards and deterministic actual-SQL-
UPDATE callback regressions; traces/catalog now select a fixed no-repeat saved-status
hint for the two native POST templates. These remain unverified. Frontend load still
does not invalidate a pending old preview; App still imports its panel eagerly.
No current independent gate or acceptance; old523/251 predates this partial rework.

Additional transport finding: main.py constructs the shared AsyncClient with
configuration.probe_timeout_seconds(default8, bounded1–30). InventoryClient._transfer
adds asyncio60s for the two POSTs but stream() receives no request-local timeout,
so real HTTPX still inherits that shorter probe timeout. Synthetic MockTransport
does not enforce it, so current timing tests do not prove native60s allowance.
Resume brief requires a fixed per-request60s override for ONLY those two POSTs,
preserved ordinary transport defaults/12s async bound and request-extension proof.
Generic timeout and intent UI text also must not invent elapsed time or dispatch.

Checkpoint is saved at the account limit; no Claude retry before its reported local
midnight reset, no billing/model fallback or direct Codex implementation. Scheduler
remains ACTIVE. Same-session resume-after-limit brief lists every unfinished correction,
proof and source boundary. Native/mounted/full-product acceptance remain pending.
