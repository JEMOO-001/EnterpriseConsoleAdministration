# Windows system handle-count review — 2026-10-21

Status: locally verified and source/test review accepted. Independent backend637
and frontend217 tests plus source/build checks pass. Both feature-document closeout
passes were reviewed/accepted; native/mounted and full final-product verification
remain pending.
This is a controller review record, not a claim of full product completion.

## Responsibility and authorization

The human approved the remaining-work source boundary on2026-10-21. The minimal
manifest is docs/claude-windows-handles-implementation-brief.md. Claude authored
all product, tests, runner and feature docs; Codex only assigned, challenged,
reviewed, requested rework and independently validated. One Claude session:
00404b76-bd67-43dd-abba-360d2e5d95f4, actual claude-opus-5-5 with High requested,
first-party signed-in account and apiKeySource none. No silent model/billing
fallback. Relay cost metadata is not verification of an account charge.

## Design and review decisions

Phase A (owned42910, terminal exit0) was read-only, with readOnlyViolation false.
The283 touched paths were the whole existing dirty tree, not authorship. Codex
checked the published Microsoft structure and corrected nine to ten SIZE_T members.
The design uses one lazy System32 psapi.dll/GetPerformanceInfo call and exports
only HandleCount. The x64 structure is104 bytes with HandleCount at88. Other
architectures/layouts fail closed, without library load. Synchronous native calls
cannot be force-cancelled; the existing gate only limits concurrent readers.

Codex required neutral unreported wording, absent/null compatibility, strict
complete/unavailable states, fixed safe issues, preservation of genuine zero,
and a sample timestamp distinct from the exact native call time. Native scope is
the whole agent host; no process attribution, leak/rate/capacity/health/cause claim.

Phase B (owned90180, terminal exit0) added the native/domain readers, optional
WindowsTelemetry field, Console parsing/states, retained/capture projection and
small typed React/API components. No new routes, credentials, dependencies,
migration, scheduler or worker. Codex inspected every production change and new
file, including the closed-state parser, serialization, history projection,
privacy, fixed-origin/current/final authorization and source isolation.

Existing-test edits were reviewed before treating green gates as proof: only
optional default-false synthetic handle inputs in fixture_host_metrics.py and
test_metric_history_api.py/save_capture. No assertion was removed, weakened or
skipped. New tests exercise actual routes, agent composition, native buffer
fakes, malformed states, retained expiry and current/final session/grant checks.

Round1 applied bounded wait/finally cleanup in the live held-read sign-out test,
preservation of network/disk-latency alongside the other measurements when only
handles is unavailable, and precise documentation of unused-field privacy tests.
The corrections were reviewed and accepted; the frontend stayed frozen during
test/doc-only rework. The fixed runner additionally
includes the relevant existing selected-hour UI-fixture regression; no fixture
server or mounted browser was started. Author's first raw PowerShell gates did
not use lean-ctx; rework explicitly supplies the installed CLI command path.

## Verification

- Author Phase B:637 backend tests/61.74s, one existing TestClient/httpx warning,
  Ruff/15-file format clear;217 frontend tests and lint/format/types/build clear.
  Initial three fixture-registration setup errors were fixed by the author before
  the passing rerun. These are author claims; independent proof is listed below.
- Independent Codex frozen frontend:217 passed,0 failed/skipped,575.9476ms;
  oxlint clean, Prettier check clean, TypeScript and production build pass.
  Main477.81kB, history95.59kB. Frontend source/tests/config stayed frozen during
  and after its gates; the backend test/doc-only rework was separate.
- Author rework:637 backend tests/61.96s, one existing warning; the requested
  corrections are accepted. No production/frontend file changed in rework.
- Independent backend sandbox attempt19371: Ruff/15-file formatting passed; its
  prolonged no-output pytest phase was interrupted by Codex, terminal exit1 with no
  pytest result. Startup PowerShell profile permission errors were emitted; cause
  of the delay is unverified. This is neither passing proof nor an observed product
  regression. Recheck the fixed runner through the approved execution tool without
  profile/security changes. No source changed during the attempt.
- Successful independent backend recheck63835: TERMINALexit0,637 passed in61.80s,
  one existing Starlette TestClient/httpx warning; Ruff/15-file formatting clear.
  Backend production source and tests stayed frozen during and after its gate,
  following round1. No source changed after its respective independent gate.
- Full consolidated product verification: PENDING at final handoff.
- Documentation-only89125 and precision-only54105 are terminal exit0. Only the two
  approved feature docs changed, all reviewed/accepted. No gate rerun is needed for
  these prose-only edits. Full implementation/test/frontend source stayed stable
  after its respective independent gate.

## Remaining acceptance

No real native sample, host/Portal/SQL Server connection or mutation, deployment,
host setting/service/security change or external notification was performed.
Real Windows DLL/API/permissions/call-latency acceptance and mounted browser,
keyboard and responsive checks remain pending under existing execution limits.
SQL Server remains the monitored DB; Console persistence defaults to SQLite.
Optional PostgreSQL storage is not a prerequisite for this environment.

All39 reviewed checkpoint paths are saved/staged (28 Claude-authored feature paths,
11 controller/review/continuation paths), preserving earlier staged work. Cached
whitespace, tracked-unstaged and untracked checks returned empty. No Git-commit
retry or completion claim for roadmap6/7 or8–13 is made.
