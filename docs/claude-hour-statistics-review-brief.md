# Scoped Claude review: selected-hour resource statistics

Status: awaiting human approval for this new source-transfer scope. Earlier
approved Oracle/logging/lifecycle and timeline reviews do not cover this backend
and the new resource-statistics implementation.

## Proposed transfer

Send only these 18 source, synthetic-test and guidance files to Anthropic through
the signed-in Claude Code account. Use the Claude Delegate skill with Sonnet 5.5,
requested Extra High effort, read-only tools and a frozen copy. No model/provider
substitution, paid API credentials, reset credits or unlisted dependencies.

1. `backend/app/monitoring/hour_statistics_models.py`
2. `backend/app/monitoring/hour_statistics.py`
3. `backend/app/monitoring/hour_statistics_storage.py`
4. `backend/app/monitoring/context.py`
5. `backend/app/monitoring/context_models.py`
6. `backend/app/monitoring/rollup_models.py`
7. `backend/app/monitoring/comparison_models.py`
8. `backend/tests/test_hour_statistics.py`
9. `backend/tests/test_hour_statistics_storage.py`
10. `backend/tests/test_hour_statistics_context_api.py`
11. `frontend/src/api/hour-statistics.ts`
12. `frontend/src/features/monitoring/HourServiceStatistics.tsx`
13. `frontend/src/features/monitoring/hour-evidence-rows.ts`
14. `frontend/src/features/monitoring/HourInvestigationResults.tsx`
15. `frontend/tests/hour-statistics.test.ts`
16. `docs/hour-service-statistics.md`
17. `docs/ai-guidance/Development-Instructions.md`
18. `docs/claude-hour-statistics-review-brief.md`

Exclude all .env files, real credentials, runtime databases/logs, browser/session
data, Git metadata and all unlisted source. Current endpoint/account values are
not review input. Synthetic fixture constants in the listed tests are artificial.

## Review task

Challenge the five fixed sum/max statistics for one completed selected UTC hour:
exact owner/source/report/resource isolation, current/final visibility and unit
matching, scalar-first 5×4096 UTF-8 payload bounds, strict header/payload/coverage/
numeric checks, clock/retention/session fences, cancellation cleanup, metadata
withholding and independently validated browser projection. Context must reuse
existing native reads, add no schema/native mutation/request, keep the existing
average admission and preserve partial/unknown evidence without a health/rate/
percentage/percentile/capacity/cause verdict. Native units/count semantics remain
those of the existing reader/rollups.

Read only the listed frozen files; do not inspect imported dependencies, project
or account storage, runtime data or outside paths. Report demonstrated material
issues with file/line/evidence and the smallest fix. Separate optional preferences
and assumptions that root must verify outside the scope. Codex will challenge
the findings in the same session and owns all edits, gates and integration.

Current proof: frontend 172 tests/lint/format/types/build and focused backend 323
tests/Ruff/formatting passed. Independent backend/frontend review confirmed the
coherence and native-slice label fixes; no remaining demonstrated issue in scope.
Full backend 3,660 tests/Ruff/formatting pass, with 13 environment skips and one
existing TestClient deprecation warning. No browser, actual PostgreSQL or live 11.4
approval is implied by synthetic/source checks. The scoped question has been
presented to the human; do not transfer source unless that approval arrives.
