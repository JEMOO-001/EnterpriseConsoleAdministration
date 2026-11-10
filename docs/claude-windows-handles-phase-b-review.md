# Codex design decision and Phase B assignment — 2026-10-21

Resume Claude session `00404b76-bd67-43dd-abba-360d2e5d95f4` for the single
Windows system-handle-count task. The human explicitly approved the remaining-work
source boundary. Original task manifest and all exclusions still apply. This is
Codex's controller brief, not product implementation.

Phase A is terminal and the design is accepted subject to these corrections.
Implement the reviewed design now, including code, meaningful tests, runner and
feature documentation; do not stop to ask for another progression approval.

## Decisions and challenges to resolve

1. Use only `psapi.dll!GetPerformanceInfo`, loaded lazily with the System32-only
   flag. No fallback. Native sampling remains forbidden in this run; only fakes.
2. Your prose says nine SIZE_T fields, but the published structure has **ten**:
   CommitTotal, CommitLimit, CommitPeak, PhysicalTotal, PhysicalAvailable,
   SystemCache, KernelTotal, KernelPaged, KernelNonpaged, PageSize. Ten is needed
   for x64 sizeof104, PageSize offset80, HandleCount88. Correct the design in the
   implementation/docs and test every relevant offset/type before trusting the
   field read. Include the 32-bit interpreter/layout mismatch case.
3. Accept an absent or explicitly null optional handle measurement as unreported
   for additive compatibility. Agent serialization must omit disabled None.
   Any present non-null object must meet the complete/unavailable closed states
   with strict unsigned-DWORD integer validation at all boundaries.
4. `DESIGN.md` feature paragraph is approved within the manifest. Also append a
   scoped execution report to `docs/ai-guidance/Security-Checks.md`, recording
   actual checks only and pending native/mounted acceptance. Do not edit unrelated
   historical reports or controller completion/continuation/roadmap records.
5. An absent/null count does not establish that the optional reader is disabled.
   UI must say the count was not reported, without claiming an established cause.
   A brief optional-configuration hint can say it may require reader enablement
   or an updated agent, without turning either possibility into evidence.
6. Explain that the Windows timestamp labels its containing agent sample, not an
   exact native call event timestamp. One count is a point observation, never a
   rate/window, capacity, per-process leak verdict, health or root cause.
7. A synchronous native call is not forcibly cancelled by the Console deadline.
   The deadline only bounds the Console wait; the existing agent read gate bounds
   concurrent readers. Do not claim that either limits native execution time.
8. Add strict malformed/state/privacy tests at the actual agent -> Console and
   saved/capture boundaries. Verify saved expiration, legacy records, current
   grants and in-flight sign-out, not just model round trips. Browser extra fields
   may be discarded by the allowlisted projection; do not document their refusal
   unless it actually refuses them.

## Implementation scope and proof

Use the paths listed in your Phase A final report and the original task manifest.
No new dependencies, route, worker, scheduler, migration, CSS/token system or
native enumeration. Preserve all staged earlier work. Existing test expectations
must not be weakened, skipped or silently deleted. Protected test_config.py is
excluded, including indirect source access. Fixed approved runner can run tests.

Use lean-ctx for commands and the fixed repository runner. Extend only the
bounded `host-handles` slice; then run
`python scripts/backend.py check --slice host-handles`, with the runner's scoped
format command if needed. Run frontend npm test, npm run lint,
npm run format:check, npm run build. Do not run the full backend suite or overlap
Codex verification. Keep the slice comprehensive for existing host/network/latency,
native composition, history, collectors and changed source formatting.

No real .env/credentials/runtime databases/logs/browser/session data, .runtime
reads, outside-project source, host/Portal/SQL Server sampling or connections,
service/security/settings changes, deployment, server/browser startup,
notifications, installation, staging or commits. No nested agents, tools,
external sessions or API-key/reset/credit fallback. Respect all earlier denials;
do not work around direct interpreter/inline Node/git commit/browser restrictions.

Return the exact changed paths, existing-test edits and reasons, numeric gate
results, implementation limits and a direct answer to each challenge above.
If you disagree with a constraint, explain the evidence before departing from it.
Codex will inspect all diffs and independently verify the frozen result.
