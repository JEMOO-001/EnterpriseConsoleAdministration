# Scoped Claude review: recorded logging-change history

Status: the human approved this exact scoped review on 2026-10-16. Send only the
listed files through the signed-in Claude Code account. Previous Oracle and
logging-settings approvals do not authorize additional files for this review.

## Requested reviewer and transport

Use the Claude Delegate Skill and the signed-in Claude Code account. Request the
exact model `claude-sonnet-5-5`, effort `xhigh` (Extra High); use `high` only if the
requested higher effort is unsupported and the existing user preference permits
that supported alternative. Do not switch models, enable paid API usage, consume
reset credits or change account settings. Local CLI version/authentication metadata
and requested model startup were checked. The approved review and same-session
closing attempt timed out without a report; no successful Claude review is claimed.

Use a fresh read-only review with an isolated directory containing only approved
source copies and this brief. No continuation of unrelated Claude sessions. No
repository .env, real credentials, runtime databases/logs, browser/session data,
Git metadata, installation files or production settings may be included. Claude
must not edit files, run shell commands, perform native requests or commit.

## Exact proposed source scope

- `backend/app/monitoring/logging_change_models.py`
- `backend/app/monitoring/logging_change_storage.py`
- `backend/app/api/logging_changes.py`
- `backend/app/main.py`
- `backend/tests/test_logging_change_storage.py`
- `backend/tests/test_logging_changes_api.py`
- `frontend/src/api/logging-changes.ts`
- `frontend/src/features/monitoring/useLoggingChanges.ts`
- `frontend/src/features/monitoring/LoggingChangePanel.tsx`
- `frontend/src/features/monitoring/UsageComparisonPanel.tsx`
- `frontend/src/features/auth/session-cache.ts`
- `frontend/tests/logging-changes.test.ts`
- `scripts/backend.py`
- `docs/ai-guidance/Development-Instructions.md`
- `docs/logging-change-history.md`
- This brief, including the security/dependency context below.

The tests contain synthetic fixtures only. Send only these reviewed files; additional
dependencies require further scoped approval if they cannot be described safely in
the review conversation. Do not infer permission to inspect or upload other files.
Stay inside the isolated source-copy directory. Imports referring to omitted modules
are context limits, not permission to open the original repository. Some listed
integration files now also reference a separate association feature; that feature's
implementation and dependency files are outside this review scope. Review the listed
logging-history behavior and clearly identify any fact requiring omitted context.

## Problem and intended result

Show the verified operator's recorded temporary-logging events for one completed,
aligned UTC hour within 90 days. This initial performance timeline context uses
existing Console audit storage and makes no native call. It is not a comprehensive
native change log, evidence of another user's effective access, a current physical
target association, or proof of a slowdown cause.

The native Goal remains paused/unfinished and is not a source file in this scope.
This review does not grant write authority, enable logging, release uncertain locks
or settle any native request.

## Load-bearing development and security constraints

- FastAPI routes orchestrate; cohesive services own domain/storage work. Small React
  components/hooks own their separate responsibilities. Preserve existing behavior.
- Ownership is canonical configured Portal plus the exact case-sensitive verified
  username. Actor.key equals that verified username. The application Reader boundary
  authenticates without extending idle activity; lease.confirm refuses after expiry
  or sign-out. Do not trust a username supplied in query parameters.
- SQLAlchemy parameters bind inputs. Existing log_debug_actions contains owner,
  source alias, created_at/updated_at/version and private baseline/identity/session
  facts. Existing log_debug_events contains opaque id/action_id, fixed stage,
  created_at and private executor. Event action_id is a foreign key.
- The history query joins those tables, filters exact owner and [hour_start,hour_end),
  orders event time then ID and fetches at most201 scalar rows. It must never load
  baseline/identity/session/physical-key/executor data. At most200 events are public;
  the extra row establishes truncation only. Period coverage remains unestablished.
- UTC admission, retention and backwards-clock/session checks run before storage and
  around awaited work. Cancellation must release the existing Database transaction.
  No state/audit/lock/recovery mutations belong in this read.
- Event stage codes describe recorded facts. Original reported/refused/unknown and
  dispatch intent are distinct from observed FINE/baseline. Unknown completion must
  remain uncertain. Auxiliary recovery-check audit events can occur after the action
  updated_at without updating its version; other state events may not exceed it.
- Source aliases are displayed as recorded; reuse/remapping cannot establish current
  physical target association. Reads include only the asking operator's history.
- Browser DTOs must validate every rendered field and map only safe fields, preserving
  microsecond-aware timestamps. Query keys include verified context/hour, reads are
  explicit/no polling/retry, and account/expiry purge cancels late work. Reread/error
  must hide old results. Saved-action links are fixed relative Console links and open
  status with GET only; no apply consent is reconstructed.
- Browser/native/live proof is pending under existing restrictions. Source review and
  synthetic tests cannot establish mounted React behavior or ArcGIS compatibility.

## Debate and report contract

Independently challenge the design rather than agreeing with the orchestrator.
Compare a simple scalar audit projection with stronger full-action validation and
explain which evidence each can legitimately claim. Look for concrete authorization,
time-window, corruption, truncation, cancellation, stale-data or uncertainty errors.
Avoid speculative abstractions and tests that only mirror implementation.

Return material findings with exact file/line, reproducible counterexample, impact
and the smallest correction. Explicitly distinguish confirmed defects, questions
needing more approved context, and acceptable documented tradeoffs. Report source
review only; do not claim gates or browser/live checks were executed. Codex will
challenge findings, review the chosen correction and run the project gates itself.

Relevant checks for the controller:
`python scripts/backend.py check --slice logging-changes`; frontend `test`, `lint`,
`format:check`, `build`. The child reviewer must not run these commands.
