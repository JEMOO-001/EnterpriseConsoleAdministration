# Governed sharing actions

LOCALLY VERIFIED — 2026-11-14, synthetic proof only. This increment finishes the
sharing-action lifecycle the previews increment left open: one-shot apply of a
saved preview (actual native share/unshare POST), a fresh recheck after dispatch,
supported recovery as a new explicit unshare preview, and the Console UI for the
whole flow. It does not implement fence release, retries, or rollback.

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
item stays fenced. No fence release is implemented: a refused/unknown apply
leaves the item fenced, matching the store's existing design; a fence-release
policy for refused receipts is a separate next step.

## Recheck

Only after an accepted receipt, the live item-sharing read is taken again:
share expects the group present, unshare expects it absent. The outcome is
`verified`/`unverified`/`not_attempted` with a checked-at stamp. A verified
recheck only observed the expected group list at that moment; it does not test
effective user or service access and is never stored as current sharing. A later
read of the same request reports it as unknown again.

## Console UI

`GroupSharingActionsPanel` is lazy-mounted on the item detail page below the
read-only group-sharing panel. It takes the exact group ID and subject username
(the item owner is prefilled), saves a share preview, shows the saved original
with its limitations and expiry, requires a literal confirmation checkbox, then
applies once and shows the native receipt and recheck as separate facts. An
accepted share offers supported recovery; a refresh button re-reads the saved
record. Signed-out users see the sign-in prompt; loading, empty, error and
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
