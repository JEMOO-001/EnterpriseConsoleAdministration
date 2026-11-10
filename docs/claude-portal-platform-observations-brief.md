# Next Phase A: bounded Portal index and license observations

QUEUED ONLY. Dispatch after the active restart-indicator implementation has been
reviewed, independently verified and saved. Do not overlap edits to shared source,
and do not create a read-only fingerprint tripwire while another author is changing
Git-visible files. New task/session, exact Opus5.5 High, read-only Phase A first.
The human resumed all remaining work without per-step gates; task-necessary source
inside the approved remaining-work boundary is authorized. Claude implements all
code/tests/runner/feature docs after Codex's internal Phase B decision; Codex guides,
challenges, reviews and independently verifies only.

## Genuine gap and source evidence

Codex source inspection found no indexer, system/licenses or Portal license reads
under backend/app. Existing inventory already covers configured gateways' DNS/TCP/
TLS, certificate metadata, machines, federation and services; preserve those reads.
The full spec includes Portal indexer and license expiry in platform monitoring.

Primary Esri docs inspected on2026-10-21:
- https://developers.arcgis.com/rest/enterprise-administration/portal/indexer-status/
  GET portaladmin/system/indexer/status, introduced10.2.2, Security and Infrastructure
  privilege. Response contains per-index names and databaseCount/indexCount plus
  syncStatus. Counts may differ during indexing or due to a problem; neither cause
  nor a reindex requirement follows from one observation. Equal counts do not prove
  search correctness, complete content visibility or general health.
- https://developers.arcgis.com/rest/enterprise-administration/portal/license/
  GET portaladmin/license, introduced10.7, privileges Add or Manage Licenses. The
  documented11.4 example has member counts and userTypes/appBundles/apps/extensions/
  portalCapabilities with reported expiration epochs. At11.4 License Manager
  information is no longer returned. The spec's system/licenses path is not this
  documented Portal endpoint; do not implement a guessed path or obsolete manager.

These are public documentation facts, not verified responses from the real target.
No real license data or target contact is authorized. Use synthetic fixtures only.

## Phase A task

Propose a cohesive bounded integration of both read-only observations into the
existing signed-in inventory/monitoring UX, saved private snapshots and existing
collector path when its source authority legitimately supports them. Compare reuse
of generic inventory resources versus a separate monitoring DTO/route; choose the
smallest maintainable design with usable browseable results. No placeholder page,
generic API executor, live credential acquisition, new scheduler or storage migration
unless a concrete source requirement justifies it. Preserve source/session isolation.

Resolve these review constraints:
- Fixed configured Portal origin and fixed GET paths/f=json through InventoryClient.
  No reindex/mismatch lookup/import/populate/release/update/validate or any POST.
  Never forward native URLs, license servers or item URLs as connection authority.
- Current/final verified identity, native permission/498/499 handling, no credential
  cache/echo/browser exposure, no redirect/retry, byte/deadline/gate bounds and
  global collection request/resource limits must stay effective.
- Allowlist useful facts only. No raw native bodies, keys, license strings, purchase
  data, user names/contact details or unknown metadata fields in responses/storage.
  Publicly documented entitlement IDs may be bounded labels; no native item IDs are
  needed for these observations. Define array/ID/numeric/date/duplicate bounds and
  per-source invalid/partial/unsupported/permission states before implementation.
- Index counts: strict real integers, bool/float/negative/oversized refused; preserve
  real0. Explicit expected index names, missing/duplicate/unknown rows, safe count
  differences and independent native syncStatus. No fabricated global synchronized
  flag or causal diagnosis from counts. Decide whether valid rows survive partial
  malformed evidence and justify the exact completeness semantics.
- License expiration: establish the documented time unit, preserve each entitlement's
  scope, missing/invalid/unsupported expiry remains unknown. Do not invent perpetual
  or never-expiring semantics for negative/zero/sentinel values. No blanket Portal-
  down/usable-license verdict from an add-on date, member cap or a transport refusal.
  Do not collapse independent dates into an unexplained global minimum or health score.
- Stored history describes its observation time and identity, not current authority
  or a continuous monitoring window. Verify category/schema compatibility, safe
  projection, retention, current/final visibility, existing fixture defaults and
  private cache purge. Do not falsely complete broader platform/alerts/control work.
- Use existing small components/current DESIGN tokens and semantic tables/cards;
  no new CSS/assets/framework unless demonstrated necessary. Missing configuration,
  native-version acceptance and mounted UI proof stay separate from implementation.

## Task-specific minimal read manifest

AGENTS.md; DESIGN.md relevant inventory/monitoring sections; development/security
guidance (applicable1/2/3/5/14/15/19); full-spec lines186-247; this brief; approved
remaining-work boundary. Controller/status docs read only for task context, not edits.

Backend source: backend/app/inventory/{service,client,credentials,registry,targets,
models,run,projection,machines,federation,certificates,storage}.py when present;
backend/app/api/inventory.py and relevant inventory dependency/collector integration
only when needed. Identify actual path differences before reading more. New cohesive
platform-observation modules in the same feature tree are candidates, not preselected.

Synthetic tests: backend/tests/{test_inventory,test_inventory_bounds,
test_inventory_client}.py and necessary synthetic helpers/imported fixtures only;
new bounded tests as appropriate. Never test_config.py. scripts/backend.py and
source/fixture runner declarations only as relevant to a bounded slice.

Frontend: the actual inventory page/components and API types identified by a narrow
search under frontend/src/features/inventory and frontend/src/api; relevant synthetic
inventory tests, frontend/package.json and build declarations only as necessary.
Source guidance: docs/inventory-increment.md and docs/inventory-acceptance.md.
Report exact additional task-necessary source paths before broadening the manifest.

## Limits and deliverable

No edits or commands in Phase A; Read/Glob/Grep only. No real .env/secrets/credentials,
license data, customer/runtime/database/log/browser/session data, profile/auth/ignored
trees, outside-workspace source, protected files or prior denied action. In particular,
Codex's read of the new run's .runtime execution records was rejected; neither actor
may bypass that denial. Do not read runtime artifacts; return the complete report
through the already-authorized process output. No nested agent/CLI, paid API/reset/
credit/model fallback, stage/commit, live Portal/SQL/registry/host connections,
deployment/host/security changes, browser/server/fixture startup or notifications.

Return actual integration points and two justified alternatives, exact proposed
contracts/authority/privacy/bounds/compatibility, minimal edit/new paths, meaningful
synthetic regressions and bounded gate commands. Challenge assumptions including
any unsupported11.4 native semantics. Stop for Codex's Phase B decision, an internal
review handoff rather than a human progression gate.
