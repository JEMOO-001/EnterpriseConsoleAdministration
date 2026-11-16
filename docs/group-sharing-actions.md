# Governed sharing actions

LOCALLY VERIFIED — 2026-11-15, synthetic proof only. This increment finishes the
sharing-action lifecycle the previews increment left open: one-shot apply of a
saved preview (actual native share/unshare POST), a fresh recheck after dispatch,
supported recovery as a new explicit unshare preview, and the Console UI for the
whole flow. It does not implement retries or rollback. Fence release on a
completed accepted unshare was added 2026-11-16 (see the addendum below); a
refused/unknown apply still leaves the item fenced.

Direct unshare preview (2026-11-15): the live Portal 11.4 test on 2026-11-15
proved share works end to end (Sample Web Map shared with Sample Group, Portal
replied accepted, recheck verified), but the unshare half could not even save a
preview: the evidence reader only accepted items with no groups shared yet, and
the preview service hardcoded every original to operation "share". A direct
unshare preview now exists alongside the recovery path: `POST
/api/group-sharing/previews` accepts `operation` ("share" default, "unshare"),
the evidence candidate for unshare is an owner item shared with exactly the
selected group and no other group, the impact report carries
`observed_item_sharing` "shared" for that case, and the saved original is
operation "unshare" with `before_groups=(group_id,)` and `recovery_of` empty.
At claim time a direct unshare occupies the reserved recovery row of the
completed accepted share for the same item and group, so the one-shot apply,
fence and receipt rules are unchanged; the recovery endpoint is unchanged and
still builds its unshare preview from a completed accepted share. No live
Portal dispatch was executed from this machine for the fix; live retest by
the maintainer on localhost is still pending.

Minimal changed manifest: new backend/app/content/sharing_dispatch.py and
backend/tests/test_group_sharing_actions.py; existing
backend/app/inventory/client.py, app/content/sharing_authority.py,
app/content/sharing_impact.py, app/content/sharing_preview_models.py,
app/content/sharing_previews.py, app/api/group_sharing.py,
app/operations/catalog.py, scripts/backend.py,
backend/tests/test_group_sharing_previews.py; new
frontend/src/api/group-sharing.ts,
frontend/src/features/content/GroupSharingActionsPanel.tsx,
frontend/tests/group-sharing-actions.test.ts; existing
frontend/src/features/content/ItemDetailPage.tsx; this feature document and the
current status header. No schema, migration, retention, budget, actual
configuration or dependency change.

## Implemented API

- `POST /api/group-sharing/requests/{id}/apply`: Changer origin/CSRF/session and
  closed-body boundary. The body must be exactly `{"confirmed": true}`; any other
  shape, a missing body, or an extra field is refused with no native POST. The
  saved record must still be a preview with a matching policy fingerprint and the
  exact grant for its operation; fresh evidence is re-read and must match the
  original evidence reference (share) or still list the group (unshare). The store
  claims the record, commits authorized intent inside the dispatch hook, runs a
  synchronous final fence immediately before the single native POST, and settles
  the projected receipt privately. A consumed record cannot be applied again.
- `POST /api/group-sharing/requests/{id}/recovery`: Changer origin/CSRF/session;
  any non-empty body is refused. Requires a completed, accepted share, the exact
  unshare grant, and the group still observed through the item-sharing read. It
  saves a new unshare preview (`before_groups=(group_id,)`,
  `recovery_of=parent.id`) under the same storage rules; it is not rollback and
  does not undo external edits.
- `GET /api/group-sharing/requests/{id}` and history are unchanged; a fresh
  preview now reports `apply_available` true, and claimed/completed/unknown
  records report it false. `SharingRequestView` keeps the fixed `false`
  `consent_restored`/`sharing_state_verified`/`effective_access_tested`.

## Native transport

One fixed POST per apply through the existing `InventoryClient` send path, token
in the body only, `portal_credential=True`, template
`sharing/rest/content/users/{userName}/items/{itemId}/share|unshare`. Share sends
`everyone=false&org=false&groups=<single exact group>&confirmItemControl=false`;
unshare sends `groups=<single exact group>` only. The shape follows the public
ArcGIS REST share/unshare item documentation; no live Portal 11.4 dispatch was
executed from this machine. The receipt is projected accepted/refused/unknown: a
group listed in `notSharedWith`/`notUnsharedFrom`, or an explicit Portal
NOT_VISIBLE/ARCGIS_ERROR, is a refusal; a timeout, connection failure, invalid
response, withheld response or cancellation is unknown. A refused or unknown
receipt never retries and never replays; the record keeps its receipt and the
item stays fenced. A completed accepted unshare releases the fence in the same
transaction as its receipt (see the 2026-11-16 addendum below); a fence-release
policy for refused receipts is a separate next step.

