# Scoped Claude review: explicit feature-service lifecycle mapping

Status: explicitly approved by the human's scoped reply in this chat. The read-only
review and same-session debate completed against the seven frozen copies prepared
before the later cohort work. Final triage found no demonstrated blocker, with
optional wording/coverage suggestions and explicit unreviewed dependencies.
See [checkpoint review](observed-query-review.md). Do not refresh the copies with
newer source or broaden the transfer.
Earlier Oracle/logging approvals were separate; only this approved mapping scope
is included here. Continue independent local verification meanwhile.

Requested reviewer: the signed-in Claude Code account, Sonnet5.5, Extra High effort,
read-only review through the documented Claude Delegate workflow. Do not substitute
models, use paid APIs/reset credits, change account settings or send notifications.

Only these seven files may be copied and sent for this review:

1. `backend/app/performance/service_probe_config.py`
2. `backend/app/performance/service_lifecycle.py`
3. `backend/app/performance/service_lifecycle_models.py`
4. `backend/tests/test_service_lifecycle_mapping.py`
5. `docs/service-lifecycle-mapping.md`
6. `docs/ai-guidance/Development-Instructions.md`
7. This brief, `docs/claude-service-lifecycle-review-brief.md`.

Exclude all .env files, real credentials, runtime databases/logs, browser/session
data, Git metadata, unrelated source and dependencies imported by the listed files.
Use isolated copies, not the complete repository. No edits or test execution are
requested. If a dependency is needed to judge a claim, mark it unreviewed rather
than opening additional source. This is a narrow mapping review, not a whole-system
authentication/security verdict.

Problem: a public FeatureServer URL does not determine its administrative service
type. The implemented option explicitly declares the same named MapServer and
requires one enabled FeatureServer extension before and after the lifecycle read.
MapServer defaults and ordinary feature-query destinations remain unchanged.
Only documented Boolean true or exact string "true" admits the extension; malformed,
disabled, duplicate, missing or over-limit metadata refuses the result. Unmapped
feature probes make no native request. Current configuration/session/registration
fences remain on the lifecycle read. Coverage and physical continuity stay unknown.

Evidence: root focused58650 passed767 tests/66.06s/Ruff27-file format; frontend148
tests/lint/format/types/build passed. Independent local production review is clear.
The earlier full3436 proof predates this mapping extension. No live compatibility,
mounted browser or new PostgreSQL proof is claimed.

Review the explicit destination/extension contract, copied-model revalidation,
pre/post checks and tests. Give concrete findings with locations and compare two
reasonable alternatives, including their authority and compatibility limits. State
whether the supplied evidence supports the chosen approach. Codex will challenge
assumptions, review any findings and run local regressions before accepting changes.
