# Governed sharing impact, intent and recovery plan

DESIGN ONLY —2026-10-25 09:11UTC, CODEX DIRECT/English. No action, preview API,
storage schema, dispatch or UI is implemented by this document. Existing270backend
strict-reader/policy proof is historical and unchanged; no settled gates rerun.

Changed manifest: this file, docs/governed-sharing-evidence.md and docs/continuation.md.
Task-necessary source reviewed: backend/app/access/service.py,
backend/app/dependencies/service.py, backend/app/inventory/data_validation_store.py;
existing sharing_evidence.py/sharing_authority.py/sharing_permissions.py, strict
client boundary and prepared governed-sharing brief. No protected test_config.py
SOURCE, real config/credentials/runtime/database/log/browser/session/auth data,
outside/ignored source, artifacts, live/native actions, Claude/subagents or commits.

## Source-backed differences that matter

AccessService.investigate already returns observed dependency/prerequisite facts;
it does not impersonate the supplied subject. Negative membership evidence stays
unknown. Its case-insensitive owner comparison is investigative only and MUST NOT
authorize writes: new native evidence and configured grants compare exact actors.
Keep observed before-state separate from any predicted post-share prerequisite;
do not rewrite an observed sharing field to look like an already-applied change.

DependencyService currently caps25nodes/80edges, default depth3,20seconds and a
shared traversal gate. It never contacts reference URLs; bounds/unreadable data
remain incomplete. Reuse this actual bounded inspection, not an invented global
impact index. First flow changes ONE selected owner item only; dependencies remain
unchanged. Preview must identify that limited effect and retain subject identity,
unknown edges/custom code/resources/service-security limitations. Rechecking the
same named subject after apply is fresh investigation, never proof of effective
query/edit/export/app usability or a reason to expand sharing automatically.

DataValidationStore provides real transactional CAS/claim/committed-intent/private
settlement patterns under lock_admission/shielded writes. Its time-limited endpoint
exclusion and retention are NOT suitable sharing recovery semantics. A sharing
request that may have run cannot become sendable merely because120seconds or
retention elapsed. Do not copy default-admin/federation authority into item rights.

## Proposed finite first-flow bounds, not implemented constants

- Previews:20/owner,512global,120second consent. Only unconsumed expired preview
  rows may be removed; deleting one must irreversibly fence every later claim.
- Primary share attempts:100/owner,1000global lifetime accepted claims.
- Reserve ONE recovery slot atomically for each primary claim BEFORE any intent/
  native byte. Up to100reserved recovery slots/owner and1000global. A supported
  unshare consumes its existing reserved slot, even at the primary capacity limit.
- Thus <=200 action slots/owner and<=2000global plus512unconsumed previews, before
  exact physical table/event derivation. Retain immutable consumed originals/audit
  and unresolved fences; no TTL/prune/reset/dismissal may erase duties.
- An audit/journal limit cannot block a previously reserved recovery. First
  implementation should retain originals in bounded action records rather than
  introduce a separately capped optional journal. Missing404 still proves nothing.
- Finalize table/event/body counts and migration downgrade-before-DDL refusal from
  actual schema/tests before coding these constants. These are proposals only.

## Intent, ownership and outcome design

Physical exclusion key: canonical configured Portal + exact item ID, across all
Console actors/groups, not just owner+session. Unknown aliases/native external
edits are not covered by a database key; disclose them and reject conflicting
fresh snapshots. Changing principal/group/grant/source after preview invalidates
the action. Capture current configuration fingerprint, native snapshot digest,
safe full before-sharing projection, exact item/group/subject and impact digest.
Keep raw configuration, descriptions, URLs, credentials and native bodies out of
durable records. Propose a64KiB maximum allowlisted preview/audit projection with
explicit limited flags, never silent omissions/completeness claims.

Consume literal confirmation once with a transactional owner/session/version CAS.
Commit intent and per-item exclusion before native bytes, then apply a synchronous
current config/native freshness/session/time fence immediately before ONE fixed
owner POST. No request while SQL intent fails; no HTTP retry/token-refresh replay.
Cancellation/storage/session loss may leave an unresolved durable intent. Private
settlement is allowed to record safe outcome facts after browser authority ends;
the late browser response is withheld. Original history/status reads remain
owner-only/non-activity/current-final, even when new writes are disabled.

Native receipt (itemId/refused-group list) and an independently reread owner ACL
are distinct evidence. Matching desired sharing does not identify its cause or
prove the earlier request finished. Unknown post-intent work retains its item
fence across restart; no timeout-based release or automatic resend/unshare.

## Supported recovery boundary

For a known completed share plus independently observed exact admitted group
state, offer a NEW explicit unshare preview under its own current grant, native
owner/group/current-final authority and conflict checks. No broad audience flag
reconstruction. Recheck after one unshare and reinvestigate the same subject.
This is a supported compensating change, not guaranteed rollback after external
edits. A possibly still-running old share can re-add after an unshare: unknown
requests therefore cannot use this recovery shortcut. Keep read-only status/
investigation and an honest manual conflict/runbook path; no automatic mutation
or inference of no commit from missing/pending/expired records.

## Implementation order and meaningful proof

1. Cohesive impact service/closed models integrating current policy, native owner
   evidence and existing bounded dependency/named-user observations.
2. Bounded repository/migration with preview CAS, reserved recovery, durable intent/
   item exclusion, immutable safe originals/audit and explicit private status.
3. Fixed documented owner share/unshare transport with mandatory committed intent
   hook and final synchronous fence. Native11.4 field/layout compatibility remains
   explicit; do not fabricate missing properties.
4. Actual guarded API and small lazy UI: choose group, inspect impact, consume
   confirmation, send once, distinguish receipt/recheck/unknown and new recovery.
5. Synthetic migrated-SQLite/ASGI/MockTransport proof: actual positive path, caps/
   recovery at capacity, duplicate/cross-worker/restart/aliases/external conflicts,
   no-intent no-send, exact privacy/CSRF/owner/session/clock/final fences, native
   partial/error/lost reply/cancellation/storage failure, no replay, independent
   recheck and current subject. Node controllers are not mounted React proof.

A native receipt or synthetic suite cannot establish full product completion.
Independent/mounted/native/optional PostgreSQL/consolidated/deployment acceptance
and all broader unfinished roadmap work remain separate.
