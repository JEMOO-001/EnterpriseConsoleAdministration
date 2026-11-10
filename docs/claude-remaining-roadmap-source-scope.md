# Proposed Claude source authorization for the remaining Console roadmap

Role update2026-10-21: the human now authorizes Codex to implement directly when
Claude has ordinary limits. This supersedes exclusive-Claude authorship clauses
below, without expanding any Anthropic transfer scope or excluded access. Normally
Claude implements and Codex reviews; source/privacy/live-action/tool-denial and
no-paid/reset/API boundaries remain unchanged. See current continuation header.

Status: **APPROVED by the human on 2026-10-21**: "Approve the remaining-work source
boundary", in reply to the exact question linking this document. Use only the
task-necessary source and exclusions below; approval is not permission for live
execution or bypassing a tool denial. The Windows disk-latency source scope remains
separately approved and is not being requested again.

## Purpose and working roles

The human requested that Claude implement all remaining roadmap work without
next-step approval gates, while Codex only guides, reviews and independently
validates. The retained source-transfer rule currently requires an approved scope
before new project source is sent to Anthropic. This proposed broader, project-
bounded scope would cover necessary source for the remaining roadmap in one
authorization, rather than seeking a new source decision for every feature.

Use only the signed-in first-party Claude Code account and the Claude Delegate
skill. Use exact Opus 5.5 High for complex native/security/architecture work or
Sonnet 5.5 High for simpler bounded tasks when supported. No silent model
substitution, paid API fallback, extra/reset credits or alternative external
provider. Codex writes each concrete task brief and file manifest, challenges the
design, reviews every diff including tests and directs rework in the same Claude
session. Claude writes production code, tests, runners and feature documentation.

## Proposed allowed source boundary

Only task-necessary project code and synthetic fixtures under this workspace:
`C:/projects/Portal Console Administration`.

| Paths | Allowed purpose |
|---|---|
| `backend/app/**/*.py` | Existing FastAPI, domain, native/client, authorization and storage code needed for a bounded task; new feature modules in the same source tree |
| `backend/tests/**/*.py`, excluding `backend/tests/test_config.py` | Synthetic tests and helpers only, with fake identities/credentials and temporary isolated storage; new synthetic regressions |
| `backend/pyproject.toml`, `backend/requirements*.txt`, `backend/uv.lock`, `backend/alembic.ini`, `backend/alembic/**` when present | Dependency/schema declarations and synthetic migration verification; no actual database data or secret configuration |
| `frontend/src/**`, `frontend/tests/**` | React/TypeScript/styles and synthetic tests; new small feature components |
| `frontend/package.json`, `frontend/package-lock.json`, `frontend/tsconfig*.json`, `frontend/vite.config.ts`, `frontend/index.html` | Existing source/build configuration and reproducible dependency declarations |
| `scripts/**` | Project runners and reproducible setup/deployment source needed by the task; no execution of live host/service/deployment operations |
| `docs/**`, `AGENTS.md`, `DESIGN.md`, `README.md`, `RUN-DEV.md`, `PRODUCT.md` | Product/development/security/design guidance, prior implementation context and feature/setup docs; Codex retains authorship of controller/review/continuation records |
| `.github/**`, `.gitignore`, `Dockerfile*`, `compose*.yml`, `compose*.yaml`, `deployment/**` when present | Reviewable local deployment/CI declarations only; no publishing, remote pushes or deployment execution |
| `.env.example` only | Placeholder configuration template, only after Codex checks the task-relevant section contains no real credentials; all real environment files remain excluded |

This is permission for necessary source access **within these paths**, not a
request to upload the entire repository or every file to a model. Every actual
Claude dispatch still gets a concrete task-specific manifest. Codex must first
check relevance and exclusions and share the smallest useful source set.

If approved, this is a new authorization for necessary source in the listed
project trees, including earlier-checkpoint source when a new task actually needs
it. It would supersede per-checkpoint source-transfer gates within this boundary,
including the earlier local-only choice for the old saved-query review. It does
not reopen or redo completed checkpoints, approve live execution, or permit any
excluded or previously tool-denied operation. Work outside this boundary still
requires separate authorization.

## Exclusions that always remain

- Real `.env`/environment files, secrets, real credentials, keys, certificates,
  connection strings containing credentials, actual license data and private
  credential/settings stores. A path being inside an allowed folder does not
  authorize secret values if discovered there.
- Application/runtime databases, database backups/dumps, logs, real exports,
  uploaded customer data, recordings, browser/session/cookie/token state and
  unredacted native Portal/Server/SQL Server responses.
- `.runtime/**`, `.git/**`, `.venv/**`, `node_modules/**`, build outputs, ignored
  data trees, `.agents/**`, `.codex/**`, `.aws/**`, user-profile/app/auth storage
  and outside-workspace source. Codex may pass its own fresh scoped task/rework
  brief on stdin; that does not authorize reading runtime artifact trees.
- `backend/tests/test_config.py`, which has a recorded tool restriction. Do not
  use Claude or another access path to bypass that restriction. Fixed approved
  test runners remain the verification mechanism; source inspection of that
  protected file is excluded.
- External transfers to any service other than the authorized first-party Claude
  session, other agents/connectors, nested external coding sessions or notifications.

Never treat approval of this document as permission to bypass any later automatic
approval rejection. Report a rejection honestly and complete unaffected work.

## Remaining work and dispatch sequence

Preserve the finished local foundations and verified monitoring/diagnosis
checkpoints. Use the specification/status to choose the next real gap; do not
implement already-supported Data Store filtering or similar existing behavior
again merely because a broad roadmap entry remains partial.

1. Finish remaining monitoring/log coverage and safe Windows infrastructure
   observations, with supported native sources, explicit scope and unknowns.
2. Finish performance associations, lifecycle/change evidence, baselines and
   coherent investigation timelines.
3. Content validation, reverse dependencies, sharing matrices and best practices.
4. Alerts/incidents/rules/deduplication/maintenance; synthetic notification adapters.
5. Governed item/user/group/service administration, including choose-group ->
   preview -> apply -> recheck, current authority, audit and honest recovery.
6. Organization/security settings, supported license/policy/certificate/IdP/webhook
   workflows with explicit native limits and local synthetic execution.
7. Controlled API Explorer and allowlisted operations-agent workflows.
8. Local deployment readiness, operational setup, backup/restore procedures and
   consolidated backend/frontend/security/fixture verification and final review.

The next bounded monitoring candidate is missing Windows handle-count evidence;
disk latency is now implemented and independently checked. Codex must verify
documented native semantics and the actual remaining coverage before finalizing
that task. A concrete, not-yet-dispatched assignment is prepared in
docs/claude-windows-handles-implementation-brief.md. This document is an authorization proposal, not an implementation plan
or a claim that the whole product is finished.

## Execution limits

No unattended live Portal/SQL Server/host connections or mutations, host security/
settings/service changes, deployment, external notifications or new credential
acquisition. Implement and test these workflows with synthetic peers and isolated
temporary storage until explicit execution authorization exists. Respect existing
Git-commit, browser/server-start, direct-interpreter, inline-Node and ignored-tree
scan denials. Do not use a relay, wrapper or a different tool to bypass them.

Run focused checks while building, then one consolidated final verification and
independent review after the remaining local implementation settles. Keep actual
proof, missing configuration, pending native/mounted acceptance and unfinished
local features distinct. Preserve staged work and reviewable local checkpoints.
Continue the active hourly follow-up; do not ask for progression approval between
steps. Later human pause, stop or cancellation overrides scheduled work.
