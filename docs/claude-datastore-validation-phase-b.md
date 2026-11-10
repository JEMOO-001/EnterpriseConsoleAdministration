# Data Store validation: internal Phase B implementation decision

Resume SAME session786bac44-25b6-4398-8294-41c952802e31, exact Opus5.5 High, normal
scoped implementation profile. Revised design79052 TERMINALexit0, complete report
through stdout. Codex independently inspected source/native docs and challenged the
design twice. Implement the cohesive end-to-end BOTH-operation workflow, subject
to the corrections below. No human progression/source gate within approved boundary.
Claude authors every product/test/runner/feature-doc edit; Codex reviews/verifies only.

## Final scope and native facts (no unresolved freeze placeholders)

Fixed configured Server POSTs only: data/validateAllDataItems and
data/items/{root}/{item}/machines/{machine}/validate, token in form body only, no
Portal credential forwarding, redirects/retries/fallback/scheduling or configuration
change. Do not add automatic native POSTs to any inventory/read/collector path.

Implement all five Windows11.4 configured kinds through the documented fixed mapping:
relational→enterpriseDatabases; tile_cache/spatiotemporal/graph→nosqlDatabases;
object→cloudStores. Kind is explicitly OPERATOR DECLARED, not discovered topology.
Windows11.4 primary source documents each path and validation on that path:
https://enterprise.arcgis.com/en/portal/11.4/administer/windows/data-store-function-reference.htm
Do not exclude graph/object indefinitely just because Developer examples are older.
Native compatibility for every kind remains pending; unsupported wire fields stay
unknown. No makePrimary/start/stop/register/delete operation.

Current selection precheck matches exact `/root/item_name` PATH, with a valid unique
ID digest and isManaged exactlyTrue, bounded whole-list conflicts/malformed refusal.
Do NOT require an invented root-specific type string: generic findItems docs do not
define a portable nosql type enum. Ignore unused type/provider fields; this verifies
a current managed registration, NOT ArcGIS Data Store family or machine membership.
Those latter facts must remain operator-declared/unverified, not falsely inferred.
Raw info/items/connection strings never escape the request-local validation boundary.

Literal dotted keys are confirmed: body['datastore.overallhealth'] and each selected
machines row['machine.overallhealth'], NOT nested objects. Closed policy:
- Health: Healthy, HealthyWithWarning, Unhealthy; machine status Started, Stopped.
- Role: PRIMARY, STANDBY, CLUSTER_MEMBER as explicit Console accepted codes. The
  Developer examples show PRIMARY/CLUSTER_MEMBER; Windows11.4 documents standby
  semantics. STANDBY casing is an explicit acceptance policy, not claimed native
  deployment proof; other spellings stay unrecognized pending native acceptance.
- clusterStatus: GREEN/YELLOW/RED; examples are uppercase. Never derive per-node
  role/status/health from cluster status or top-level store health.
- unavailableMachines is a bounded list of STRINGS only as in Developer example3;
  do not accept invented {name} dictionaries. Contradiction/duplicates/malformed or
  over-cap groups withhold selected evidence, not pick a convenient prefix.
- machines[].name and nodes[].name are different documented carriers. A selected
  machine/node must match configuration (explicit casefold Windows-name policy)
  uniquely, or be uniquely reported unavailable. Withhold associated store/cluster
  facts too if no selected association can be established; acknowledgement remains
  separate. Never show a native fact belonging to an unrelated listed machine.
- Missing top-level status is valid in several documented machine-validation shapes;
  keep acknowledgement absent and independently admit valid safely associated facts.
  Do not fabricate a common success-shaped schema. Graph/object can conservatively
  use documented machines evidence where present; unsupported fields stay unknown.
Native docs: https://developers.arcgis.com/rest/enterprise-administration/server/validatedatastore/
All raw machine names, addresses, native messages and extras are discarded; configured
operator labels are explicit display text, not copied native identifiers. Keep native
sample-time unknown; Console request/response timing is observation evidence only.

## Accepted architecture and required safety corrections

