# Codex decision and Phase B: selected Windows restart indicators

Resume SAME Claude session620bd830-4190-4db8-b69b-eaaa905e2368, exact
claude-opus-5-5 High. Read-only35349 is TERMINALexit0, readOnlyViolation false.
The remaining-work boundary is already approved; no human progression/source
question applies. Claude implements all production/tests/runner/feature docs;
Codex guides, challenges, reviews, independently verifies and owns controller records.

## Decision and refinements

Implement Option2: the two fixed HKLM64 key-presence checks and the fixed delayed-
operation value-existence check, with no value payload/type/size returned or
materialized. Codex checked these current primary references:
https://learn.microsoft.com/en-us/windows/win32/api/winreg/nf-winreg-regqueryvalueexw
lpReserved must be NULL; lpType and lpData may be NULL; lpcbData may be NULL when
lpData is NULL. An absent named value returns ERROR_FILE_NOT_FOUND.
https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-movefileexw
Remarks identify the fixed PendingFileRenameOperations value for delayed moves.
Do not call MoveFileEx; the reference only supports the observation's interpretation.
https://learn.microsoft.com/en-us/windows/win32/sysinfo/registry-key-security-and-access-rights
https://learn.microsoft.com/en-us/windows/win32/winprog64/accessing-an-alternate-registry-view
KEY_QUERY_VALUE|KEY_WOW64_64KEY is justified. The latter flag is ignored on32-bit
Windows: supported checks must establish the claimed64-bit view (fail unsupported
outside the intentionally supported native Windows AMD64/pointer ABI). No alternate
view, privilege elevation, remote registry or enumeration fallback.

1. **Presence only.** An empty/wrong-type/malformed delayed-operation value may still
   be observed by this existence-only call. State explicitly that type, contents,
   nonemptiness and valid scheduled operations are NOT examined. Use a clear fixed
   label such as delayed-operation registry value presence, not an assertion that
   files are pending or that a restart is required. All three locations may be stale
   or affected by other software. No universal negative, urgency, health or cause.
2. **Sequential calls.** They are separate observations with one containing sample
   timestamp taken before the reads. This is not an atomic registry/host snapshot
   or a precise native timestamp for each check. Prefer presence_semantics literal
   sequential_native_presence_checks over an ambiguous single-point claim. Document
   that registry redirection/symbolic-link resolution is not independently verified.
3. **Native boundary.** Lazy System32 advapi32 only, declared fixed-width LSTATUS/
   DWORD and pointer signatures, correct sign-extended predefined HKLM handle.
   Fixed indicator literals/table only; no caller-selected path. Validate unsupported
   platform/ABI before load or calls. All data/type/size query outputs NULL; fixed
   native statuses mapped privately; no raw path/name/error/payload escapes. Close
   each successful non-null handle exactly once, including query errors, with fixed
   failure on close failure. At most7 calls/read, no retry/loop. Never connect,
   enumerate, set, delete, flush, restart, acquire privileges or call shell/WMI/COM.
4. **Unknowns.** Retain your missing Session Manager parent => unknown policy. Missing
   selected CBS/WU key or missing selected value means only not observed at that
   path/view at that read. Access denial and every other unsupported/failed/invalid
   sample remain fixed unknown. Fail independently per check; one error must not
   erase another observed value or any other native/clock/IIS evidence.
5. **Closed states.** Exactly the three fixed entries in fixed order, no empty/subset/
   duplicate/extra/reordered set, arbitrary strings or truthy enum substitutes.
   Recompute and require the proposed selected-scope completeness; no health
   inference. Preserve strict JSON validation and fixed issue-code/message pairs.
   Disabled/legacy None wire omission and stored/capture None compatibility hold.
6. **Host status.** Feed the existing _states logic; do not force available/partial
   merely from this reader. Other configured source failures still decide overall
   state. In particular all-source unavailable remains unavailable, and complete
   means available only under the existing complete-source rule. Keep host-clock
   carrier availability/completeness guards valid; clock faults stay independent.
7. **Byte budget.** Accept the conditional HostMetricResult interpretation note only
   when a restart measurement is actually present, preserving the existing default
   failure-response budget and final network-note ordering. Do not weaken the2048-
   byte test. Make the selected-hour UI's fixed interpretation equally clear even
   though it lacks the full HostMetricResult notes. If a simpler alternative is
   materially better, justify it; no large generic framework or refactor.
8. **Boundary tests.** All native peers are synthetic fake drivers/WinDLLs; no actual
   registry or host reads at any time. Default-disabled constructors/imports must
   not load/call the native API. Include fake ABI/signatures/root/masks/NULL outputs/
   exact paths/call counts/close paths/no-extra-native-entry tests, not only mocked
   high-level return values. Exercise unknown/absent/present mixes, strict state
   mutation refusal, all other metrics preserved, unsupported/default-disabled,
   production ASGI-agent -> Console parser, current/final authority, save/reopen/
   retention/corrupt records/hour capture and frontend projection. Held waits need
   bounded finally release/cancel/settle cleanup from the start.

## Paths, documentation and preservation

Use the Phase A read/edit/new paths and original minimal manifest, correcting the
nonexistent metric_models.py to read-only metric_collector_models.py. The new task
modules/tests/components/docs and minimal fixture-helper default-False additions
are approved within the existing boundary. Every existing-test edit must be called
out; preserve assertions and helper defaults. Do not reformat unrelated files.

Claude writes the feature docs and the appended scoped author-proof section in
Security-Checks.md (applicable checks1/2/3/5/14/15/19). Codex owns separate review
and continuation records. Update DESIGN, agent-readers and metric-capture-history
as proposed, plus docs/windows-restart-indicators.md. Record actual native methods,
limits/upgrade order/absence semantics, default-disabled setup and unfinished
threshold/alert/other-reboot-source coverage. No real/native/mounted acceptance
or whole-product completion claim. Do not edit completion-goal, continuation,
roadmap, implementation-status, controller briefs or review records.

## Gates and execution restrictions

One bounded host-restart slice, as proposed, including host-clock regressions and
both new backend tests, all affected formatting targets and fixture/helper files.
Through installed lean-ctx CLI:
python scripts/backend.py check --slice host-restart
Frontend npm test, npm run lint, npm run format:check, npm run build.
Use scoped format when needed; do not weaken existing tests or run full backend.

All earlier restrictions persist: no real .env/secret/credential/runtime/customer/
browser/session data, ignored/profile/auth trees or test_config.py reads; no live
Portal/SQL/host connections or registry reads; deployment, host/security/service/
settings changes, external notifications, browser/server/fixture startup, installs,
nested agents/CLIs, stage/commit, direct .venv/python-c/Ruff/Node-e workaround or
paid API/reset/credit/model fallback. Native Windows tools are not OS isolation.
No repeated human source/progression question within the approved boundary.

After implementation and gates, freeze code/tests and report exact changed paths,
existing-test edits, gate counts/timings/warnings, source/ABI/semantic tradeoffs and
remaining real/mounted proof. Challenge this decision if evidence conflicts.
