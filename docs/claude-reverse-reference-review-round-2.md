# Reverse-reference review round2 — two bounded frontend checks, FILE TOOLS ONLY

Resume SAME sessionc3f9a879-22c2-4638-9a7a-bb151c37e4b3 exact Opus5.5 High ordinary
signed-in first-party usage. Owned72965 TERMINAL0 returned a complete file-only
round1 report. Codex formatted and independently ran approved gates:363backend/
64.38s (owned53970 TERMINAL0),298frontend/941.0897ms, lint/format/types/build clear,
main495.15kB/lazy reverse16.88kB. These prove the prior frozen round1 tree, not
new changes. Full final review/independent source acceptance remains pending.

Use Read/Glob/Grep/Edit/Write only. NO shell, command, formatter, test, build,
browser, process, gate, artifact recovery, nested delegation or live/native call.
Codex owns approved command verification. All source/privacy/protected/credit and
no-commit restrictions persist; do not edit controller records or existing tests
outside the bounded cases. Keep the current architecture and existing behavior.

Minimal files: frontend/src/features/dependencies/reverse-references-controller.ts,
api/reverse-references.ts, the two reverse-reference test files, and task feature
docs for pending-proof wording only if needed. No backend change is requested.

1. lookup() snapshots bound.run_id/revision, but validates only report.run_id and
   the LOCAL status revision. It does NOT compare report.index.revision to the
   bound revision. A lookup reading a newer revision of the SAME run can therefore
   be shown against an older status snapshot. Require the returned report's index
   revision to match the clicked basis; otherwise withhold it and require fresh
   storage-only status before a new explicit lookup. Do not auto-repeat native reads.
   Keep the recovery UI accurate (it must offer Check status, not trap the user in
   repeated "Look up again" against a stale revision). Test same-run/different-
   revision response plus status reconciliation and a subsequent explicit success.
2. Your report noted parseFresh doesn't require fresh zero counts. Enforce the
   actual fresh run contract: revision0/walking, no blocked/finish/tie state,
   zero pages/sources/edges and appropriate start/update coherence. Do not accept a
   nonempty old index as a fresh Start/Rebuild result. Test malformed nonzero
   counts/edges/pages or tie state and valid actual fresh responses. No duplicated
   business rules; this is response coherence, not a new server policy.

Return COMPLETE concise owned stdout report, exact files/semantics and NO COMMANDS
RUN. Do not rerun gates or broaden to platform recovery/URL matching/new features.
