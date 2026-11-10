# Dependency sharing compatibility

Status2026-10-22: Codex ordinary-usage fallback implementation saved and locally
verified. Independent source review is complete with no blocker. Its copy-only
closeout (access-link label "Choose a user to investigate this item’s access")
is accepted after Codex diff/lint/format/types/build review; main499.79kB/lazy
panel2.03kB, no warning. See dependency-sharing-independent-review-2026-10-22.md.
Native/mounted/full-product acceptance remains pending.

The existing bounded dependency inspection now compares each observed directed
item pair's broad sharing label. Duplicate paths retain their original graph edges
but share one comparison. Public dependencies and same-Portal organization pairs
have no broad mismatch observed. Public parents with non-public dependencies, and
organization parents with private/group-only dependencies, need audience review.
Other group/private comparisons, unknown labels, unresolved items and external URLs
remain unverified. These findings do not prove denied/effective access and never
recommend automatically making content public. A named-user investigation remains
the next step; governed sharing changes are a separate unfinished capability.

The comparison uses the existing metadata/graph only: no new native endpoint,
extra fetch, service contact, group read, mutation, persistence or cache family.
Existing25node/80edge/depth3/20second bounds and report warnings remain. One link's
compatible broad label cannot establish whole-graph completeness, compatibility
of resources/custom code, or live app/service access. Missing checks in older
responses are explicitly disclosed. The UI automatically includes a lazy panel,
expands review findings, renders titles as plain bidirectional-isolated text and
links only local validated item IDs to access investigation.

Policy source: [ArcGIS Enterprise11.4 sharing](https://enterprise.arcgis.com/en/portal/11.4/use/share-items.htm).
The broad-label comparison is a Console inference from those documented audiences,
not a native effective-access response. Feature/map-image coupling, memberships,
privileges, account/session state and full sharing flags are not established here.

Broader reverse-reference indexing, complete sharing matrices and best practices,
governed controls, native/mounted acceptance and final product verification remain.

Local frozen-source proof:212backend/30.47s (owned16570 TERMINAL0), Ruff/twelve-file
format clear;283frontend/754.2467ms, lint/format/types/build clear. Main499.79kB,
lazy policy1.89kB/panel2.02kB, no bundle warning. New actual-client/ASGI tests cover
audience boundaries, duplicate paths/cycles, missing/external metadata, timeout
partial evidence, no extra requests/POST, safe errors and no-store. Frontend tests
cover complete unique-link projection, invalid reason/state/pair/shape refusal,
old responses, extra-field withholding, the actual API and cancellation. Existing
test assertions were not weakened. Manual changed-source/test/doc review is done;
these runs are author proof, not new independent test executions. Independent
source review and the copy-only closeout are recorded above. No browser/server/native launch.
