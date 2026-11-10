# Data Store design challenge: source association, native shapes and durable intent

Resume SAME session786bac44-25b6-4398-8294-41c952802e31, exact Opus5.5 High, READ ONLY.
Phase A54838 ended at its turn cap; closeout3133 TERMINALexit0 returned the complete
report via stdout. Source stayed stable. All original manifest/exclusions/denials
persist. No human progression/source gate. Return revised contracts and paths through
stdout; no implementation, shell or artifact reads. Limit new source reads to concrete
questions; don't repeat the entire exploration.

Codex accepts a cohesive BOTH-operation workflow, default disabled, configured alias
selection and separate native admission composed from lower-level parts without
refactoring logging now. No logging recovery dependency or future generic control
framework. The following are material design corrections before an internal Phase B.

## Native selection and evidence

1. Your step6 says require `id == configured path`. That is incorrect. The Server
   findItems docs distinguish UUID `id` from `/enterpriseDatabases/name` `path`.
   Match the exact configured PATH, scan the full bounded listing for path AND ID
   conflicts (including malformed later rows); require a unique admissible current
   managed registration. Retain only private digests, not the raw secret-bearing
   item or connectionString. Explain whether the configured family is declared or
   verified: isManaged alone does not establish every managed egdb is ArcGIS Data
   Store. Don't claim machine discovery or current machine membership from this GET.
   https://developers.arcgis.com/rest/enterprise-administration/server/finddataitems/
   https://developers.arcgis.com/rest/enterprise-administration/server/dataitem/

2. Your machine projection lacks the actual documented shapes, and exact top-level
   status success is insufficient as a universal B acknowledgement. Public native
   facts Codex checked:
   - validatedatastore examples: relational has machines[].name/role/status/
     machine.overallhealth; roles PRIMARY and CLUSTER_MEMBER, status Started,
     health Healthy are shown. Tile-cache examples can OMIT top-level status and
     separately list unavailableMachines. Spatiotemporal examples use nodes[].name,
     clusterStatus GREEN or YELLOW and datastore.overallhealth; they do NOT provide
     per-node role/status/health. A status-less documented body must not be treated
     as absent or failed merely for omitting the unrelated acknowledgement field.
     https://developers.arcgis.com/rest/enterprise-administration/server/validatedatastore/
   - Windows11.4 docs list roots: relational enterpriseDatabases; tile-cache,
     spatiotemporal and graph nosqlDatabases; object cloudStores. Reported health
     vocabulary Healthy/HealthyWithWarning/Unhealthy; relevant machine status
     Started/Stopped; cluster colors green/yellow/red. Roles depend on store kind.
     https://enterprise.arcgis.com/en/portal/11.4/administer/windows/data-store-function-reference.htm
   Freeze exact keys/closed values, case policy, list/duplicate/conflict caps and
   separate acknowledgement, selected-machine facts and store/cluster facts. No
   per-node health from a cluster color and no green selected-machine verdict from
   an overall Healthy store. If the selected name is in unavailableMachines, retain
   only that safely associated source fact; contradictory presence must withhold.
   A nodes-only response cannot invent machine fields. All raw names/URLs/IPs/native
   messages stay private. Do not say native facts were measured "at dispatch time";
   record Console observation timing and explain native sample time is unreported.

   The Windows11.4 source supports graph/object paths, so don't indefinitely exclude
   these just because the Developer examples are older. Compare support through
   the documented fixed paths plus conservative projection versus an explicitly
   narrower first cut. Any remaining gap is real remaining work, not completion.
   Kind may be an operator declaration; don't disguise it as discovered topology.

## Durable intent, identity and outcomes

3. `site_ref = hash(admin_url, registration_id)` is NOT a stable physical exclusion:
   re-registration or another configured alias could bypass an ongoing native run.
   Use canonical Portal/admin physical identity for spacing/exclusion; separately
   digest the full organization/registration/public/admin witness and operation/
   selector configuration for preview/apply drift. Use unambiguous canonical JSON
   hashing rather than concatenation. Current registry aliases sharing an admin
   root must conflict. Require unique selected registration ID across the bounded
   whole list, including foreign/malformed conflicting rows; no old trust relaxation.

