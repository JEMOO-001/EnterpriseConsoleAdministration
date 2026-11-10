# Governed group sharing: bounded implementation design

CURRENT2026-10-25: CODEX DIRECT, NO CLAUDE. The dispatch/design-session instructions
below are suspended by the latest human override. See governed-sharing-evidence.md
for the narrow native evidence prerequisite; the complete writer is not implemented
or independently/native accepted. Preserve the historical design and source scope.

NEW exact Opus5.5 High READ-ONLY signed-in first-party Claude Code design session. Dispatch only after current corrections/review fingerprints settle, with visible tree frozen. File read/search ONLY: no edits/commands/build/tests/browser/server/fixture/native calls, artifacts or nested transfer. Return COMPLETE design via owned stdout. This is part of the human-authorized whole-roadmap completion, not a request for a progression approval gate. Codex will challenge the design, then Claude implements a concrete accepted bounded slice.

Product: enable an operator to choose an actual group, preview affected selected items/dependencies/audience changes, explicitly confirm/apply once, durably audit, then recheck sharing and the same investigated user's prerequisites without impersonation or claiming effective query/edit/export/app usability. Current item-group list is read-only and caller-visible, not a full sharing matrix. First slice may be ONE owned private app/map to ONE ordinary group, but must be a real bounded workflow with supported recovery, not a placeholder refusal-only UI. Identify what safely expands later to existing group/private/org/public/bulk/matrices.

