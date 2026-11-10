# Reverse refresh B3 correction — same author, file tools only

Resume author c3f9a879-22c2-4638-9a7a-bb151c37e4b3, exact Opus5.5 High through
the signed-in first-party Claude Code account. Normal usage is available. File
read/search/edit/write tools ONLY: NO commands, tests, builds/formatters, commits,
live/native/browser/server/fixture work, runtime artifacts or nested transfers.
Codex owns fixed verification and controller records. One writer, preserve older
staged checkpoints.

Independent reviewer f19beefa-4f62-416e-ab3a-ca88269d109e, owned46276 TERMINAL0,
38 turns/file-only, closed B1/B2/retry/global retention corrections. B3 remains:
deterministic source-not-indexed404 and incomplete502 refresh refusals become
Outcome unknown because the controller recognizes only403/409/422. Codex inspected
the current sources and agreed with the counterexample.

Use OperationsError409 for REFERENCE_SOURCE_NOT_INDEXED and
REFERENCE_SOURCE_INCOMPLETE with their safe reasons. OperationsError is in
app.operations.policy. Consider mapping only NOT_VISIBLE caught inside the
refresher observation phase to a fixed409, before replace_source can run. Keep
TIMEOUT504 and lost/malformed/later-storage failures conservative. Do not broaden
the frontend safe-refusal list. No automatic repeat; saved status still required.

Update the affected API status assertions while retaining unchanged-index and
zero-Portal-read assertions. Add a meaningful refresh ConsoleReadError409 controller
regression: needsStatus true, uncertain false, reason retained, one refresh only
and controls locked until explicit saved-status reconciliation. Cover a hidden
source if mapped. Keep uncertain-error behavior. Add refreshed writes to retention
wording. Optionally extend the existing missing-gate actual-write test to
replace_source, without weakening prior assertions or adding mirror tests.

Minimal task manifest: backend/app/dependencies/reverse_refresh.py, reverse_store.py;
backend/app/operations/policy.py for existing error contract only;
backend/tests/test_reverse_references_api.py, test_reverse_references.py;
frontend/src/features/dependencies/reverse-references-controller.ts to inspect;
frontend/tests/reverse-references-controller.test.ts;
docs/reverse-references.md and reverse-reference-refresh-review.md for scoped
feature wording. Read relevant AGENTS/Development/Security guidance; inspect only
minimal existing synthetic helpers needed for a concrete question.
Never inspect protected backend/tests/test_config.py, real env/secrets/credentials,
runtime/customer/DB/log/browser/session/profile/auth data, ignored or outside-
workspace source. This is within the human-approved remaining-work source boundary.

Challenge the mapping if you can demonstrate a correctness issue; otherwise make
only this correction. Return COMPLETE owned stdout: files and exact behavior,
test changes and why old assertions changed, remaining concerns, NO COMMANDS RUN.
No report/plan artifacts or controller/continuation edits.
