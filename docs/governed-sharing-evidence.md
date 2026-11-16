# Governed sharing evidence foundation

Source-backed NEXT design09:11UTC: governed-sharing-impact-dispatch-plan.md.
DESIGN ONLY; no corresponding impact/action/schema/API/UI/proof is claimed.

CURRENT2026-10-25 08:53UTC: strict native JSON for the internal sharing reader
and default-disabled exact Console permissions are implemented/local-green.
See the current strict-wire/permission report below; older prerequisite proof is
historical. No sharing route/UI/POST/durable writer/native compatibility proof.

CODEX DIRECT,2026-10-25. The older Claude design header is suspended: no Claude/
subagent dispatch. This is a bounded prerequisite increment, NOT a delivered
sharing writer, Console permission grant, dependency impact preview or live proof.

Changed manifest for this increment:
- backend/app/content/sharing_evidence.py (new private strict projections)
- backend/app/content/sharing_authority.py (new repeated fixed-GET evidence and freshness fence)
- backend/tests/test_sharing_authority.py (synthetic peers/real SessionStore)
- scripts/backend.py (fixed item-sharing-authority format/check slice)
- docs/governed-sharing-evidence.md
- docs/claude-governed-group-sharing-design.md (header override)
- docs/continuation.md, docs/roadmap.md, docs/implementation-status.md
- docs/ai-guidance/Security-Checks.md

Read-only source: existing clients/sharing.py, observer.py, inventory/client.py/
targets.py/data_validation_authority.py/data_validation_dispatch.py, auth/
connections.py, content/sharing.py, api/data_validation.py, core/clock.py/
config.py declarations, operations/catalog.py/records.py, test_inventory_client.py,
test_data_validation_client.py, the prepared group-sharing research and current
project guidance/full specification. Protected test_config.py SOURCE, real config/
secrets/runtime/customer/database/log/browser/session/auth/ignored/outside source,
artifacts, live/native operations and denied tools/commits remain excluded.

## Strict-wire increment manifest —2026-10-25

Task-necessary changes: backend/app/clients/sharing.py (opt-in strict bounded JSON),
backend/app/inventory/client.py (preserved opt-in through request-local clones),
backend/app/content/sharing_authority.py (fixed strict reads),
backend/tests/test_sharing_authority.py, scripts/backend.py and this feature doc/
continuation/roadmap/implementation-status/security records. No protected source,
real config/runtime data, live Portal, new endpoint/UI/POST or authority fallback.

Additional current manifest: backend/app/content/sharing_permissions.py,
backend/app/core/config.py DECLARATIONS ONLY, backend/tests/test_group_sharing_permissions.py.
Settings tests use an init-only source subclass, no real environment/config reads.
Protected test_config.py may execute ONLY through the fixed runner, never source inspection.

## Public documentation and unresolved wire evidence

