# Federation validation: accepted internal Phase B implementation

Resume SAME sessionf67d9746-3e2a-41d4-af9f-f2052825c8a1, exact Opus5.5 High,
normal scoped implementation profile. Initial Phase A47556 and revised read-only
design9471 are both TERMINALexit0 with complete stdout reports. Codex independently
inspected federation, registry, target URL construction, current guidance and ALL
test_inventory_targets.py cases. Source remained stable during design. No human
progression/source gate; broad remaining-work boundary is approved. Claude authors
all production/tests/runner/feature docs; Codex guides/reviews/verifies only.

Implement your revised design subject to the corrections below. The original
claude-federation-validation-brief.md and design-review.md provide native sources,
source scope and exclusions. No aggregate fallback, new native mutation, general
API executor, scheduler, dependency, configuration field or schema migration.

## Accepted contracts

- Fixed configured-Portal GET per eligible current registration:
  portaladmin/federation/servers/{serverId}/validate, f=json only, at most10.
  Native validation may perform Portal-side work; scope is the reported result,
  not Console-host readiness, atomic/current identity, health or cause. No Native
  Data Store POST/federate/unfederate/update/restart/configuration operation.
- Only selected first10 entries that match existing configured public/admin
  authority and have a unique ID across an explicit at-most256-row conflict scan
  may dispatch. Beyond256 withhold all validation; first10 old configured-URL
  enrichment keeps its prior behavior. Count IDs even when a later same-ID row has
  a malformed address; no Native request for ambiguous/unconfigured/omitted rows.
- Minimal InventoryTarget.admin_site/reported_admin comparison, derived ONLY from
  configured admin_url: legacy exact API root remains valid; remove a single
  lowercase terminal /admin ONLY with a remaining context segment, for comparison
  against the documented registration site base. Nonstandard roots stay exact-only.
  Same host/port/context still required; no alias/prefix/query/credential/HTTP trust.
  Actual Server targets and endpoint construction MUST remain configured.public /
  configured.admin; no response-derived target or endpoint authority.
- Response.serverId exact requested string AND response.adminUrl matching that same
  configured relationship precede status admission. Missing/foreign/malformed
  association withholds status via fixed safe identity/address reason. Raw response
  IDs, adminUrl, messages and extra fields are dropped, never echoed/stored/logged.
  Admit only exact success / success with warnings / failure / undetermined;
  undetermined is a reported status, not a successful/healthy validation.
- Separate federation_validation category/resources/catalog, health always unknown.
  Counts mean retained matched statuses (including reported failure/undetermined),
  not successes. Complete only for nonempty eligible configured scope, valid
  complete selected listing and every eligible status retained without interruption;
  selected unconfigured rows are deliberately outside validation scope and explicitly
  counted, not silently claimed validated. Empty registry, no selected match,
  unavailable listing, duplicate/cap/malformed/timeout gaps remain distinct.
- Pre-register pending validation catalog before global timeout; three passes:
  selected server rows, validation, original enrichment. Existing servers catalog
  complete is still assigned AFTER old enrichment, never prematurely. All old
  service/runtime/catalog outcomes preserved. Registration-row ordering changes are
  explicit; extra validation cost up to10 requests/resources shares unchanged
  90s/120request/300resource limits,12s/2MiB native bound and110s collector timeout.
- Nested30s validation-pass cancellation deadline accepted. Only handle its own
  expiration (scope.expired); outer deadline/cancellation/signout propagate. Preserve
  completed rows and recompute count/complete in no-await finally from retained
  evidence, including resource/request exhaustion. Continue old enrichment after
  the local pass deadline when the overall budget allows. No retry or alternative.

## Corrections to the revised wording/design

1. Do NOT label a pre-dispatch/admitted read as "sent". CollectionRun.admit happens
   before the client gate and actual HTTP dispatch. Use Console read-attempt/no-
   completed-response language; whether Portal began its own check is unknown.
   A request bound raised before admission is truthfully not started. Remaining
   candidates after the pass deadline are not started; the in-flight attempt lacks
   a completed usable observation, and Portal may still be working if dispatched.
2. Do NOT label a per-request timeout/refusal/malformed response as "validation
   completed". A read ending without usable native evidence differs from a matched
   reported status. Keep transport outcomes and identity/status admission distinct.
   Local async deadlines aren't proof the remote validator was killed or that old
   enrichment is guaranteed to finish; cooperative cleanup can outlast cancellation.
