# Durable group-sharing storage

CURRENT UPDATE —2026-11-11 07:47UTC: the current-policy/native-impact-bound preview
service, guarded API and public owner-only records are now locally implemented and
verified. See group-sharing-previews.md for365focused/387alert overlapping proof
and limits. Native dispatch/apply/recheck/recovery/UI remain unfinished. The14:18
storage proof and subsequent design notes below are historical where superseded.

LOCALLY VERIFIED INTERNAL STORAGE — 2026-11-10 14:18 UTC, Codex direct.
The SAME fixed runners now execute with approved normal process permissions.
Internal storage/migration has local synthetic proof; the governed sharing action
is still unfinished. No host configuration was changed to resume verification.

This verification increment changes only backend/tests/test_group_sharing_store.py
and status documentation. Production storage/schema source is unchanged from
human-requested checkpoint9863a8a `[ CHK1-ARGON-USE ]`.

## Current executed proof

First diagnostic owned92682 collected338 and ended exit1:1failed/32passed/2errors/
2warnings in16.36s, maxfail3. Changed-original-witness expected StorageUnavailable,
but the exact receipt query correctly refused409 GROUP_SHARING_REQUEST_CHANGED
before intent. The NEW test now requires that exact refusal while retaining
owned-read withholding and row-count assertions. No production behavior changed.
Automatic naming of the65KiB oversized parameter overwhelmed diagnostic output;
explicit short parameter IDs were added. Initial error traces were not recovered
from artifacts; no specific cause or production regression is asserted for them.

Final SAME fixed group-sharing-impact runner owned75949 exit0:338passed/66.44s,
Ruff/16-file format clear. Fixed saved-health-alerts runner owned13959 exit0:
387passed/274.96s, Ruff/98-file format clear. Each has one retained pytest cache
warning (WinError183 writing nodeids). No ignored-cache cleanup or suppression.
These suites overlap and MUST NOT be added into a total.

Actual new tests cover restart/no replay, same-ID and separate-engine SQLite races,
final authority/time rollback, cancellation drain, exact original/receipt witnesses,
owner/case/Portal/session isolation, corrupt/oversized originals, explicit empty/
limited pages, recovery lookup by original preview ID, and physical0027 preservation/
new schema parity/downgrade-before-DDL/offline refusal.99/900 primary+reserve and492
preview rows are count fixtures, not hundreds of public/native action lifecycles.
New callbacks are synthetic guards, not actual SessionStore/action API integration.
Existing auth regressions do not substitute for missing new integration. No native,
mounted or PostgreSQL concurrency proof; self-review is not independent acceptance.

Human-requested local commit9863a8a preserves820files and was verified clean before
this test/doc correction. Author came from project history for that command only.
Git works with an exact-workspace command-only safe.directory exception, without
global settings. GitHub push remains pending: no remote/URL, gh unavailable. Human
already informed; do not guess a destination or re-notify unchanged. Current new
test/doc changes are saved after the commit without new staging or another commit.

## Fence release on a completed accepted unshare — 2026-11-16

The fence-release policy for the known recovery case now exists (this replaces
the "subsequent work" note below). `GroupSharingActionStore.complete()` deletes
the item fence in the same transaction when an unshare completes with receipt
"accepted": the item is back to Private, so the exclusion is over and the item
can be shared again. A refused or unknown receipt never releases a fence, and
an accepted share keeps its fence so its reserved recovery remains claimable.
A share preview for a fenced item is refused at preview time with
`GROUP_SHARING_ITEM_FENCED` (409) and a clear message, before any Portal
evidence read, instead of saving a preview that can never apply. A fence whose
owning action is already a completed accepted unshare — written before this
policy existed, as on the maintainer's local database after the 2026-11-15 share/unshare
cycle — is stale and is released by the next share preview check or share
claim; no hand-deleted database row and no further unshare is needed. No
schema change or migration was needed; fences are runtime data. A fence-release
policy for refused receipts remains a separate next step.

Next prospective manifest: focused sharing preview service/public projection,
API route and synthetic tests, with necessary composition in sharing_impact.py,
auth/connections.py, operations/runtime.py, main.py and the operation catalog.
Reuse the observed candidate AND freshness callback from the actual bounded impact
inspection. Do not add an independent observation or treat an old report as authority.
Persist only under exact current share AND unshare grants, current actor/session/
Portal/origin and fresh evidence; recheck policy fingerprint and evidence after
storage waits. No real configuration read or enablement is authorized.

Current dependency URL keys are opaque `url:` identifiers, not64-hex digests.
Derive a stored digest from the opaque identifier; never persist/contact the raw
URL, and preserve limited/unknown facts. POST preview needs existing Changer/CSRF
body checks and owned trace. Status/history uses Reader/non-activity/current-final
authority and stays readable after disable. Main holds a configuration closure,
not an assumed app.state.settings: reuse the current-settings factory pattern.
No new service, route, transport or UI is claimed by these notes.

Fixed single dispatch, distinct receipt/re-observation, explicit supported unshare,
and the fence-release policy for the known recovery case (a completed accepted
unshare releases the fence; see the 2026-11-16 note above) are implemented. Unknown
fences never expire or become replayable. Independent/native/product acceptance
remains pending.

