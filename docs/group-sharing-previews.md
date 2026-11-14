# Governed sharing previews

LOCALLY VERIFIED — 2026-11-11 07:47 UTC, Codex direct. This increment connects the existing
strict inspection and storage to current exact Console grants and an owned,
CSRF-protected preview API. It does not implement native share/unshare dispatch.

Minimal changed manifest: new backend/app/content/sharing_preview_models.py,
sharing_previews.py and backend/app/api/group_sharing.py; existing
content/sharing_impact.py, auth/connections.py, main.py, operations/catalog.py,
scripts/backend.py; new backend/tests/test_group_sharing_previews.py; this feature
document and current continuation/status/security headers. Actual SessionStore,
configured policy, stored originals and synthetic helper source are read-only
dependencies. No protected test_config.py source or real configuration/runtime data.

Preview persistence must use the SAME inspection's candidate and freshness callback,
exact current share AND unshare grants, current Portal/origin/operator/session, and
final checks after storage AND trace waits. Owner-only storage reads remain
available after disable/new sign-in. Public originals omit private session/policy/
evidence references and raw dependency URLs. No consent or action is restored by
reading a record. No live Portal/configuration change or native version acceptance.

## Implemented API

- `POST /api/group-sharing/previews`: one canonical item ID, group ID and subject
  username; existing Changer origin/CSRF/session and closed-body boundary. It saves
  an immutable primary-share preview under the current exact share AND unshare
  grants. Missing either grant refuses before Portal reads. No request body can
  select an operation, grant, source, actor, session, or confirmation flag.
- `GET /api/group-sharing/requests/{id}`: current/final owner-only storage read of
  a known preview or accepted request. It survives feature disable/new sign-in,
  makes no Portal read and does not extend session activity or restore consent.
- `GET /api/group-sharing/requests?start=0`: explicit20-position consumed-request
  pages through180, with existing limited/empty continuation. Open previews are
  inspectable by known ID; they are not listed as accepted requests.

The public projection keeps the proposed groups, selected subject's reported
membership, bounded dependency facts and original timestamps. Raw addresses and
private policy/evidence/session witnesses are omitted. Opaque URL reference keys
become stable64-hex digests without contacting their destinations. The same8fixed
native authority GETs are reused; there is no extra independent native observation.

After storage AND trace waits, the original native freshness callback and current
policy fingerprint/owner/session/Portal/origin are checked again. A late withheld
response can leave a saved historical preview; it does not promise rollback of an
already committed Console preview. No native sharing request was sent. Views fix
apply_available/consent_restored/sharing_state_verified/effective_access_tested to
false. Claimed/intent/unknown records project Unknown; a known native receipt is a
receipt observation only, never current sharing, effective access, health or cause.

Factory composition uses the actual current-settings closure and existing shared
connections/gates. No schema, retention, receipt budget, actual configuration,
dependency, frontend, CSS or native action changed. The existing disabled/read-only
defaults and exact grants are unchanged.

## Executed synthetic proof and limits

First fixed run owned26130 exit1:1failed/358passed/2pytest-cache warnings/77.21s.
The NEW success test used a flat trace[operation] instead of the existing
trace[trace][operation] response. Corrected that assertion; all its earlier201,
source-count/storage/privacy checks had executed. Its final trace-privacy check
and later added policy/read variants are final-green only. No production red or
old assertion change is claimed. Initial formatter fixed4new import issues;
later formatter exit0:1new test reformatted/20unchanged.

FINAL owned75590/group-sharing-impact exit0:365passed/93.55s, Ruff21/format clear.
FINAL owned77610/saved-health-alerts exit0:387passed/286.22s, Ruff98/format clear.
Each retains one pytest cache warning (WinError183/nodeids), without ignored-tree
cleanup or suppression. Suites overlap; NEVER sum. No settled rerun after final
unchanged production source. Older338/387 runs are historical, not additive.

Real SessionStore/ASGI/migrated SQLite/MockTransport tests execute actual preview
creation; exact8authority reads and no native POST; full original/public privacy;
current write+recovery grants; case/CSRF/body/query limits; real sign-out and source/
configuration/Portal/origin changes during preview insert and after trace commit;
policy-fingerprint changes that keep both selected grants; source15second expiry;
late sign-out withholding exact/history reads; disable/new-sign-in storage recovery
and non-activity. Positive/unreported/unavailable subject membership never becomes
an effective-access verdict. One consumed record is seeded via the internal store
for public Unknown-history proof, not via an unimplemented apply/native lifecycle.

Complete new/changed source and test diffs were self-reviewed. Self-review is not
independent acceptance. No native11.4 compatibility, mounted UI, PostgreSQL server/
concurrency, consolidated full-product or deployment proof. Source/tests/docs are
saved after commit9863a8a without staging or a new commit; all prior work preserved.

NEXT: documented fixed share/unshare transport under mandatory committed intent and
final native/config/session fence, then actual apply/recheck and supported recovery,
safe client/UI. Do not guess unknown11.4 layouts or release an Unknown item fence.