4. `dispatched_at` is intent time, NOT proof bytes left. Name and label it precisely.
   `sent_possible` before http.stream is at most a local send fence, not observed
   remote execution. Crash projections must stay truthful. Explain why an expired
   claimed row cannot later dispatch after clock rewind, stale process resumption or
   lock release; use irreversible CAS fencing/local monotonic admission as appropriate.
   A GET-derived stale state must not promise a permanent never-sent outcome while
   storage still permits the earlier claimant to dispatch. If that guarantee cannot
   be made, say no dispatch intent is recorded / outcome unestablished, not proof.
   Freeing a bounded Console exclusion never establishes remote completion.

5. Your post-send signout claim is impossible with unchanged InventoryClient._send:
   it confirms the session after parsing and withholds the Exchange if authority was
   lost. The writer then has no response to project. Preserve the safe client boundary:
   record UNKNOWN from the private dispatch receipt when authority withholds a late
   body. Don't invent projected acknowledgement or weaken post-request confirmation.
   Refusal/native-error outcomes record response evidence only, not proof no work ran.
   No replay/recheck POST, fake result GET or native rollback.

6. Claiming before fresh admission is appropriate for duplicate-click suppression,
   but apply failures AFTER consuming claim must settle conservatively through a
   receipt without requiring browser authority; cancellation/storage failure must
   leave readable durable uncertainty, never another sendable preview. Native role,
   grants, exact actor/original session, origin/CSRF, source witness/current config
   and immutable monotonic/wall admission remain fenced before native send.

7. Prefer a FIXED60s validation-POST policy, not a generic caller-controllable timeout
   escape hatch. Keep all old reads/exchanges/logging at existing12s semantics. Any
   internal timeout parameter is bounded/internal and supplied only by the two fixed
   operations. No user path/form/query/method/deadline input. Require a callable
   intent hook and reject Portal credentials before dispatch. Validate selector
   segments via full-match AND nontraversal checks ('.','..', padding/newline/encoding
   must not pass merely because a regex ends with $).

8. Complete the actual schema: claimed_at is returned but missing from your column
   list; preview/apply trace references must be safely retained to support saved-run
   trace links. Include exact timestamp/state/outcome invariants, private receipt
   validation, safe corrupt-record behavior and finite actor/global storage bounds.
   Preserve unresolved evidence/claims; no indefinite downgrade deadlock due only to
   an old raw state if the designed observation policy allows pruning it. Explain
   downgrade/pruning policy without claiming remote work has ended. Migrations run
   only on isolated synthetic DBs during tests, never the runtime database.

## Scope, verification and implementation handoff

9. Keep the small browse/select/preview/confirm/apply/status UI and original session/
   cancellation semantics. An unknown apply never restores consent; a new explicit
   run uses a fresh preview. Existing read-only inventory may still send federation
   validation GETs; your test must assert NO DATA STORE POST, rather than incorrectly
   asserting no validate* request of any kind. Preserve all accepted federation/
   platform/host behavior and logging source/tests.

10. Feature docs must be new docs/data-store-validation.md plus applicable scoped
    appended security evidence/config/setup guidance, NOT Codex-owned implementation-
    status/roadmap/continuation/checkpoint records. New configured families and live
    acceptance limits remain explicit. Do not call a disabled placeholder implemented.
    No repeated full backend per slice: propose a fixed data-validation runner covering
    new domain/store/API/authority/client and relevant existing shared-client/logging/
    migration regressions; frontend test/lint/format/types/build. Consolidated full
    product checks happen at final completion. No new JSX framework or test padding.

Return a concise but complete revised end-to-end contract, actual minimal new/changed
paths and test plan resolving these points, including any challenged assumption. Stop
for Codex's INTERNAL Phase B decision. No more than18 turns; prioritize the report.