## Recheck

Only after an accepted receipt, the live item-sharing read is taken again:
share expects the group present, unshare expects it absent. The outcome is
`verified`/`unverified`/`not_attempted` with a checked-at stamp. A verified
recheck only observed the expected group list at that moment; it does not test
effective user or service access and is never stored as current sharing. A later
read of the same request reports it as unknown again.

## Fence release on a completed accepted unshare (2026-11-16)

Live apply failure 2026-11-16 09:49–09:50 EET (see
`~/workspace/eca-muse/apply-failure-2026-11-16.md`): a share apply failed with
`GROUP_SHARING_ITEM_FENCED` because the fence from the 2026-11-15 share (11:51)
+ unshare (15:07) cycle was never released — the unshare claim only moved the
fence, and `complete()` never deleted one, so the item could never be shared
again. The fix:

- `GroupSharingActionStore.complete()` deletes the item fence in the same
  transaction when an unshare completes with receipt "accepted". Never on
  "refused"/"unknown", and an accepted share keeps its fence so its reserved
  recovery remains claimable. No schema change; fences are runtime data.
- A share preview for a fenced item is refused at preview time with
  `GROUP_SHARING_ITEM_FENCED` (409) and a clear message, before any Portal
  evidence read, instead of saving a preview that can never apply. The refusal
  is distinct from `GROUP_SHARING_EVIDENCE_UNVERIFIED`. Unshare previews are
  not gated: the fence must exist for a recovery or direct unshare to claim.
- Already-stuck items: a fence whose owning action is already a completed
  accepted unshare is stale and is released by the next share preview check or
  share claim, in the same transaction. the maintainer's local database already holds
  such a stale fence for Sample Web Map from the 2026-11-15 cycle; after
  pulling this fix and restarting the backend, the next share preview releases
  it automatically — no hand-deleted database row and no further unshare is
  needed. If the item is shared again and unshared again, the new cycle
  releases its fence the same way.

Tests: store full-cycle test (share → accepted → unshare → accepted → new
share succeeds, with the preview gate refusing while the share is outstanding),
a stale-fence test that rebuilds the pre-fix database state by re-inserting the
fence row and proves both the preview gate and the claim release it, a
preview-API test that a fenced share preview is refused with no Portal reads
while an unshare preview still reaches the evidence reads, and an actions-API
test that runs the full share → unshare → share-again cycle end to end. The
existing fence tests are unchanged in behaviour: a fence still blocks a
concurrent claim while an action is open, and refused/unknown receipts still
never release one. The two actions-API tests that asserted a fence survives an
accepted unshare now assert it is released, and the store capacity test's
final count drops from 1 fence to 0 after its accepted recovery unshare.

## Console UI

`GroupSharingActionsPanel` is lazy-mounted on the item detail page below the
read-only group-sharing panel. It takes the exact group ID and subject username
(the item owner is prefilled) and an operation selector (Share / Unshare),
saves the selected preview, shows the saved original with its limitations and
expiry, requires a literal confirmation checkbox, then applies once and shows
the native receipt and recheck as separate facts. An accepted share offers
supported recovery; a refresh button re-reads the saved record. Signed-out users see the sign-in prompt; loading, empty, error and
unavailable states are explicit, and an unverified outcome is never shown as
verified. The API module validates every response strictly (closed shapes, exact
IDs, bounded dependencies, honest timestamps) and sends the CSRF token exactly
like the existing sign-in mutation; a 401 expires the session.

## Executed synthetic proof and limits

