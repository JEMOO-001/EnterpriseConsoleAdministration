# Federation design review: address identity, bounded scans and timeout truth

Resume SAME sessionf67d9746-3e2a-41d4-af9f-f2052825c8a1, exact Opus5.5 High,
READ ONLY. Phase A47556 is TERMINALexit0 with a complete report. No implementation
yet. Codex accepts the preference for bounded per-configured-registration GETs and
separate validation resources/catalog, subject to the concrete corrections below.
Broad remaining-work source boundary is approved; no human progression/source gate.

Return a revised final design from already inspected source. Use at most four new
narrow source reads if genuinely needed; no repeated full-guidance investigation,
commands, edits or implementation. Challenge any mistaken assumption with evidence.

## 1. Existing address matching rejects a documented native shape

Codex independently read registry.py/targets.py/federation.py and current config
example in inventory-increment.md. Configuration uses admin_url ending /arcgis/admin,
because subsequent Server administrative reads append services/machines/data there.
TargetRegistry.server currently requires exact configured.admin.matches(reported
adminUrl). However primary Esri documentation distinguishes the reported site base
from the actual Administrator API root:
- https://developers.arcgis.com/rest/users-groups-and-items/servers/
  The native registration example's adminUrl ends at /arcgis, without /admin.
- https://enterprise.arcgis.com/en/server/11.4/administer/windows/about-the-arcgis-server-administrator-directory.htm
- https://developers.arcgis.com/rest/enterprise-administration/server/overview/
  The Administrator API root is the context followed by /admin.

Thus a synthetic pair with configured public https://server.test/arcgis,
configured admin https://admin.test:6443/arcgis/admin and reported admin
https://admin.test:6443/arcgis currently fails the match, while the documented
relationships describe the same configured site. This is source/documentation
evidence, not an observed response from the real target. Do not silently retain
the mismatch and label every such server unconfigured.

Compare a minimal explicit comparison of the registration base derived ONLY from
the configured API root's single terminal /admin against an optional separate
configured registration-base field. Prefer the smallest compatibility-safe rule:
retain legacy exact /admin-root matching, recognize the documented context-root
shape, never grant a response-derived connection target. No arbitrary prefix,
suffix stripping, origin/port/context alias, redirect, HTTP or query-credential
acceptance. All actual Server reads must still use the original configured
admin API root and configured public URL; never append paths to a discovered URL.
For nonstandard roots without the known terminal segment, don't invent a mapping.
Identify exact minimal registry/target tests and fixture additions for both native
and legacy shapes plus adversarial wrong origin/port/context/encoded/credential
cases. This justified compatibility correction is a dependency of the new feature,
not permission to reopen unrelated accepted work or relax old security assertions.

## 2. Validate the response's registration association as well as its ID

Same requested serverId is necessary, but native registration can change between
listing and validation. Target11.4 documents response.adminUrl (since11.1). It must
match the SAME configured registration/admin-root relationship above before a
status is assigned to that configured target. Parse it for comparison only, then
discard it; no URL or message becomes public data/authority. Missing/malformed/
foreign adminUrl or wrong/missing/non-text serverId withholds the associated status
with a fixed unknown/limited identity reason. No fallback to another server, URL,
native method or aggregate validation. Explain any unsupported native case rather
than filling it with assumptions. Scope remains reported Portal-side validation,
not atomic identity, current availability, general health or a root cause.

## 3. Bound identity scanning, and avoid vacuous completed configuration

Your plan scans the whole response list to rule out duplicate IDs beyond row10.
The2MiB transport bound alone isn't a deliberate processing-row policy. Propose
an explicit small bounded ID-conflict scan (e.g.256 registrations), independent
of the existing10-row discovery/dispatch limit. If the scan bound is exceeded,
withhold prefix validation instead of claiming unseen rows cannot contradict it;
existing configured-URL enrichment can retain its prior bounded behavior. No new
validation beyond first10 selected entries, no unbounded count/list membership
work or raw names/IDs from omitted rows in public scope notes.

Differentiate all IDs in the bounded scan from fully admitted native candidates;
a later row with the same ID but malformed address must still make that ID ambiguous.
Missing/invalid/duplicate/omitted scope remains incomplete. Counts refer to actual
returned/admitted selected evidence, not assumed successes. If no selected reported
registration matches configuration, don't report validation complete by vacuous
truth. An empty Console registry and no match within an incomplete native selection
are different facts; avoid claiming no configured servers when there are merely
no matching visible/admitted registrations. Native undetermined is an allowed
reported status, not a healthy or successful validation verdict.

## 4.30-second validation sub-bound is accepted with truthful attempt states

Keep the existing90s/120request/300resource limits and use a nested30s validation
pass bound to preserve a chance for old Server enrichment. Do not swallow outer
deadline cancellation or signout. A dispatched native validator may keep working
after the Console stops waiting. Distinguish remaining not-started candidates
from an in-flight/admitted read with no completed response; don't label both as
"not attempted". A transport/read attempt is not proof Portal actually dispatched
its own downstream check. Preserve per-source completed facts and update catalog
count/complete only for actually retained eligible rows, including resource limits.
No automatic retry/alternate native call or actual Portal contact in this work.

Three passes are acceptable only with old outcomes preserved: adding all registered
rows first is an explicit ordering change, but the pre-existing servers catalog
must not become prematurely complete when enrichment later hits a limit. Preserve
all old service/status/catalog assertions. The exact13→14 fixture cap/count change
is accepted for one new request; anything else requires source-based justification.

## 5. UI/history and scoped proof

App's added category prop is task-necessary and authorized. Separate native-
validation rows avoid a healthy readiness badge hiding a reported validation
failure. Make missing validation coverage in a legacy mixed server report explicit;
don't infer absence means an empty valid result or that the report is old. Reuse a
small existing notice mechanism if sufficient; no new UI framework/route/native
request. Current page keys/private cache purge/explicit inspection stay intact.
Any new category's older-reader limitation must be documented without deleting data.

Proposed tests should include both registration-base shapes and actual unchanged
configured administrative request paths, mismatching response adminUrl identity,
bounded duplicate scan/cap, no-config versus no-selected-match, local sub-deadline
attempt distinctions, preserved old outcome assertions, private response/storage/
logs/trace, backend collector and bounded signout cleanup. No mounted/browser/server
start, live source, full backend run, test padding or source-string assertions.

Minimal manifest additions inside the existing approved source boundary: registry/
targets compatibility logic, narrow actual synthetic target/trust tests identified
by existing imports/search, InventoryPage notice behavior if required. Report exact
paths before implementation. Do not read protected test_config.py or real.env,
secret/credential/license/customer/runtime/database/log/browser/session/profile/
auth/ignored/outside-workspace data. No .runtime artifact read or denied-path retry,
nested agent/CLI, stage/commit, live native/Portal/SQL/registry/host connection or
mutation, deployment/host/security/service change, notification or API-key/paid/
reset/credit/model fallback. Return COMPLETE revised report through owned stdout.