Use the revised cohesive service/store/projection/client contracts and small React
workflow. Keep Console grants, fresh native default-admin/organization/owner/unique
registration admission, original-session binding, origin/CSRF and current config
fences. Source witness is current evidence, never an atomic forever guarantee.

Separate authority_current from the final15s wall+monotonic send_fence exactly as
you proposed. Codex accepts your additional finding: a send-lifetime check in the
post-response confirmation would wrongly discard every slow60s validation. Preserve
all post-response authority/session checks while applying the send window ONLY at
send. A late withheld Exchange has NO projectable body: settle unknown through the
private intent receipt; never weaken InventoryClient to obtain it.

Canonical configured admin-site+Portal exclusion is endpoint identity, not proof
different DNS aliases reach different physical machines. Keep full org/registration/
public/admin/operation/selector/ID-digest admission separate, canonical JSON hashing.
Do not reject otherwise valid existing configuration merely because two configured
aliases share an admin base. Their exclusions/spacing must collide. Strict current
native registration ambiguity still refuses authority. Test two actors on one source
and a store-level alias/re-registration collision; use an actual-route rename/drift
case if needed, without impossible simultaneously admitted ambiguous registrations.

Use private claim/intent receipts and irreversible CAS fencing as revised. A stale
unfenced claim shows no recorded intent/outcome unestablished; don't claim permanent
never-sent. All terminal transitions use exact owner/session/digest/state/version.
Intent time means INTENT, send-fence passed means only local send-fence passed, never
remote execution. Native cancellation/timeout/refusal/error/acknowledgement are not
proof all checks ran, remote completion or health. Releasing bounded Console exclusion
doesn't establish remote completion. No result-GET recheck, automatic rerun or fake
rollback; another explicit run always requires a fresh preview and confirmation.

Keep fixed60s validation POST bound (class constant, test-injectable), unchanged12s
old client methods and existing2MiB/gate/TLS/no-cookie boundaries. Any new internal
deadline plumbing must be bounded/private, never accepted through a public method,
form/query/path/body value. Whole route150s, native admission45s, final15s use window.
Validate exact allowed roots and full nontraversal segments before dispatch; plain
str only, no newline/padding/percent/query/fragment/traversal. Include legitimate
Windows underscore names if using an ASCII segment policy: these names are path
selectors, not a new DNS destination. No arbitrary response-derived connection.

Schema0011 after0010, metadata parity, strict read invariants/corruption errors and
all stage timestamps/trace links as revised. Apply failures after claim cannot
restore a sendable preview. Current private owner may read saved status after
relogin/disable/source retirement, without consent/native contact. Trace pruning
can leave a link unavailable; never manufacture a trace association. Use finite
actor/global preview/action bounds and explicit retention. Unresolved work is not
evicted merely to admit another action. Retention/downgrade quiescence policies
must preserve late-send fencing and never assert remote completion. Only temporary
isolated test DBs may be migrated; never the runtime database.

## Concrete implementation/write manifest

New backend inventory files: data_validation_models.py, data_validation_authority.py,
data_validation_projection.py, data_validation_store.py, data_validation_service.py.
Separate writer/factory/private-record modules in this same feature only when their
responsibility actually warrants it; report exact files. Avoid a catch-all service
owning transport, SQL and UI policy or a speculative common action framework.
New api/data_validation.py, migrations/versions/0011_data_validation_actions.py.
Edits backend/app/{core/config.py,inventory/client.py,operations/catalog.py,
operations/runtime.py,storage/schema.py,main.py} and scripts/backend.py only.

New synthetic tests: backend/tests/test_data_validation_{api,authority,projection,
store,models,client}.py as actually justified; don't create empty/padding files.
Existing test_inventory_client.py additions only where needed for shared transport;
existing storage/migration assertions may add new tables/revision expectations ONLY
after preserving all old safety/outcome assertions. No protected test_config.py
read/edit. Necessary existing operations/collector/session helpers are read-only
unless a small additive parameter/handler is justified and exactly reported. No
shared fake framework or test weakening. Every old-test edit will be fully reviewed.