Backend `test_group_sharing_actions.py` + `test_group_sharing_previews.py`:
41 passed in 19.96s with real SessionStore/ASGI/migrated SQLite and a fake
Portal peer that answers the documented share/unshare receipts and flips the
observed group list on success. The tests assert the exact POST form fields and
exactly one POST, literal-confirmation refusal (422, plus 415 for a missing JSON
body, matching the existing media-type guard), policy-change refusal, native
refusal and failure projection, 404/403 boundaries, no second POST on re-apply,
and the full recovery path (share, recovery preview, unshare apply) with final
counts. One test expectation was corrected during this increment: a missing JSON
body returns 415 from the existing guard, not 422; no production behavior was
changed for it.

Direct unshare proof (2026-11-15): sharing slices
`test_sharing_authority.py`, `test_group_sharing_previews.py`,
`test_group_sharing_actions.py`, `test_group_sharing_impact.py`,
`test_group_sharing_store.py`: 159 passed in 166.12s (146 before this fix; 13
new). New coverage: unshare evidence accepts an item shared with exactly the
target group (access "shared" or "private") and refuses any other observed
group list; unshare preview saves with `before_groups=(group_id,)` and
`requested_groups=[]`, share preview on an already-shared item and unshare
preview on an unshared item both refuse with
`GROUP_SHARING_EVIDENCE_UNVERIFIED` and save nothing; the direct unshare
applies once after an accepted share (one unshare POST, accepted receipt,
verified recheck, no second POST on re-apply); the impact report carries
`observed_item_sharing` "shared" for an unshare candidate. Frontend `npm
test`: 472 passed, 0 failed (471 before; 1 new unshare-operation test).
`ruff format --check` and `ruff check` clean on the changed files.

Full `group-sharing-impact` slice: 342 passed, 92.40s. 37 failures remain, all in
`tests/test_auth.py` and `tests/test_dependency_sharing.py`, and all 37 reproduce
identically on a pristine main copy in this Linux VM: the sandbox sets
`https_proxy` and httpx rejects the fake Portal IPv6 URLs (`Invalid port:
':1]'`). They are environment failures, not regressions from this increment.
No production source or test in the sharing files fails. The slice was not
re-run after the final unchanged documentation edit.

Frontend `npm test`: 471 passed, 0 failed (6 new group-sharing action tests).
`tsc -b` clean, `vite build` succeeds, `oxlint` 0 errors with 1 pre-existing
warning in untouched `src/features/alerts/CertificateNoticePreview.tsx`,
`prettier --check` clean on the changed files.

`ruff format --check` is clean on every file this increment changed. `ruff
check` on those files reports 2 import-order (I001) findings in
`backend/app/inventory/client.py` and `backend/app/operations/catalog.py`; both
fail identically on pristine main with the pinned ruff 0.16.10 in this Linux
environment (no imports were added to either file), and `scripts/backend.py`
carries the same pre-existing format state. They are left untouched rather than
reformatted, so the diff stays focused on the increment.

Self-review only; independent review, mounted UI checks in a real browser,
optional PostgreSQL, consolidated/product/deployment acceptance and real Portal
11.4 verification remain pending. See docs/group-sharing-previews.md and
docs/implementation-status.md.

## Addendum — layer/service sharing (2026-11-16, synthetic verification only)

Sharing a Web Map now also shares its feature layers and map image services
through the Console, and sharing an app shares its web maps and layers: the
governed-sharing type allowlist grew from {Web Map, Web Mapping Application}
to also include Feature Service, Map Service, Image Service and Vector Tile
Service. The allowlist lives in exactly one place,
`GOVERNED_SHARING_ITEM_TYPES` in
`backend/app/content/sharing_evidence.py`; the evidence check, the
preview/action Pydantic models (`GovernedSharingItemType`, derived from the
same tuple), the impact inspection and the dependency plan all use it, and no
second hardcoded copy of the old pair remains.

