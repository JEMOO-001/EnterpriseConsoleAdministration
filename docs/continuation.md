# Unattended continuation

User instruction (2026-10-07): finish the remaining roadmap without waiting for
the user's acceptance after each section. Run necessary focused development
checks, then provide one consolidated verification and handoff for the user to
test. Continue across scheduled runs where usage and the local host permit it.

## Current checkpoint

- `47b3f99`: read-only Users, Groups, and Roles complete.
- Step 3: membership-aware sharing investigation is complete in this checkpoint.
- Earlier health/content/dependency/sharing/authentication behavior preserved.
- Latest verification (2026-10-08): 324 backend tests and lint/format, three frontend
  cache tests, frontend lint/format/TypeScript/build. Six valid synthetic captures
  cover desktop/mobile/643px, disabled, unavailable, and anonymous states.
- The first fresh finish review was interrupted by account quota; one fresh retry
  returned Ship with no material fixes. Design comparison preserved the incumbent
  system and recorded historical sidecar drift without repairing it.
- Next implementation: step 4. Read `docs/operations-acceptance.md` and the full
  specification for durable records, PostgreSQL storage, schedules, worker leases,
  progress, redaction, isolation, and the first actual health collector.
- Successful real Portal login and private membership evidence remain unverified.

## Remaining order

3. Join observed user memberships to sharing evidence; retain unknown effective access.
4. Durable operation records, request traces, and background jobs.
5. Enterprise inventory and health.
6. Monitoring and Logs Center.
7. Performance diagnosis.
8. Content validation and best practices.
9. Alerts and incidents.
10. Administration actions with preview, authorization, audit, and supported recovery.
11. Organization settings and security.
12. Controlled API Explorer and Windows operations.
13. Deployment readiness and final consolidated verification.

The full product specification and roadmap remain authoritative. This record
does not reduce the scope to placeholders. Mark a capability implemented only
when its actual workflow exists and has relevant evidence. Record exact external
setup or live-check requirements separately; keep building independent features.

## Continuation rules

- Keep FastAPI/React, constructor-injected backend services, and small UI components.
- Follow existing project guidance and preserve privacy, visibility, and unknown states.
- Choose routine implementation details autonomously and keep local Git checkpoints.
- Resume from actual files/status; inspect before editing and avoid duplicating work.
- Keep the final user acceptance at the consolidated handoff; developer checks still
  run when needed to catch errors before they spread into subsequent features.
- Do not execute real Portal mutations, deploy/publish, send external notifications,
  consume reset/paid credits, or alter host security/settings unattended.
- Missing credentials are not permission to invent live data or claim live verification.
- Respect user pauses/cancellations and app-enforced limits; never bypass them.

## Scheduled follow-up

Automation ID: `continue-portal-console-implementation`, active hourly in this chat.
It retries useful continuation when account usage is available. The computer must
remain awake, the desktop app running, and the project/network available. This is
scheduled retry, not a guarantee that an interrupted turn resumes at the reset instant.
Both five-hour and weekly usage windows can prevent work.

Keep reports quiet unless there is meaningful progress, completion, a significant
failure, or a required user decision. Disable the follow-up after the complete
local implementation and consolidated verification report are delivered.

Update this file with the current checkpoint, unfinished work, and verification
evidence when handing over a continuation; do not erase unmet requirements.
