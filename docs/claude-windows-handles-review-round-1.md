# Codex review round 1 — Windows system handle count

Resume session00404b76-bd67-43dd-abba-360d2e5d95f4, exact Opus5.5 High.
Phase B is terminal, owned90180, with author637 backend/217 frontend proof.
Codex reviewed every production/new-file diff and existing-test changes. The
implementation and additive helper edits are sound; make these bounded test/doc
corrections before independent backend verification. Do not author other features.

## Required changes

1. In test_host_handles.py, test_session_ending_during_handle_read_withholds_the_count
   waits on arrived with no timeout and lacks guaranteed release/cancellation
   cleanup. A regression that prevents contact would hang instead of fail.
   Use the bounded wait and finally cleanup pattern already used by your selected-
   hour sign-out test. Release the held stream and gather/cancel the owned pending
   request on failure. Keep the exact401/count-withholding/closed-stream assertions.
2. Extend the existing unavailable-reason Console integration test to carry genuine
   synthetic complete network and disk-latency evidence and assert those values,
   CPU/memory/disk/IIS evidence are preserved when only handles is unavailable.
   Prefer the existing opt-in fixture composition and extending this test over a
   parallel duplicate suite. This closes the stated independence requirement;
   existing tests currently prove CPU/memory/IIS but not the new-feature combination.
3. Tighten Security-Checks.md's privacy-proof wording: the current fake places
   sentinels in process/thread and selected commit/memory fields, not every unused
   structure member. State exactly what was exercised (source inspection still
   shows only HandleCount returned). Add the original brief's two Microsoft
   reference links to windows-handles.md. Keep actual author counts and pending
   independent/native/mounted proof honest.

## Frozen frontend and verification

ALL frontend source/tests/config are FROZEN. Codex is running independent frontend
gates. Do not edit or run frontend gates during this rework. No production code
change is requested. If you find a production issue, report it before changing
the frozen paths. Re-run only `python scripts/backend.py check --slice host-handles`
after your test/docs edits; format that slice if needed. Report exact changes,
counts, durations, warnings and any disagreement.

MCP being unavailable does not prevent using lean-ctx: the installed fixed CLI is
available. Route the runner through it, using the documented PowerShell form:

```powershell
& 'C:/Users/RTX/AppData/Roaming/npm/node_modules/lean-ctx-bin/bin/lean-ctx.exe' -c 'python scripts/backend.py check --slice host-handles'
```

Use the same fixed CLI for scoped format if needed. No direct .venv/interpreter,
inline Node, installation or workaround of a denied command. Do not read excluded
runtime/profile/credential/protected source. Earlier approved manifest and human
remaining-work source boundary remain in force. No staging/commit or live action.

The extra existing metric-history UI fixture test in your fixed slice is relevant
and approved for regression execution; no fixture-server startup or browser is
authorized. Its source is inside the approved synthetic-test boundary if needed.