Nothing else about safety changed. A service item must still be owned by the
signed-in actor, private with no groups shared yet, `itemControl` admin, not
protected, with an exact share AND unshare grant, verified repeated evidence,
and the subject must equal the signed-in actor. The native dispatch is the
same fixed owner share/unshare POST for every item type, and the per-item
flow is unchanged: saved preview (Before/After) → one literal confirmation →
one apply → fresh recheck, with the per-item fence and the 20-previews/min
session limit. The apply path still takes a fresh evidence snapshot before
claim when the preview is older than the 15-second freshness fence
(fix-all #31); that behaviour is untouched.

The dependency plan (`GET /api/group-sharing/dependencies`, added by this
increment — the route was missing even though the UI and its test already
called it) no longer marks those four service types `unsupported_type`.
A row marked `share` still goes through its own per-item preview → confirm →
apply → recheck; the plan itself shares nothing. The Sharing screen's
"Share with dependencies" batch already drove that per-item path, so no
batch logic changed.

Still blocked, with reasons:

- Scene Service, WMS, WFS, Web Scene, Web Experience, Dashboard, StoryMap
  and every other type: plan reason `unsupported_type`, preview refused with
  `GROUP_SHARING_EVIDENCE_UNVERIFIED`. Share those in Portal itself.
- Hosted services: admitted since 2026-11-16 (see the addendum below). A
  hosted Feature Service now goes through exactly the same governed path as
  a referenced one — same type allowlist, owner, subject, admin control,
  private/no-groups, not protected, exact grants, verified evidence,
  preview → confirm → apply → recheck, per-item fence. The plan marks a
  hosted layer `share`; its own per-item preview is the check that decides.
  Only `typeKeywords` containing "distributed collaboration" still fail
  evidence: those items are shared via collaboration, a different mechanism.
- A service referenced only by URL (no Portal item) stays an
  `external_reference` row, exactly as before.

Grants: no new grant dimension and no new `.env` switch. Grants are already
per (portal, username, item, group, operation) and type-agnostic, so each
layer item needs its own exact share AND unshare grant, appended to the
existing `CONSOLE_GROUP_SHARING_GRANTS` JSON array in the local `.env`
(restart the backend afterwards). For a layer with item ID
`<layer-item-id>` shared with the Sample Group group:

```text
CONSOLE_GROUP_SHARING_GRANTS=[...existing grants...,
  {"portal_url": "https://portal.example.com/portal", "username": "portal.admin", "item_id": "<layer-item-id>", "group_id": "ffb2221e20354674a9b96c41362d9dc9", "operation": "share"},
  {"portal_url": "https://portal.example.com/portal", "username": "portal.admin", "item_id": "<layer-item-id>", "group_id": "ffb2221e20354674a9b96c41362d9dc9", "operation": "unshare"}]
```

Use the layer's real item ID from the Console picker (Copy ID); one such
pair per layer item. The frontend item-type checks
(`frontend/src/api/group-sharing.ts`, `dependency-sharing.ts`) accept the
four new types; the "Share with dependencies" batch flow is unchanged.

Verification (synthetic, mocked Portal peers only; no live Portal change):
`test_sharing_authority.py` proves each of the six types is a verified
candidate and that hosted services and Scene Service still fail evidence;
`test_group_sharing_dependencies.py` proves the plan marks Feature/Map/Image/
Vector Tile rows `share` and Scene Service `unsupported_type`, and that the
plan route now answers 200; `backend/tests/test_group_sharing_layers.py`
(new) proves a Feature Service shares, unshares and shares again end to end
through the real Console fixture (accepted receipts, verified rechecks, one
fixed POST per apply), a Map Service previews, the plan marks a web map's
layer `share` and the per-item path then applies it, and the safety refusals
(foreign owner, protected, non-admin, wrong subject, missing grant,
unsupported type, hosted service) still hold. Live Portal 11.4 retest by
the maintainer on localhost is still pending, and hosted layers will need the Portal
itself (or a separate decision on the hosted exclusion) until then.

## Addendum — hosted services admitted (2026-11-16, synthetic verification only)

the maintainer approved this at 14:54 EET on 2026-11-16 ("Yes, allow hosted services
too"). This supersedes the hosted paragraphs of the layer-sharing addendum
above: the separate policy decision it was waiting for has now been made.

What changed: `owned_private_item` in
`backend/app/content/sharing_evidence.py` no longer rejects `typeKeywords`
"hosted" or "Hosted Service". A hosted service item now goes through exactly
the same governed path as a referenced one — same type allowlist
`GOVERNED_SHARING_ITEM_TYPES`, owner = signed-in actor, subject = signed-in
actor, `itemControl` admin, private with no groups yet, not protected, exact
share AND unshare grants, verified evidence, preview Before/After → confirm →
apply once → recheck, per-item fence, 20-previews/min session limit. No other
safety rule was loosened, and no new evidence field was needed: a hosted
service returns the same Portal item fields as a referenced one, and a missing
required field still fails as unverified, never as passed. The dependency
plan already marked hosted layers `share` (it cannot see `typeKeywords`); its
limitations line now says so instead of warning that the preview will fail.

What stays blocked: `typeKeywords` containing "distributed collaboration"
still fail evidence — those items are shared via collaboration, a different
mechanism, and the exclusion was deliberately kept. Scene Service, WMS, WFS,
Web Scene, Web Experience, Dashboard, StoryMap and every other non-allowlisted
type still fail evidence with `GROUP_SHARING_EVIDENCE_UNVERIFIED`.

Verification (synthetic, mocked Portal peers only; no live Portal change):
`test_sharing_authority.py` now proves hosted Feature/Map/Image Service items
are verified candidates and that "distributed collaboration" items still fail;
`backend/tests/test_group_sharing_layers.py` proves a hosted Feature Service
shares, unshares and shares again end to end through the real Console fixture,
that a hosted service with a foreign owner / protected / non-admin / wrong
subject / missing grant is still refused, and that the dependency plan marks a
hosted layer `share`. Live Portal 11.4 retest by the maintainer on localhost is still
pending.

## Addendum — in-Console approval replaces the per-item .env edit (2026-11-16, synthetic verification only)

the maintainer approved this at 16:10 EET on 2026-11-16: sharing no longer needs a
`.env` edit per item. The confirm tick in the Console IS the approval.

How it works: on the Sharing screen, Step 3 shows an approval tick once an
item and a group are picked — "I approve sharing this item with this group,
and unsharing it again if needed". Ticking it and saving the preview records
the approval in the Console's own database (new table
`group_sharing_approvals`, migration `0033_group_sharing_approvals`); no
backend restart is needed for it to take effect. The dependency batch works
the same way: its combined confirm screen lists every item and records one
approval per item first, then each item runs its own preview → confirm →
apply → recheck. Approving the root map never approves its layers.

One approval covers exactly one (portal, username, item, group, operation)
tuple — the same scope as one `CONSOLE_GROUP_SHARING_GRANTS` line. Share and
unshare are separate records: a share approval never authorizes an unshare,
and an approval for a different item, group, username, or Portal is refused
with `GROUP_SHARING_NOT_GRANTED`. The approval tick records the share AND
unshare pair as two records, because a governed preview has always required
both legs (the unshare leg is the recovery capacity for the share) and the
`.env` workflow always wrote the pair. Confirming an apply also records that
operation's own approval, so a change confirmed once stays approved for its
tuple afterwards. Each record stores who (the signed-in username), when, the
full tuple, and the preview/request id it is attached to where one exists.

Revoke: the Sharing screen lists every approval (item and group name where
known, operation, who, when) with a Revoke button per approval
(`POST /api/group-sharing/approvals/{id}/revoke`). Revoking blocks further
previews and applies for that tuple at once — including an apply for a preview
saved before the revocation, whose policy fingerprint no longer matches — and
never touches Portal sharing state. Approving again creates a fresh record;
the revoked row stays as the audit record.

What did NOT change: `.env` grants keep working unchanged — the grant check
accepts either a `.env` grant or a live in-Console approval for the same exact
tuple. All safety rules are unchanged: owner = signed-in actor, subject =
signed-in actor, `itemControl` admin, private with no groups yet, not
protected, verified evidence, preview Before/After → confirm → apply once →
recheck, per-item fence, 20-previews/min session limit, governed types (Web
Map, Web Mapping Application, Feature Service, Map Service, Image Service,
Vector Tile Service, hosted admitted). An approval never bypasses evidence,
ownership, or the fence — it only replaces the static `.env` grant check.
The dependency plan marks a row `not_granted` until a grant or an approval
covers both its legs; the batch confirm is what approves those rows.

Verification (synthetic, mocked Portal peers only; no live Portal change):
`backend/tests/test_group_sharing_approvals.py` (new, 11 tests) proves an
approval pair unlocks a preview and apply with no `.env` grants, a `.env`
grant still works with no approval, approvals for a different item / group /
operation / username / Portal are refused, a revoked approval blocks the next
preview at once and re-approving restores it, confirming records the approval,
an approval does not bypass evidence or the fence, and a root approval does
not approve a layer (the plan keeps the layer `not_granted` until its own
pair is recorded). Live Portal 11.4 retest by the maintainer on localhost is still
pending.