## Historical source and blocked-run checkpoint —12:42UTC

Minimal changed manifest: new backend/app/content/sharing_action_models.py,
sharing_action_store.py; backend/app/storage/schema.py; migrations 0027 and new
0028; new backend/tests/test_group_sharing_store.py; scripts/backend.py; the seven
existing synthetic current-head assertions; this document and current status
headers. Existing database/admission/shielding, sharing evidence/policy/impact,
migration and synthetic storage helpers are read-only dependencies. Protected
test_config.py source and all real runtime/configuration/native data are excluded.

Three physical tables: at most 512 unconsumed previews (20 per owner), at most
2000 lifetime action slots (100 primary plus 100 reserved recovery per owner;
1000 primary plus 1000 reserved globally), and at most 1000 item fences. Each
primary claim atomically creates its recovery slot and item fence. No claim or
intent expires into permission to send again. Only unconsumed expired previews
may be removed. Action originals have no pruning/reset path. A fence is released
only when its unshare completes accepted, or when a later share attempt finds
the fence's owning action is already a completed accepted unshare (stale
pre-policy state). Recovery
uses the existing reserved slot and requires a known accepted primary receipt,
fresh separately admitted evidence and its own exact operation grant upstream.
The fence-release capability noted as missing in this increment was added
2026-11-16; see the note above.

An allowlisted original is limited to 64 KiB of UTF-8 JSON. It holds exact item,
group, subject, before-state, bounded dependency facts and policy/source witnesses;
never a raw native body, reference URL, credential, token or description. Native
receipt admission is separate from sharing-state observation; an accepted receipt
does not establish current effective access or causation. The repository alone
cannot grant dispatch authority. Future integration must confirm current policy,
session and fresh native evidence immediately before a fixed single POST.

Migration 0028 must preflight all older duties and all new rows before any
downgrade DDL; the source includes that preflight and offline refusal. Seven old
current-head assertions were updated from 0027 to 0028; no other edits to those
old tests were intended. A complete Git diff review was unavailable at this earlier checkpoint.

## Saved behavior and checks

The repository includes preview creation/cleanup, literal-true once-only claim,
atomic primary+reserved-slot+item-fence insertion, exact source/session/original
binding, wall and monotonic claim guards, intent commit, private immutable receipt
admission, owner-only exact reads and explicit 20-position history. Recovery
originals remain findable by their consumed preview ID as well as their reserved
action ID. Empty limited history pages can have continuation; physical row counts
also guard the derived action bounds. Corrupt originals are withheld, not repaired.
These are source behaviors, not executed runtime proof.

Synthetic tests are saved for restart/no-replay, competing stores and separate
database engines, reserved recovery at full owner/global capacity, literal consent,
owner/case/Portal/session isolation, final authority/clock rollback, cancellation
drain, corrupt and oversized originals, preview bounds, empty continuation, exact
receipt witnesses, and physical 0027 preservation/downgrade refusal. The large
capacity rows are structural count fixtures, not native/public action lifecycles.
No native dispatch is part of this suite or repository.

Final fixed formatter: `python scripts/backend.py format --slice group-sharing-impact`
exit 0, all checks passed, 16 files unchanged. The earlier normal check was manually
stopped with no result. A diagnostic run of the SAME fixed check runner collected
330 tests, then hung during the existing `migrated_template` setup before a test
body ran. Its owned 30-second stack dump locates Python 3.14.7 Windows Proactor
event-loop creation in `_fallback_socketpair` -> `socket.accept`, before database
opening/migration. That owned run was stopped too. Later source-review corrections
and added cases have static checks only; no passed/failed assertion count is
claimed. No host settings, firewall, event-loop policy or dependencies were changed.

Read-only Git diff commands report that this workspace is not a Git repository.
All source/tests/docs are saved as files, but neither staging nor preservation of
the historical index can be verified here. No repository was initialized and no
commit/reset/cleanup/staging retry was attempted. Prior source/command/skill/tool
denials remain in force. Self-review is not independent acceptance.

Publishing update, 2026-11-10: the human explicitly requested a GitHub push with
commit message `[ CHK1-ARGON-USE ]`. Git now identifies the existing repository;
its owner SID belongs to the previous Windows account. A command-only trust
exception for this exact workspace permits inspection without global settings
changes. The historical 815 staged files are present and the cached whitespace
check passes. Current saved changes will be included in the requested checkpoint.
No remote is configured; the GitHub repository URL has been requested. This
supersedes the earlier uncertainty about locating the index, without adding any
runtime test or migration acceptance.

Next: retry the fixed synthetic checks when normal event-loop creation works,
including the existing saved-health-alerts slice for shared migration regressions.
Then integrate actual current policy and strict native/impact evidence with the
durable preview service, fixed single dispatch, receipt/recheck, API/UI and supported
explicit recovery. Native 11.4 compatibility and independent/mounted/native/
consolidated acceptance remain pending. The older 275-test impact checkpoint is
historical proof and has not been reaccepted against these new shared changes.
