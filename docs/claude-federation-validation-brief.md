# Queued Phase A: bounded Portal-reported federation validation

Phase A dispatch authorized after the Portal index/license increment was reviewed,
independently verified and saved; post-stage checks confirm stable shared source.
Use a NEW read-only
Claude task session, exact Opus5.5 High. The human authorizes all remaining work
without per-step gates; the broad remaining-work source boundary is approved.
Claude authors implementation/tests/runner/feature docs after Codex's internal
Phase B decision; Codex briefs, challenges, reviews, verifies and keeps records.

## Verified gap and native documentation

Current FederationInventory discovers Sharing API registrations, matches configured
public/admin bases and independently reads Server health/services/machines/data.
It does not invoke native federation validation. Registration alone does not
establish Portal's validation result. The full spec layer3 includes this missing
source. Preserve all existing supported reads and trust rules.

Primary Esri pages checked by Codex on2026-10-21:
- https://developers.arcgis.com/rest/enterprise-administration/portal/validate-server/
  GET portaladmin/federation/servers/{serverID}/validate, introduced10.4. Reported
  statuses: success, success with warnings, failure, undetermined. The response
  has serverId, native messages and (since11.1) adminUrl. Privilege listed: Servers.
- https://developers.arcgis.com/rest/enterprise-administration/portal/validate-servers/
  GET portaladmin/federation/servers/validate validates all registered servers and
  returns top-level status and serversStatus entries. Do not assume one aggregate
  native status proves every server healthy or that native fanout is bounded by
  Console-side row limits.

These are public documentation facts, not real target/privilege acceptance.
Data Store validateAllDataItems is a documented POST, not a substitute GET. It is
outside this read-only assignment and remains a governed later capability. No
federate/unfederate/update/restart/configuration change or data-store validation.

## Read-only Phase A assignment

Compare two bounded source integrations before choosing:
1. one fixed Portal GET per currently reported, backend-configured/matched federated
   server ID (at most existing10-server bound), with response.serverId required to
   match, so unconfigured registrations never cause a native validation attempt;
2. one aggregate validate-all GET, accounting honestly for its Portal-side fanout,
   privacy, incomplete/malformed/duplicate/oversized returned IDs and scope.

Prefer the smallest useful implementation that preserves explicit target trust,
bounded requests/time/resources and existing completed evidence. Explain why the
chosen method doesn't turn discovered metadata into new Console connection authority
or silently broaden Portal-side activity beyond the intended configured estate.
Portal-side validation and Console-host readiness are distinct observations; do not
relabel one as the other or derive a root cause/effective availability verdict.

Resolve strict response identity/status/row bounds, valid independent partial results,
duplication and truncation conflicts, safe fixed messages and no raw native messages/
admin URLs/credentials/unknown fields in responses or storage. Public native status
may be shown verbatim only through its closed allowlist; unknown/refused/unsupported
must stay unknown, without guessing success/failure. Preserve no-redirect/no-retry,
12s/2MiB/90s/120request/300resource limits and final authority/498/499 behavior.

Compare enrichment of existing server evidence versus separate clearly scoped
resource/catalog rows. Avoid conflating validation coverage with federation catalog
completeness, or an unrelated healthy readiness observation hiding a validation
failure. Reuse current inventory/private snapshots/collector and existing pages
where justified. Avoid a new public API/migration/dependency/CSS/scheduler. Current
source priorities and deliberate extra request cost must be explicit; don't weaken
existing service/budget/deadline assertions to force passing tests.

Stored results describe the original observation/identity, not current authority.
Current source availability, old reports, private retention, cache purge and final
signout must remain. All native validation execution is synthetic in this work;
real Portal-side behavior, performance/privileges and mounted UI remain pending.
Return two alternatives, exact chosen contracts/bounds/authority/privacy, actual
minimal paths and meaningful route/storage/collector/native-error/identity/budget/
cleanup regressions plus the existing bounded gate commands. No commands/edits in
Phase A. Stop for Codex's internal Phase B decision, not a human progression gate.

## Task-specific minimal source manifest

AGENTS.md, this brief, approved remaining-work boundary, development/security
applicable1/2/3/5/14/15/19, DESIGN applicable inventory/form/table tokens, full-spec
lines184-235. Controller status/review/continuation docs READ ONLY for context.

Backend: inventory/{federation,registry,targets,models,run,service,client,credentials,
snapshots,collector,projection,platform}.py; service/machine/data-store modules only
for the invoked existing boundaries. APIinventory/dependencies/authconnections only
for current/final identity. No blanket backend scan or protected test_config.py.
New cohesive federation-validation module candidate, not preselected architecture.

Synthetic tests: test_inventory.py, test_inventory_bounds.py,
test_inventory_client.py, test_inventory_collector.py, test_inventory_platform.py,
inventory_fixture.py and narrow necessary operations helpers. scripts/backend.py
inventory slice declarations. New bounded regressions as justified.

Frontend: actual inventory page/resource/catalog/observation/layout components,
api/inventory.ts; App/configsections only if routing really changes. Relevant
frontend package/build declarations and existing synthetic cache/API tests only.
Feature docs: inventory-increment/acceptance and new bounded validation guidance;
Security-Checks append-only scoped proof, DESIGN if behavior needs documentation.
Report any necessary additional source before broadening the manifest; task-necessary
paths inside the approved boundary need no repeated human transfer question.

No .runtime artifacts (log read was rejected; no retry/workaround), real.env,
credential/secret/license/customer/runtime/database/log/browser/session/profile/
auth/ignored/outside-workspace data or protected files. No nested agent/CLI,
stage/commit, actual Portal/SQL/registry/host connection/mutation, deployment,
host/security/service change, browser/server/fixture start, notification or
API-key/paid/reset/credit/model fallback. Return a complete report through the
authorized owned process stdout; never inspect runtime artifacts to recover one.
