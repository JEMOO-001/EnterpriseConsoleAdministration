# Scoped Claude review: private saved query-capture browser

Status: the human chose **Use local review only** on 2026-10-19. No transfer
is authorized or was made for this checkpoint. This proposed scope is retained
only as a record and must not be dispatched without a later explicit approval.
The unconsumed statistics review and earlier Oracle/logging/lifecycle/timeline
approvals do not authorize these new files.

## Exact proposed transfer

Send only the following 18 source, synthetic-test and guidance files to Anthropic
through the signed-in Claude Code account, using Claude Delegate with Sonnet 5.5
and requested Extra High effort. Use a frozen copy and read-only tools, with no
model/provider substitution, paid API credentials, reset credits or unlisted reads.

1. `backend/app/performance/cohort_history_models.py`
2. `backend/app/performance/cohort_history_storage.py`
3. `backend/app/performance/cohort_storage.py`
4. `backend/app/api/cohort_probes.py`
5. `backend/tests/test_cohort_history.py`
6. `backend/tests/test_cohort_history_storage.py`
7. `backend/tests/test_cohort_history_api.py`
8. `frontend/src/api/cohort-history.ts`
9. `frontend/src/api/cohort-probes.ts`
10. `frontend/src/features/performance/useCohortHistory.ts`
11. `frontend/src/features/performance/CohortHistoryPanel.tsx`
12. `frontend/src/features/performance/CohortHistoryList.tsx`
13. `frontend/src/features/performance/CohortSavedReport.tsx`
14. `frontend/src/features/performance/PerformancePage.tsx`
15. `frontend/tests/cohort-history.test.ts`
16. `docs/query-capture-history.md`
17. `docs/ai-guidance/Development-Instructions.md`
18. `docs/claude-query-history-review-brief.md`

Exclude all .env files, real credentials, runtime configuration/databases/logs,
browser/session data, Git metadata and all unlisted files. Synthetic test constants
are artificial. Do not follow imports or inspect project/account storage outside
the listed frozen files. The normal account configuration still loads through the
delegation skill; its read-only tool policy is not an operating-system sandbox.

## Concrete review task

Challenge the scalar-only saved capture index and browser. Verify both JOIN owner
triples, fixed operation/version, actual UTF-8 string bounds before Python, LIMIT201
and 200-row projection, malformed/duplicate withholding, exact half-open UTC
reservation selection, min(configured retention,30), clocks/session/deadline and
owned cancellation cleanup. An operation status must not imply a successful query,
duration or eligible baseline. Historical/reused aliases must not establish current
physical/resource association, access, health, coverage or cause.

Challenge the automatic private SQL index read, local filters/25-row pages and one
explicit saved GET. No native/run call, per-row baseline expansion, polling or retry
may be introduced. Independently verify browser identity/UTC/order/count/unknown
projection, shared performance-cache purge, stale result hiding, exact reservation-
start binding in selection/cache identity and explicit saved reopening. Missing
query payload stays unknown and cannot be fabricated to reuse a results component.

Root has locally inspected imported contracts and current wiring. Existing single-
trace reopening validates bounded payload/trace consistency and computes its
bounded comparison. The existing browser projector checks saved report identity,
query/cohort/baseline coherence and allowlists rendered fields. The existing shared
session layer dispatches expiry only for active responses; the performance cache
family is cancelled/removed during account changes. These dependencies are not
additional transfer scope. Identify any assumption requiring local follow-up.

Report demonstrated material findings with file/line/evidence and the smallest fix.
Separate optional preferences. Propose alternatives and challenge the design;
Codex will debate the findings in the same session, own edits and run actual gates.
Do not edit, run a shell, spawn agents or commit.

## Current verification

Frontend 181 tests, zero-warning lint, formatting, TypeScript and production build
pass. The first focused backend run passed 244 tests and found one duplicate-insert
fixture testing the raw error outside the storage wrapper; the fixture is corrected
to isolate the real uniqueness violation in a savepoint. The fresh focused rerun
passes all 245 tests with Ruff/seven-file formatting clear. Full backend 3,748 tests
pass with 13 environment skips and one existing TestClient deprecation warning;
Ruff/367-file formatting clear. This record does not authorize a transfer.
Independent backend source review found
no demonstrated issue. Independent frontend review found a missing reservation-start
cache binding; the actual selection and cache key are now corrected and rereviewed.
Mounted UI, actual PostgreSQL and native Enterprise acceptance remain unverified.
Do not treat this checkpoint as a complete product or automatic native query.