[Owner link](https://developers.arcgis.com/rest/users-groups-and-items/user-item-link/)
describes owner-only access and full sharing groups. Its response syntax wraps
item+sharing, while its example is flat and omits sharing. Use only an explicit
coherent wrapped item+sharing result for this prerequisite; no fallback to search
or caller-visible group buckets. Missing/inconsistent layouts are unverified.

[Owner share](https://developers.arcgis.com/rest/users-groups-and-items/share-item-as-item-owner/)
supports a fixed owner POST with group/audience parameters and separate refusal
receipt. A proposed private/no-groups start avoids reconstructing existing broader
flags. Its update-control parameter is an extra guard, not positive ordinary-group
classification or a transaction guarantee.

[Group GET](https://developers.arcgis.com/rest/users-groups-and-items/group/)
documents contribution settings and caller membership but omits capabilities and
membership-access response fields. [Common group parameters](https://developers.arcgis.com/rest/users-groups-and-items/common-parameters/)
define update-control/distributed capabilities and membership scope, but are write
parameter documentation. [Official R-Bridge examples](https://developers.arcgis.com/r-bridge/portal/users-groups/)
show these columns with missing values in some ordinary groups; they do NOT prove
the raw11.4 JSON wire. Require positively present empty capabilities, org-only
membership, mutable group, no administrative designation and exact caller
contribution evidence. Missing is unverified, not ordinary or permission denied.
The exact11.4 native field availability remains acceptance work.

[11.4 sharing](https://enterprise.arcgis.com/en/portal/11.4/use/share-items.htm)
and [group creation](https://enterprise.arcgis.com/en/portal/11.4/use/create-groups.htm)
describe update authority and coupled service exposure. Restrict this evidence
candidate to a caller-owned private item of a governed-sharing type (Web Map,
Web Mapping Application, Feature Service, Map Service, Image Service, Vector
Tile Service — see the 2026-11-16 layer-sharing extension; hosted service
items are admitted since the 2026-11-16 hosted-services addendum below, and
only "distributed collaboration" items still fail that exclusion); do not mutate
dependencies or infer named-user service access from a group.

Alternatives: broad highest-access reconstruction risks wider flags; search/group
buckets cannot prove a complete owner ACL; selected owner-link plus explicit
group evidence is the conservative useful starting subset. Absent fields must
not be fabricated from tags, naming, search omission or configuration attestations.

## Implemented bounded prerequisite and unfinished writer

Read organization, current principal, exact owner link and chosen group TWICE
under shared native gate/TLS/token/size/session/observer boundaries; at most8GETs.
Strict bounded projections must agree. Freshness uses wall+monotonic time and
current/final authority; it is not external-Portal CAS or authorization to write.
No route/UI/POST/schema or durable request is added by this prerequisite.

The original foundation used the existing shared decoder. The current strict-wire
report below supersedes that limitation with an opt-in decoder and declared Console
policy. Exact11.4 field availability/current compatibility, policy integration and
complete dependency impact remain separate unfinished duties. A candidate projection
or configured policy object is not permission to dispatch; no writer is installed.

Next: integrate the explicit default-disabled Console policy, dependency impact
and named-user context, durable preview/claim/intent/item exclusion, one fixed native dispatch,
separate receipt versus observed state, conservative unresolved fence and NEW
explicit supported unshare recovery. Source evidence alone cannot enable these.
No guaranteed rollback or automatic replay; no native execution authorization.

## Current strict-wire and permission report —2026-10-25 08:53UTC

Opt-in strict UTF-8 JSON decoding now rejects duplicate keys (including escaped
equivalents and nested properties), non-JSON numeric constants and overflow to
nonfinite floats. Finite unused native numbers remain usable. The sharing reader
always opts in; InventoryClient confirmation clones preserve the selected mode.
Existing callers default to their previous decoder; no request/gate/body/timeout/
source/native permission increase. No new endpoint/POST is installed.

Backend declarations:

- group_sharing_enabled defaults false.
- group_sharing_read_only defaults true, specific to this future group workflow,
  not a new Console-wide read-only control.
- group_sharing_grants defaults empty, <=256 exact Portal+case-sensitive operator+
  item+group+share/unshare records. Each operation needs its own explicit grant.
  Values are hidden from Settings export/repr; no wildcard/role inheritance.

Canonical alias duplicates, foreign Portal scopes and malformed/extra keys refuse.
An immutable configuration fingerprint includes switches and all exact grants;
future preview/claim/final dispatch must obtain CURRENT policy and compare it,
not trust the saved policy object. Native ownership/capability evidence remains
separate. Declaring/enabling these flags alone exposes no action and grants no
native rights. Reads/status recovery must remain possible when new writes are off.

ACTUAL pre-correction owned ctx_shell/cell762 red:3failed/49passed/1.45s. The
organization, principal-disabled and group-capabilities duplicate-key bodies were
accepted by the older reader. maxfail3 stopped before escaped-key/NaN/overflow/
finite/clone cases; no unexecuted red claims. Corrected opt-in decoder plus first
combined wire check/cell764:255passed/12.19s/Ruff7. Added clone/default preservation
and new configured-policy tests; a new test-helper keyword override was corrected
during source review BEFORE tests, no failed-check claim.

FINAL owned ctx_shell/cell771:270passed/12.49s/Ruff10, formatter2files/8unchanged.
Init-only Settings with _env_file=None, synthetic values/MockTransport and real
SessionStore only. Existing decoder default and nested strict clone, native raw
duplicate/escaped/nonfinite refusal, finite metadata, mode/grant/case/tenant/item/
group/operation boundaries, explicit unshare, hidden exports, fingerprint ordering/
mode changes, canonical duplicate and <=256 declaration cap pass.257 grant rows
are configuration bound fixtures, not native authorizations/actions. No old test
assertion changed; complete new/changed production/test/runner diffs self-reviewed,
not independent acceptance. The fixed runner contains a test_config.py pattern;
its source was NOT inspected and no separate collection count is claimed.

No native version/field availability, dependency impact, durable claim/intent/
dispatch, route/UI/recheck/recovery or actual-grant deployment proof. Earlier248/
255/270 slices overlap, NEVER sum. Prior465Node/build (main497.04kB/Alerts193.26kB/
reverse28.79kB),387notice and491reference proof are retained historical results,
not rerun or a new consolidated acceptance. The shared default parser behavior is
preserved; broad consumers are not independently reaccepted here. All denials,
including consent-effect removal, remain. No real config, native target, host,
browser/server/fixture launch, external send, Claude/subagent or denied commit.

NEXT meaningful dependency/named-user impact preview plus bounded durable intent/
item exclusion and the single fixed owner dispatch contract with fresh final
native/current Console authority. Native11.4 field availability still requires
honest compatibility handling; do not invent fields, widen audience, assume missing
ordinary-group properties safe, or block unrelated local work on live setup.

## Verification and precise limits —2026-10-25 08:31UTC

Implemented: private strict snapshot projections plus SharingEvidenceReader using
the existing session-bound InventoryClient. Two ordered organization/principal/
owner-link/group passes, <=8fixedGETs, existing shared gate/TLS/body/token/observer
rules. Require exact current owner, explicit shareToGroup privilege, private/no-
group wrapped owner snapshot and positively present conservative group facts.
Support only governed-sharing-type candidates (Web Map, Web Mapping Application,
Feature Service, Map Service, Image Service, Vector Tile Service); reject protected,
classified/designated/distributed-collaboration candidates. Hosted service items
are admitted since the 2026-11-16 hosted-services addendum in
docs/group-sharing-actions.md. Names/role membership retain exact case.
Missing/foreign/unreadable/special or conflicting facts are Unverified, not denied.
15-second wall+monotonic freshness starts BEFORE first read;20-second cooperative
observation budget; stale evidence cannot revive after clock reversal. Matching
two reads is not external-Portal isolation/CAS.

No endpoint/UI/service registration, POST, configuration grant, schema, storage,
dependency traversal or native version check was added. This is a tested internal
prerequisite, NOT usable governed sharing or permission to apply. Full native wire
availability, duplicate-key handling and version/capability admission remain
unfinished. Existing read/write workflows and old test assertions were not changed.

Three CLI-compression formatter invocations produced no stdout and were manually
interrupted (owned75386,97575,35056 exit1). No formatter/test result was inferred
from those attempts and no artifact was recovered. The preferred lean-ctx ctx_shell
then ran the SAME fixed format runner successfully:3newfiles reformatted/3old
unchanged. This was an execution hang, not an automatic approval rejection.
First owned check/cell750:245passed/12.38s/Ruff6. Added an actually exercised
inconsistent-owner branch plus native498/gateway503 and flat-owner-link cases;
final formatter1reformatted/5unchanged. FINAL owned ctx_shell/cell753 completed:
248passed/12.27s/Ruff6. No old-production red claim for new source.

50new synthetic reader cases plus existing inventory/client/content-sharing
regressions. MockTransport only with real SessionStore, no local/network server.
Eight exact reads/no POST/extra target/URL contact, cookie exclusion/form-body
absence, raw secret/address omission, principal/group/item changes, Unknown versus
auth rejection, case/Portal/unsafe selection, owner/view-only contribution,
scalar/integer bounds, last-read sign-out/fence revocation, gate wait, monotonic/
wall expiry/backward/NaN, genuine own deadline versus unrelated raw TimeoutError
and cancellation are exercised. These are not actual new API-route/CSRF/grant/
database claim/dispatch/restart/recovery tests. Full new production/test/runner
diffs self-reviewed; self-review is not independent acceptance.

Frontend untouched: prior465/1980.3293ms and quality/build proof retained without
settled rerun; prior387notice/255.43s and491reference/89.22s retained. Slices overlap,
never sum. Existing certificate consent-effect removal denial remains untouched.
Independent/mounted/native/consolidated/full-product/deployment acceptance pending.

Next implement the operation-specific strict wire reader/version-candidate checks,
then default-disabled explicit Console grants and a meaningful dependency/named-
user impact preview before durable claim/intent/exclusion/single dispatch/audit/
explicit recheck/recovery. Retain Unknown fences through restart and storage loss;
do not infer that matching desired sharing establishes which actor caused it.
No automatic share replay/unshare or guaranteed rollback. Additional roadmap6–13
work remains; no native setup or relatedItems transport guessing blocks unrelated
local implementation.
