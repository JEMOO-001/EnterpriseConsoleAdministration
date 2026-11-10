# Scoped Claude review: selected-hour evidence timeline

Status: HUMAN APPROVED on 2026-10-18: "Approve this scoped Claude review".
The approval covers only the 12 files below and this read-only review/debate;
it does not authorize a new product checkpoint or broader source exploration.
Earlier Oracle, logging and lifecycle-mapping approvals remain separate.

Completed on 2026-10-18: frozen 12-file review and same-session challenge on the
requested Sonnet 5.5/xhigh read-only profile. No demonstrated blocker; accepted
display/semantic fixes were implemented and reviewed by Codex afterward. Final
frontend 164 tests/lint/format/types/build passed. [Review, decisions and limits](hour-timeline-review.md).

## Proposed transfer

Send only the following 12 repository files to Anthropic through the signed-in
Claude Code account. Use the Claude Delegate skill, Sonnet 5.5, requested Extra High
effort, read-only review. No substitution, paid API credentials or reset credits.

1. `frontend/src/features/monitoring/hour-timeline.ts`
2. `frontend/src/features/monitoring/HourTimelineChart.tsx`
3. `frontend/src/features/monitoring/HourEvidenceTimeline.tsx`
4. `frontend/src/features/monitoring/HourInvestigationResults.tsx`
5. `frontend/src/features/monitoring/HourEvidencePointRow.tsx`
6. `frontend/src/features/monitoring/hour-evidence-rows.ts`
7. `frontend/src/features/monitoring/useHourInvestigation.ts`
8. `frontend/src/styles/monitoring.css`
9. `frontend/tests/hour-timeline.test.ts`
10. `docs/hour-investigation-timeline.md`
11. `docs/ai-guidance/Development-Instructions.md`
12. `docs/claude-hour-timeline-review-brief.md`

Exclude all .env files, credentials, runtime databases/logs, browser/session data,
Git metadata, unlisted source and dependencies. A frozen copy will be reviewed;
it is not authorization to explore the project or unrelated local files.

## Review task

Challenge this frontend-only implementation: existing validated HourEvidenceRows
feed 12 half-open five-minute slots per enabled lane. The native hourly average is
a separate whole-hour value. Source/clock relationships, period coverage and cause
remain unknown. Logs belong to the Server/time context, not a verified service.
Metric markers use Console capture time while native sampled_at stays separate.
Audit stages are recorded request/observation evidence, not proof of applied edits.
Filters and 25-record inspection pages are local; no new requests, writes or storage.

Inspect exact boundary behavior, stable original ordering, filters/reset/paging,
keyboard/accessibility semantics, scope/gap visibility and React composition.
Suggest alternatives only for demonstrated problems. Separate blockers from
optional polish and cite supplied files/lines. Do not infer unreviewed transport,
mounted UI, browser, PostgreSQL or live 11.4 acceptance. Do not run tools beyond
the approved read-only snapshot. Return findings for Codex to challenge and verify.

Initial full frontend proof: 162 tests passed, zero-warning lint, formatting,
TypeScript and production build passed. Browser/mounted checks remain pending
under the recorded restriction. Backend/native sources are unchanged.