3. Do not add coverage.ts + inventory-coverage.test.ts just to test a tiny presence
   filter. That extraction/test would mirror low-impact UI implementation without
   meaningful independent proof. Use small inline expectedCatalogs logic/reuse in
   InventoryPage, keyed by catalog presence (not keyword-filtered resource count).
   A legacy mixed server report without validation coverage gets the fixed notice;
   present empty/incomplete native catalogs keep their own evidence. No new React/
   JSX runner/dependency or source-string assertion. Source review, existing235
   frontend tests, types/lint/format/build are appropriate; mounted proof stays pending.
4. Target matching security tests require NO old assertion changes. Codex read them:
   test_discovery_cannot_expand_configured_trust tests TrustedTarget.matches on a
   configured context root and must keep rejecting an added /admin path. Leave
   TrustedTarget.matches/_canonical_base/endpoint semantics unchanged. The new
   InventoryTarget comparison helper is the only place for the explicit two-shape
   relationship; add focused regressions there. Do not weaken the old trust tests.

## Exact implementation/read manifest

Production edits: backend/app/inventory/{registry,federation,models,service}.py;
new federation_validation.py in that tree; collector.py comment only if necessary.
targets.py,client.py,run.py,snapshots.py,credentials.py and relevant API/session
boundaries READ ONLY unless a concrete blocker is returned first. No accepted
platform/host behavior redesign. Current table/resource/catalog/observation frontend
components read only for reuse; edits frontend/src/api/inventory.ts,App.tsx,
features/inventory/InventoryPage.tsx only. No coverage helper/test extraction.

Synthetic tests: add test_inventory_federation_validation.py; additive new cases
in test_inventory_targets.py; additive native handler/defaults in test_inventory.py
and inventory_fixture.py; test_inventory_bounds.py ONLY exact13→14 fixture cap and
count for the extra native call. Necessary existing synthetic operations/collector
helpers read only; no assertion weakening. scripts/backend.py inventory check-target
tuple adds changed/new modules/tests so lint/format and existing full inventory test
selection remain effective. No protected test_config.py read or direct interpreter.

Feature docs: new docs/federation-validation.md; inventory-acceptance/increment
matching/source/limits evidence; scoped appended Security-Checks section. DESIGN
only if actual existing behavior guidance needs it; no token/CSS change. Controller
briefs/review/continuation/status/roadmap/checkpoint docs are Codex-owned, READ ONLY.
Any necessary added source path must be task-specific and reported before broadening;
no repeated human transfer question within the approved boundary.

## Meaningful proof and gates

Actual route/current-final identity/client/trace/private storage/collector tests:
both native/legacy address shapes with unchanged actual configured native endpoints;
wrong origin/port/context/credential/encoding cases and no existing trust relaxation;
closed status plus response ID AND address association, safe unknown/refusal states;
one fixed GET only for candidates, no aggregate/server-target validation/POST;
10-selection/256-scan/duplicate-beyond-prefix boundary, empty config versus no match;
local30s/read12s/global90s timeout distinctions and request/resource limits;
preserved old outcomes, privacy in response/storage/logs/traces,498/499 and held
signout with bounded release/settlement in finally (don't mask original failure or
claim arbitrary cancellation-resistant tasks killed); old reports and backend
collector with separate credential. No repetitive test padding or new JSX framework.

Through installed lean-ctx CLI: python scripts/backend.py check --slice inventory;
frontend npm test, npm run lint, npm run format:check, npm run build; git diff --check.
Use existing runner only, no direct .venv/Python-c/Node-e/Ruff workaround. No
overlapping gates, full backend run, fixture/server/browser start or package install.
Freeze affected code/tests/runner after passing gates for Codex review/independent
verification. Return COMPLETE exact paths/existing-test deltas/results/timings/
warnings, challenged decisions and native/mounted/full-product pending acceptance
through owned stdout. No implementation-complete claim from fixtures alone.

Never read .runtime artifacts (previous denial must not be retried via another
tool), real.env/secrets/credentials/license/customer/runtime/database/log/browser/
session/profile/auth/ignored/outside-workspace data or protected test_config.py.
No nested agents/CLI, stage/commit, actual Portal/SQL/registry/host connection or
mutation, deployment/host/security/service change, notification or API-key/paid/
reset/credit/model fallback. Existing approved source boundary and all denials persist.