Frontend new api/data-validation.ts; inventory/data-validation-controller.ts,
useDataValidation.ts, DataValidationPanel.tsx, DataValidationPreview.tsx,
DataValidationStatus.tsx (avoid wrappers that have no meaningful role). Edit
InventoryPage.tsx, App.tsx and styles/inventory.css only if needed. Add meaningful
frontend/tests/data-validation*.test.ts using existing Node test runner; actual
requests/state/cancellation/owner/reference/consent invariants, no source-string
assertions or new JSX framework. Any session-cache family registration needed is
allowed narrowly with direct isolation regression; preserve all existing families.

Feature docs: docs/data-store-validation.md, scoped appended Security-Checks and
RUN-DEV.md relevant optional setup only. .env.example relevant section30–54 was
checked by Codex: placeholders only. Append disabled DATA_VALIDATION placeholders
beside the existing logging optional controls; read only the checked relevant
section and your new block, never real environment/recovery/secret stores. Don't
change old logging controls or copy their recovery configuration. All controller/
review/status/roadmap/checkpoint/continuation docs are Codex-owned READ ONLY.

Read-only dependencies stay in the original PhaseA manifest, plus existing narrow
storage/clock/native test helpers and migration/schema-parity tests actually used.
Do not modify logging_* source/tests, sources.py, federation_validation.py or current
read-only Data Store inventory behavior. Any necessary extra source inside approved
boundary must be narrowly task-related and exactly reported; no broader scans.

## Operator experience and meaningful gates

Browse/select by granted configured labels, no pasted native IDs. Options/list mount
reads configuration/private saved history only. Preview shows scope, fanout, declared
kind, one-attempt/timeout/consent and native-work uncertainty in plain language.
Keep small components, existing design tokens, loading/empty/disabled/error/unknown
states, keyboard labels/focus and responsive layout. Hide implementation-only state/
digests/paths behind meaningful evidence; no long security lecture in the main flow.
150s overall wait versus60s POST must be honestly labelled. Saved URL opens status
only; it never restores preview consent. An apply click consumes consent synchronously
before awaits. Dispose/abort/account/source/URL changes withhold late successes and
late401 cannot expire a replacement session. Unknown/refused is never a green verdict.

Prove both fixed native operations and all five configured root mappings with
synthetic peers; actual current/default-admin/source/CSRF/bounds/dispatch-intent/
private-owner/crash/rewind/duplicate/concurrent/cancel/storage/retention/schema cases,
documented response shapes and privacy. Inventory may retain federation GETs but
must NEVER send Data Store POSTs. Keep held tasks released and settled in bounded
finally, retrieve exceptions without masking original failure/cancellation. Don't
claim cancellation-resistant tasks were killed.

Author a fixed data-validation slice in scripts/backend.py: changed/new lint/format
files, test_data_validation*.py and relevant existing inventory-client/collector/
federation, logging-writer/native-authority/API, source-resolution, storage/shielding/
migration, trace/cancellation and session tests. Verify actual filenames first.
Run through installed lean-ctx CLI: python scripts/backend.py check --slice data-validation;
frontend npm test, npm run lint, npm run format:check, npm run build; whitespace.
No overlapping or full backend gate here; consolidated full product checks are later.
No dependency install, direct interpreter/pytest/Ruff/Node-e workaround or browser/
server/fixture startup. Freeze all affected source/tests/runner after passing gates.
Return COMPLETE exact paths, all old-test/helper deltas, decisions/disputes, actual
counts/timings/warnings and native/mounted/full-product pending limits through owned
stdout. Do not use excessive turn budget restating design; implement and verify.

No .runtime artifacts, real.env/secrets/credentials/license/customer/native exports/
runtime/databases/logs/browser/session/profile/auth/ignored/outside-workspace/protected
data. No nested agent/CLI, stage/commit, actual native Portal/Server/DataStore/SQL/
registry/host connections/mutations, deployment/host/security/service changes,
notifications or API-key/paid/reset/extra-credit/model substitution. All prior
tool/command/commit/browser/server denials persist. All execution here is synthetic.
