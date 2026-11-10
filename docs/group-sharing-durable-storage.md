# Durable group-sharing storage

SOURCE SAVED / RUNTIME VERIFICATION BLOCKED — 2026-11-10 12:42 UTC, Codex direct.
The internal repository is written and statically checked; it is unfinished until
the synthetic lifecycle and migration checks execute. No sharing writer or usable
action is claimed yet.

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
may be removed. Action originals and fences have no pruning/reset path. Recovery
uses the existing reserved slot and requires a known accepted primary receipt,
fresh separately admitted evidence and its own exact operation grant upstream.
No fence-release capability is introduced in this increment.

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
old tests were intended. A complete Git diff review is unavailable in this host.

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
