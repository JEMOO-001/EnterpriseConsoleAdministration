# Unattended continuation

User instruction (2026-10-07): finish all remaining roadmap steps autonomously,
with focused developer checks as needed and one consolidated final verification
and handoff. Do not wait for user acceptance after each section. English responses.

## Current checkpoint

- Prior checkpoints: `47b3f99` directory; `35d35f0` membership-aware sharing.
  Step 4 durable history/storage and public health jobs/schedules is now implemented,
  verified, reviewed, and documented in **`0474e90`**.
  Read operations-increment.md, operations-review.md, operations-design-comparison.md.
- Final root checks (2026-10-08): **387 backend tests passed**, eight opt-in
  PostgreSQL skips, Ruff lint and 84-file formatting; frontend **ten tests**,
  zero-warning/error lint, formatting, TypeScript/build; both dependency audits clean.
  Existing 324 backend regressions remain passing, with assertions preserved.
- Separate **eight real PostgreSQL 17.11 tests passed**, runtime schema CREATE revoked:
  migrations/metadata, CRUD/collector, reopen/actor isolation, claims/admission,
  schedule/lease recovery, concurrent spans, final-storage/sign-out withholding,
  and cancellation after an expired recovery snapshot. Only HTTP/clocks synthetic.
  PostgreSQL TLS/production deployment/backups/shared sessions remain unverified.
- Root reproduced/fixed concurrent span-count loss and late private responses during
  final recording. Independent code review additionally found cancelled recovery
  replay and lost HTTP headers on body failure; real regressions reproduced both,
  and its verdict pass scored both corrections **Resolved**.
- Fresh UI finish review returned **Ship** for the local section, independently opening
  all ten valid captures. No material UI fixes or recaptures owed. Two bounded root
  screenshot rounds are exhausted; no more polish hunt. Ordinary design comparison
  preserves DESIGN.md/sidecar and reports historical drift only.
- Actual fixture UI proof: read traces, completed/failed/cancelled jobs, new-record
  retry, schedule enable/pause/120-second edit, restart persistence, foreign-record
  denial, account switching/sign-out, empty records, unmigrated-storage outage.
  Captures are listed in operations-review.md. No real credentials or Portal writes.
- Claude relay PID44400 timed out; SAME session resumed PID7932 then exited at Claude
  quota. Both TERMINAL, no successful delegate gate claim. Root completed fixes and
  verification. Do not restart Claude to evade quota. Session
  `66433550-0516-4f9c-a1eb-ba858ec6cab4`; ignored result folders in .runtime.
- Owned disposable PostgreSQL container stopped and synthetic secrets cleaned up
  after verification. .runtime/postgres_fixture.py and verify_postgres.py are ignored
  ownership-checked harnesses; never print credential state. Tracked optional tests
  require an explicitly owned loopback pca_ops_check_<32hex> disposable database.
- Configured backend restarted with final code: loopback8000 PID21072, SQLite revision
  `0001_operation_records` available. Frontend5173 PID8320 remains. Fixture backend
  stopped; frontend5174 PID36244 and its owned descendants are now stopped too.
  Separate durable fixture still holds four jobs and a **paused** 120-second schedule.
  No .env/host-setting edits. Browser viewport override reset.
- Latest usage: ordinary quota flag still allowed, five-hour100%, weekly60%. No credits/reset/paid
  API/bypass used. Check availability first on scheduled runs.

## Next unfinished work

**Step 5 — Enterprise inventory and health.** inventory-acceptance.md is preparation,
not implemented behavior. Official Esri sources checked for Sharing federated servers,
server-token exchange, Server Admin service folders/status, machines/certificates and
data findItems roots. Recheck exact 11.4 resource support before coding; current docs
can describe newer privilege/features. Inventory is not operational yet.

Partial step 5: `backend/app/inventory/targets.py` now contains an immutable
`TrustedTarget` primitive. It canonicalizes explicit HTTPS origins/ports/base paths,
matches reported bases exactly, and appends encoded individual endpoint segments.
It rejects user info, queries/fragments (including empty delimiters), stripped control
characters, encoded path escapes, dot segments, invalid authorities and unbounded
inputs. Static configured paths/hosts require ASCII (punycode can be configured);
dynamic service/folder segments support encoded Unicode. No DNS/network request,
configuration wiring, registry, client, route, collector or UI exists for inventory.
Adversarial tests are in `backend/tests/test_inventory_targets.py`. Final backend gate:
**439 passed, eight opt-in PostgreSQL skips**, Ruff lint clean, 87 files formatted.
All 387 incumbent backend tests remain passing; 52 cases exercise this new primitive.
The next local commit saves this partial slice; independent review
of the inventory section is still owed once its actual workflows are implemented.

Next wire a bounded backend-configured target registry (exact HTTPS origins,
ports/base paths; discovery never expands trust), then real interactive
inventory clients/services with session leases and traces. Preserve catalog completeness
separately from component health. Build multi-server/folder/data-store/machine/certificate/
gateway workflows and meaningful synthetic fixtures. Trust scaffolding alone is not
inventory completion. Authenticated scheduled collection needs a separately configured
secret/identity boundary; never retain browser tokens for unattended work.

## Remaining order

5. Enterprise inventory and independent component health.
6. Monitoring and Logs Center.
7. Performance diagnosis.
8. Content validation, reverse dependencies, sharing matrices and best practices.
9. Alerts and incidents.
10. Governed administration: previews, authorization, audits/snapshots, bulk progress,
    and supported recovery for real item/user/group/service operations.
11. Organization settings/security/policies/licenses/identity providers/webhooks.
12. Controlled API Explorer, allowlisted Windows agent, backups/restarts/drift.
13. HTTPS/shared deployment readiness, Console permissions, persistent sessions,
    backups and full consolidated tests/browser/security/independent review.

Missing live setup is distinct from missing implementation. Continue independent
work and name exact real-environment requirements separately. Do not mark the full
goal complete or disable the automation at step 4.

## Continuation rules

- Follow AGENTS, Development-Instructions, relevant Security-Checks, DESIGN and fullspec.
- Preserve injected OOP, small React components, observations/Unknown/visibility,
  privacy/session bounds, and actual workflows rather than operational placeholders.
- Use lean-ctx for shell/reads/search. External skill reads can escape its project
  scope; ignored fixed catalogued-reference readers are permitted fallbacks.
- Do not retry/bypass/allowlist permanently blocked command forms: direct Python
  executable/-c, Get-CimInstance/Get-Command/Get-FileHash/Get-Location, Test-Path,
  Remove-Item/Stop-Process/Select-String, Impeccable launcher/detector. Use existing
  safe ownership helpers. No detector pass is claimed.
- Routine choices autonomous; preserve clean reviewable local Git checkpoints,
  inspect actual state first, and avoid conflicting/duplicate active edits.
- No live Portal mutations/deployment/external notifications/paid usage/reset credits
  or host security/settings changes unattended. Respect pauses/stops/cancellation.
- Missing credentials never authorize invented live data or verification claims.
- Keep precise partial work, review/gates, processes/fixtures, capture round counts
  and quota availability in this record.

## Scheduled follow-up

`continue-portal-console-implementation` is active hourly in this chat. Host must
remain awake with app/project available. Retry depends on both quota windows and
does not guarantee instant reset resumption. Stay quiet while unchanged/non-actionable;
report completion, significant failure or required user decision. Disable only after
the whole local implementation and consolidated final report have been delivered.