Controller public-source follow-up2026-10-23: [Unshare Item as owner](https://developers.arcgis.com/rest/users-groups-and-items/unshare-item-as-item-owner/)
documents a fixed owner-path POST removing specified group IDs, with itemId and
notUnsharedFrom receipt fields. Candidate supported recovery for the narrow
private-item/one-group add is a NEW explicit remove-that-group preview, fresh
owner/group/conflict checks, one durable intent and reobserved owner sharing.
This is a design inference, not a guaranteed rollback or11.4 native proof. A lost
share response must first be rechecked; it must never trigger another share or
automatic unshare. Concurrent external edits, wider audience flags and
collaboration effects still require explicit conflict handling. Rechecking group
GET documentation again did not establish a complete capabilities/membershipAccess
wire contract; absent fields remain unknown. No native transport was added.

Primary sources checked by Codex, PUBLIC DOCUMENTATION ONLY:
https://developers.arcgis.com/rest/users-groups-and-items/user-item-link/
- owner link GET includes sharing.access/groups, described available only to that user. Do not assume admin reads every owner's link.
https://developers.arcgis.com/rest/users-groups-and-items/share-item-as-item-owner/
- fixed owner POST, everyone/org Boolean parameters alter audience, groups semantics need care, confirmItemControl true grants shared-update consent, itemId/notSharedWith receipt not all-or-nothing proof.
https://developers.arcgis.com/rest/users-groups-and-items/share-item-as-group-admin/
- different operation for public/org group admin; caller-owned items act as owner operation. Not an authority/flag-preservation bypass.
https://developers.arcgis.com/rest/users-groups-and-items/group/
- fresh group resource userMembership refers to CALLER. isViewOnly true means owners/managers only, false means members may contribute. Its documented response doesn't list capabilities; absence alone is not proof of ordinary/non-collaboration group.
https://developers.arcgis.com/rest/users-groups-and-items/common-parameters/
- capabilities updateItemControl/distributed; membershipAccess collaboration. Request parameter docs aren't proof every field is returned in11.4.
https://enterprise.arcgis.com/en/portal/11.4/use/share-items.htm
https://enterprise.arcgis.com/en/portal/11.4/use/create-groups.htm
- shared-update grants editing; hosted/map-image/feature exposure can be coupled. Do not assume one item's native receipt makes dependencies work. Search indexing can lag; don't use fuzzy/search omission as authoritative recheck.
Read docs/group-sharing-administration-research.md. Treat primary evidence, inference, unanswered schema/version questions separately. No external fetch through Claude tools; use these provided facts/references and repository source. If exact11.4 read/semantics need more evidence, state precise question for Codex public-doc research. Do not invent native fields, CAS/transaction guarantees or additive semantics.

Challenge at least three approaches. Candidate narrow first slice: caller owns item; authoritative owner link metadata+full sharing groups establish private/no prior groups; choose one group with fresh actual contribution authority and supported type; explicit request everyone=false/org=false/groups=selected/confirmItemControl=false. This avoids replacing old audience only if admitted private/no groups is fully evidenced. Do not accept arbitrary public/org flag reconstruction from highest access. Refuse unsupported hosted/coupled/update/collaboration/uncertain cases. Explain how group classification can be positively established rather than defaulting missing fields to safe. Avoid an unusable feature that refuses all real ordinary groups due undocumented always-missing properties; propose a supported evidence policy if needed without weakening safety. Configuration grants are Console authorization, not fresh native authority.

Required design: cohesive feature-specific OOP clients/services/repositories/models; fixed trusted target/method/path/form-token/TLS/redirect/body cap/timeout boundaries; current/final operator session and fresh native principal/org/privilege/ownership/group checks; explicit Console enabled/read-only/grants; no investigated-subject write identity; CSRF/origin and strict closed request schemas. Minimal privacy-safe before snapshot/fingerprint, dependency impact with bounded/unknown limits, preview expiry and one-time atomic claim, per-item durable intent/fence/exclusion and at-most-one dispatch; cross-worker/restart/alias/concurrent external-edit risks. No native CAS is available: narrow preflight freshness isn't atomic external-Portal isolation; specify exact residual race and conflict handling. Receipt and independently reobserved sharing must be separate; lost/malformed/timeout/cancelled/late/storage/session outcomes must never silently replay or falsely claim untouched/success. Explicit status/recheck workflow and bounded supported recovery with a NEW preview/authority/conflict check, no automatic rollback or permission guessing. Recheck after unknown must not become a new mutation. Retention/caps/private history/audit and migration rollback compatibility must fit existing storage.

UI: keep chosen named user and selected exact item/group across preview; explicit confirmation consumed BEFORE POST; navigation/remount cannot repeat; pending/unknown/status gating and recheck visibly distinct; stale evidence withheld; use existing local group links and lazy chunks/main budget below500kB. Small accessible components and DESIGN tokens. Actual source/synthetic tests and current fixed runners only; no new dependency/framework/server launch. Include meaningful fake-native actual-route scenarios and current/final authority, duplicate/restart/lost reply/race/storage/CSRF/recovery conflicts; Node controller tests without claiming mounted proof.

Concrete minimal source manifest within approved docs/claude-remaining-roadmap-source-scope.md:
- AGENTS, docs/ai-guidance/Development-Instructions.md and applicable Security-Checks.md, DESIGN.md, product specification sections7/10, group-sharing research and item-group-sharing.md.
- backend/app/content/service.py, models.py, sharing.py; access/service.py/evidence.py; clients/sharing.py/access.py/directory.py/observer.py; directory/service.py/mapping.py/models.py; api/content.py, directory.py, operations.py, dependencies.py; auth/connections.py, store.py, browser.py, service.py and relevant auth model/error declarations; core/config.py declarations only (NO real environment/config files).
- Existing governed pattern: inventory/data_validation_service.py, data_validation_store.py, data_validation_dispatch.py, data_validation_models.py, data_validation_authority.py and api/data_validation.py; operations/runtime.py, records.py, policy.py, catalog.py and trace modules only for integration seams; storage/database.py/schema.py, main.py and representative migration source only if needed. Don't copy Data Store default-admin/federation authority into item sharing; native rights differ.
- frontend/src/features/content/ItemDetailPage.tsx, ItemSharingPanel.tsx/item-sharing-query.ts; access/AccessGuidance.tsx and chosen subject/controller/hook files; directory/GroupDetailPage.tsx/GroupDetails.tsx; inventory/DataValidationPanel.tsx, DataValidationPreview.tsx, DataValidationStatus.tsx/data-validation-controller.ts; api/data-validation.ts/item-sharing.ts/session-read.ts and necessary auth session-cache/context/CSRF API seam; existing shared controls/components/styles only when required. frontend/package.json and scripts/backend.py declarations.
- Existing synthetic tests backend/tests/test_content_sharing.py, test_access.py, test_data_validation_api.py, test_data_validation_store.py, test_data_validation_authority.py, test_data_validation_client.py, tests/operations_support.py and necessary synthetic conftest/helpers; frontend/tests/item-sharing-query.test.ts, item-sharing.test.ts and data-validation controller tests as needed.
Exclude protected backend/tests/test_config.py, real env/secrets/credentials/runtime/customer/databases/logs/browser/session/profile/auth data, ignored trees, outside-workspace source and unrelated checkpoints. No live execution or transfer approval inferred from source approval.

Deliver exact alternatives/chosen first useful boundary, admitted/refused native states and evidence gaps, proposed routes/models/state transitions/source-file ownership, safety invariants/recovery/migration/privacy, test/runner manifest and implementation increments. No production edits or fake acceptance. Record all unresolved risks concretely. Codex owns later source scope/challenge/verification records; do not ask the human to approve each increment.
