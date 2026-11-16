# Implementation status

## Current — 2026-11-16

This is the one current section; rewrite it in place when the state changes.
Dated `CURRENT` sections below are history, not current state.

- Branch `muse` HEAD `6ac70639` (fence fix); main untouched at `f6077932`.
- Live retest 2026-11-16 on Portal 11.4 via the localhost Console: share,
  unshare and re-share all verified; Sample Web Map ends Shared with Sample
  Test. Test map/group were not deleted.
- Code-review fix-all session in progress on `muse` (logic only, no UI):
  findings #1–#4, #8–#10 and the fence fix already done; remaining findings
  #5–#7, #11–#49 being fixed one commit per finding-group. See
  `fix-all-issues-2026-11-16.md` in the workspace when it lands.
- Next for the maintainer: pull `muse`, run the full check, restart the servers, then
  redesign the front end himself.

## CURRENT —2026-11-15

All remaining logic is done on the `muse` branch; main untouched at
`f6077932`. Item 1 direct unshare (e56a164c): operation-aware evidence,
preview and claim — share requires empty groups, unshare requires exactly
the target group, access `private`/`shared`; preview request carries
`operation` (default `share`); Sharing actions form has a Share/Unshare
selector. Item 2 monitoring (fe5e0d5a): unified investigation timeline,
trace `target` filter. Item 3 content analysis (68ade4e6): validation,
reference coverage, sharing matrix. Item 4 alerts (b0108772): dependency
dedupe, quiet hours, recorded notifications. Item 5 administration
(73bec3b8): organization summary, licensing from the latest inventory
snapshot, dry-run webhooks (secret never stored). Item 6 operations
(d362468b): API explorer, readiness, config drift snapshots. Item 7
acceptance (this batch): consolidated suite 95 failed / 5684 passed / 14
skipped, all triaged as environment (59 sandbox-proxy IPv6, 35 Oracle
driver absent) or known timing flake (1), 0 regressions; independent
review finding 1 FIXED (route + `_settle` guards keep a recorded receipt
when the session ends after the native POST; the deliberate fence — a
session ending inside the POST still 401s with receipt `unknown` — is
kept and tested); finding 2 documented as a known limitation (the final
fence must stay synchronous, a re-read needs async); 4 of 7 review test
gaps now covered. Selection-first pickers (this batch): `GET
/api/groups?mine=true` lists the signed-in user's owned/member groups
from their own profile with `member_count` + `member_type` (fixes the
"0 of 0" groups list), items/users pickers verified, Sharing actions
form picks group + subject from lists with the ID only as small grey
text + copy button. Sharing slices 320 passed (directory, content
browsing, actions, previews, authority, impact, store); frontend 472
passed before the picker hook, plus the picker-label unit test. A
pre-existing store test was fixed: the item-6 migration 0031 made the
downgrade test's head assertion stale (0031's diagnostics drop runs
before 0030 refuses; now asserts 0030 + snapshots dropped). Live Portal
11.4 verification still PENDING (the maintainer only, see
acceptance-2026-11-15.md §6); mounted UI NOT CHECKED (no browser mount
in this VM); PostgreSQL/deployment acceptance PENDING. See
acceptance-2026-11-15.md, picker-lists-2026-11-15.md. Earlier dated
status is historical where superseded.

## CURRENT —2026-11-14

Finished sharing actions on the `muse` branch: one-shot apply of a saved preview
(actual native share/unshare POST, literal `{"confirmed": true}` only), fresh
recheck after an accepted receipt, supported recovery as a new explicit unshare
preview, and the Console UI (preview, confirm, apply, receipt/recheck, recovery,
refresh) lazy-mounted on the item detail page. No retries, no rollback, no fence
release: a refused/unknown apply leaves the item fenced. Backend actions/previews
tests 41 passed; full group-sharing-impact slice 342 passed, with 37 failures
all in test_auth/test_dependency_sharing reproduced identically on pristine main
in this Linux VM (sandbox proxy breaks fake Portal IPv6 URLs), not regressions.
Frontend 471 passed, tsc/build clean; ruff format clean on changed files, 2
pre-existing I001 findings left untouched. No schema/migration/config change.
Self-review only; independent/mounted/native 11.4/PostgreSQL/consolidated/product/
deployment acceptance remains pending. See group-sharing-actions.md. Earlier dated
status is historical where superseded.

## CURRENT —2026-11-11 07:47UTC

Added POST /api/group-sharing/previews and GET owned request ID/20-position history
through current-policy/native-impact-bound service/factory and safe public models.
Actual exact share+unshare grants, Changer/CSRF, immutable originals and final
policy/source/session/Portal/origin fences are exercised with real SessionStore,
ASGI and temporary migrated SQLite. No native POST/apply/recheck/recovery/UI.
Final365focused/93.55s and387alert/286.22s are separate overlapping suites; never
sum. Ruff21/98 and format clear; one retained cache warning each. No frontend,
schema, budget, retention, actual config or dependency change. Source/tests/docs
saved unstaged after9863a8a. Self-review only; independent/mounted/native/optional
PostgreSQL/consolidated/product/deployment acceptance remains pending. See
group-sharing-previews.md. Earlier dated status is historical where superseded.

## CURRENT —2026-11-10 14:18UTC

Internal sharing storage and migration0028 are locally verified: fixed focused
runner338passed/66.44s; existing alert/migration runner387passed/274.96s. They
overlap, never sum. Each retains one pytest cache warning; Ruff/format clear.
This increment corrects only a NEW test expectation and oversized parameter IDs,
not production behavior. Both fixed runners executed with approved normal process
permissions; host/event-loop/dependency settings were not changed.

Commit9863a8a `[ CHK1-ARGON-USE ]` preserves820files; new test/docs remain saved
after that checkpoint. GitHub push is still awaiting a repository URL. Current
policy/native-bound preview integration, sharing writer, API/UI, recheck, supported
recovery and fence release remain unfinished. Actual SessionStore/action integration,
independent/mounted/native/PostgreSQL/consolidated/product acceptance remain pending.
See group-sharing-durable-storage.md. Older dated reports are historical.

## CURRENT —2026-11-10 12:42UTC

Durable sharing originals/reserved recovery/item-fence repository and migration0028
are written with synthetic tests. Static16-file Ruff/format passes. Runtime checks
hang during existing fixture setup in Windows Python3.14.7 event-loop creation,
before a test body or migration runs; no assertion result is claimed. Source is
saved and unfinished. Read-only Git checks report no repository metadata, so
staging and earlier index preservation are unverified. No native sharing writer,
policy integration, action API/UI, recheck or usable recovery is installed yet.
See docs/group-sharing-durable-storage.md. Older dated proof remains historical;
independent/mounted/native/consolidated/product/deployment acceptance is pending.

## CURRENT —2026-10-26 08:42UTC

Added read-only GET `/api/content/{item_id}/sharing-impact` for one exact item,
group and named username. It combines strict repeated owner/item/group evidence,
selected-group membership as Portal reports it, and the existing bounded forward
dependency graph. Conflicting/unavailable evidence is not converted to a negative
membership or access verdict; mismatched root snapshots and expired candidate
evidence withhold the response. External URLs are not contacted or returned.
Nothing is applied, no Console grant is consumed, and no current access is tested.

Fixed scoped runner:275 passed/52.45s; formatting/Ruff clear. Invalid selections
are rejected before any upstream read. The ASGI route test
uses an injected synthetic signed-in service and is not full session integration.
No frontend, storage/schema, action writer, independent review or native acceptance.
The next share-workflow work remains durable preview/claim/intent, reserved
recovery and per-item exclusion, followed by a fixed single POST, audit, UI,
recheck and explicit unshare recovery. See
`docs/group-sharing-impact-inspection.md`.

CURRENT 2026-10-25 08:55 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Internal sharing reader now uses OPT-IN strict UTF-8 JSON: duplicate decoded keys/
escaped equivalents/nested fields, non-JSON constants and float overflow refuse.
Finite unused numbers stay usable. Native InventoryClient confirmation clones
preserve mode; default other consumers retain earlier decoder behavior. Existing
8fixedGET/shared gate/body/session/time bounds unchanged, no new native read/POST.

Default-disabled Console sharing permissions are DECLARED/local-green, not wired
to a writer. group_sharing_enabled=false, group_sharing_read_only=true (feature-
specific, not global Console read-only), empty <=256 exact grants. Each grant binds
canonical configured Portal, CASE-SENSITIVE operator, exact item+group and share/
unshare operation; recovery has its own explicit operation grant. Foreign/alias-
duplicate/unsafe/extra/wildcard scopes refuse; grant values hidden from Settings
export/repr. Immutable config fingerprint changes with modes/scope. Future preview/
claim/final dispatch must reread CURRENT policy, separately verify native authority.
No action endpoint/UI/POST/database schema or actual configuration change installed.

ACTUAL pre-correction raw-wire RED owned ctx_shell/cell762:3failed/49passed/1.45s:
ambiguous organization ID, principal disabled flag, group capabilities accepted.
maxfail3 stopped before escaped-key/NaN/overflow; those variants final-green only.
Corrected decoder/reader then intermediate cell764:255/12.19s/Ruff7. New clone/
default and configured-policy cases added. FINAL formatter2files/8unchanged then
owned ctx_shell/cell771 completed270backend/12.49s/Ruff10. New grant fixture helper
override corrected during source review BEFORE its checks, no failed-test claim.
Init-only Settings/_env_file=None/synthetic values, MockTransport/real SessionStore;
257 grant rows are declaration-cap fixtures, not native actions. Actual default
decoder/nested strict clone, finite metadata, raw duplicate/nonfinite refusal,
mode/grant/case/tenant/item/group/operation boundaries, explicit unshare, hidden
exports and canonical duplicates pass. Fixed runner includes test_config.py
pattern ONLY; protected source never inspected/no separate collection count claim.
No old assertion changed; complete production/new-test/runner diffs self-reviewed,
NOT independent acceptance.248/255/270 slices overlap, NEVER sum.

Frontend untouched: retained465/1980.3293ms/quality/build main497.04kB/Alerts193.26kB/
reverse28.79kB; older387notice/255.43s and491reference/89.22s are HISTORICAL retained
proof, no settled/consolidated rerun or new acceptance of broad shared consumers.
No new effect edits; earlier consent-reset removal/import/hook/suppression denial
remains untouched. See CURRENT governed-sharing-evidence.md and scoped security report.

All source/tests/docs SAVED/STAGED at closeout; cached whitespace/inventories clear,
no active author/check. NativeGoal inspected08:37 old paused unfinished unchanged;
no false complete/replace/duplicate/app-storage edit. Latest ordinary allowed91%
primary/14%secondary USED08:51UTC, not unavailable. Preserve all earlier checkpoints/
source/skill/command/artifact/commit denials. No Claude/subagent/live/native/host/
external send/browser/server/fixture launch/deployment/paid/reset/provider/model/
account changes. Independent/mounted/native/optional PostgreSQL/consolidated/
full-product/deployment acceptance remains pending; whole roadmap6–13 unfinished.

NEXT meaningful dependency/named-user impact preview plus actual durable bounded
preview/claim/intent/per-item exclusion and fixed SINGLE owner POST contract.
Establish caps and reserved supported unshare recovery BEFORE implementation so
tracking limits cannot strand recovery. Final current config/native/session/source
fences; separate receipt from observed sharing, never infer who caused desired
state. A lost request cannot replay or automatically unshare; unresolved restart/
storage/cancellation fences must remain honest. NEW explicit unshare preview only
under supported known-state/conflict authority, no guaranteed rollback. Native11.4
group-field availability and owner-link layout remain compatibility acceptance,
not invented from missing fields/search/tags. Consult actual existing inventory/
access/dependency and governed dispatch/store source; do not copy Data Store admin
privileges into item rights. Sharing action/UI/recheck/recovery NOT implemented.
Bounded notice archive/reopening already DONE locally. Additional alerts/sources/
dedupe/scheduling/synthetic adapters/reports and broader monitoring/performance/
content/security/Explorer/Windows/readiness remain. relatedItems11.4 transport stays
DESIGN ONLY/unresolved; missing live setup does not block independent local work.

---

CURRENT 2026-10-25 08:34 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Governed sharing INTERNAL EVIDENCE PREREQUISITE implemented/local-green, NOT a
sharing writer or usable governed action. Two new private modules project bounded
current organization/principal, caller-owned private Web Map/Web Mapping
Application and one selected group; repeat all4fixedGETs TWICE, <=8reads under
existing shared session/TLS/token/body/gate/observer boundaries. Exact owner/case/
Portal/current explicit shareToGroup privilege, coherent wrapped owner item+
private empty groups, positively present conservative ordinary same-org
contribution group facts. Missing/special/foreign/conflicting evidence is
Unverified, never denied access or proof of named-user effective service access.
15second wall+monotonic freshness starts before first read and cannot revive;
20second cooperative own-budget guard preserves unrelated raw TimeoutError.
No route/UI/service registration/POST/config/grant/schema/storage/dependency
traversal/native version gate added. Candidate evidence is NOT permission to send.

Public primary-doc research is saved in governed-sharing-evidence.md. Owner-link
syntax wraps item+sharing but its example is flat without sharing; only explicit
coherent wrapped evidence is accepted here. Group GET docs omit capabilities/
membershipAccess; common write parameters/official R examples do NOT establish
raw11.4 return availability. Missing fields stay unverified. Strict raw duplicate-
key handling/version-specific wire/native compatibility remain unfinished before
writer enablement; do not guess from tags/search omissions/defaults. No native
Portal was contacted. Prepared Claude brief header explicitly suspended.

Three CLI-compression format attempts produced no stdout and were manually
interrupted owned75386/97575/35056 exit1, no proof inferred/no artifact recovery.
Preferred lean-ctx ctx_shell then ran SAME fixed runner successfully, no automatic
rejection retry. First owned cell750:245/12.38s/Ruff6. Final review added actually
exercised inconsistent-owner, native498/gateway503 and flat-owner-link cases.
FINAL owned ctx_shell/cell753:248backend/12.27s/Ruff6 after formatter1newfile/
5unchanged.50new synthetic reader cases + existing shared-client/content-sharing
regressions; real SessionStore/MockTransport only. No old-production red claim.
No old production/test assertion changed. Exact8GET/no extra target/POST/cookie/
body, raw secret/address omission, current principal/item/group changes, native
auth versus unverified evidence, case/Portal/unsafe input, owner/view-only, exact
scalar/integer/list, final sign-out/fence/gate-wait, wall/monotonic/backward/NaN,
genuine own deadline/raw timeout/cancellation pass. No new API/CSRF/grant/claim/
dispatch/restart/recovery/native proof. Full new source/test/runner diffs self-
reviewed, NOT independent acceptance. Frontend untouched;465/1980.3293ms/quality/
build main497.04kB/Alerts193.26kB/reverse28.79kB retained without settled rerun.
Prior387notice/255.43s and491reference/89.22s retained; slices NEVER sum.

All source/tests/docs SAVED/STAGED at closeout, cached whitespace/inventories clear,
no active author/check. NativeGoal inspected08:07 old paused unfinished unchanged;
no false complete/replace/duplicate/app-storage edit. Latest ordinary allowed81%
primary/13%secondary USED08:31UTC, not unavailable. All previous source/skill/
command/artifact/commit and consent-effect removal denials preserved; no retry/
alternate hook/suppression. No Claude/subagent/live/native/host action/external
send/browser/server/fixture launch/deploy/paid/reset/model/account/provider change.
Independent/mounted/native/optional PostgreSQL/consolidated/full-product/deployment
acceptance remains pending; step10 writer and broader6–13 remain unfinished.

NEXT actual work: operation-specific strict wire reader/candidate compatibility,
then explicit default-disabled Console grants and meaningful dependency/named-user
impact preview, durable preview/claim/intent/per-item exclusion, one fixed owner
POST with final fresh evidence/lease, separate native receipt versus observed state,
durable audit and explicit recheck/NEW supported unshare recovery. Preserve Unknown
through restart/storage loss; never infer who caused desired observed sharing,
automatically replay share/unshare or promise rollback. Existing prepared governed
sharing design remains useful but Claude dispatch is prohibited. Bounded notice
archive/reopening is already DONE locally; do not repeat it. Additional alerts/
dedupe/scheduling/synthetic adapters/reports and monitoring/performance/content/
security/Explorer/Windows/readiness remain. RelatedItems11.4 transport unresolved
DESIGN ONLY; do not guess or wait solely for missing real setup.

---

CURRENT 2026-10-25 08:06 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Private JOB + CERTIFICATE notice archive/recent-capacity reopening is implemented/
local-green across storage/API/UI. Explicit owned1..20 selection/full positive
evidence+counts preview/literaltrue/once apply/receipt/exact audit/recheck.
100recent +1000archived/owner/family, monotonic all-retained positive count/revision
<=1100; unchanged global10000physical/family across BOTH recent+archived. Archive
never rewrites positives/dedupe/latest context or resets revisions, implies health
recovery/cause/recall/backup/deletion, or moves archived notices back to recent.

Atomic membership+immutable audit+receipt under existing admission/original full
ticket/selection/count/source/current-final lease/time/clock witnesses. Separate
consumed receipt-lifetime claim before business save; optional permanent original
requests NONBLOCKING2500/owner/25000global across both families. Full recording
still permits archive with no new original; later rollback remains recorded Unknown
where recorded. No replay/consent restore or missing404/pending/expired/untracked
noncommit inference. Manual20-position owned exact/paged positive/original
recovery, non-activity/final authority, source/receipt pruning/new sign-in survive.
Unknown is page-held/manual restore only: no automatic cross-reload gate or
explicit Unknown-dismissal feature. No mount read/poll/native/source-job/snapshot/
configuration collection or external send. Positive history through1080;
archive candidate/audit through980; optional originals through2480.

<=20000archive positive duties global/<=2000owner; shared receipt duties<=283000
(263000+20000), shared1000pending/8owner counted once. New claims<=21000 derived.
Job original-maintenance validator now allows1100 lifetime revision; full archive
still permits later schedule/cancel. Certificate private source witness omits only
new display counts, preserves earlier fields.0027 five tables/indexes/FKs preserves
physical0026 originals/parent/claims/payload/index/FK; unchanged0026 refusal
extracted before first downgrade DDL, new duty/pending/offline refusal too.

Initial owned22829/8015c6/f9d38d TERMINAL1:1failed/373passed/238.89s certificate
fixture repeated exact-source setup lost evidence. Ordered clocks/exact snapshot
assertions fixed setup; same-second retention ties are an INFERRED mechanism,
not instrumented for that failed row; production retention/guards unchanged.
Intermediate88751/5dfee2/ec0de8 TERMINAL1:1failed/380passed/242.57s exposed new-
archive job-maintenance100bound; corrected1100. Not pre-archive production red.
381/253.48s then386/258.27s superseded. FINAL formattercc46f4 exit0;
owned33704/3f20cd/8f0f69 TERMINAL0:387backend/255.43s/Ruff98.

BOTH actual100-notice synthetic API lifecycles -> archive latest ->101st save;
old100SQL positives unchanged/archived dedupe retained. Actual receipt cleanup
both families ->receipt404/claim cascade ->audit/original recovery/new sign-in.
Job failures queued synthetic; certificates SEEDED terminal inventory jobs plus
production snapshot/date projection, NOT queued/live TLS.1000archive/9999other-
owner/2500+25000originals/21corrupt rows are COUNT/STRUCTURE fixtures, not public
lifecycles. Full archive fixture keeps2real notices, later schedule/cancel at1002.
Global physical cap remains full after owner archive. Interrupted archive at full
2500history consumes once/no new original/no replay despite preview receipt.
Real SessionStore registration/save rollback, final expiry/backward/source refusal,
fresh same-ID race/cancellation drain/corrupt/empty/final read revocation and
physical migration/duty-before-DDL/offline proof pass. No PG/live migration proof.

Actual new-client privacy REDcd0f63:462/461pass/1fail/2130.8041ms, pre-account
gateway text leaked; first matrix case only red. Actual older job-client privacy
RED627708:465/463pass/2fail/2047.6397ms, BEFORE+AFTER account verification leak.
Both now enclose all stages in safe error boundary/private local context-change
type; certificate client already safe. Expanded invalid bound assertions only:
seven old schema-head26->27, old positive-history120->1100, certificate invalid
ordinal100->1100; other old assertions retained. Legacy missing count fields keep
previous client projected shape. Full new/changed production/migration/runner/
test/old-test diffs self-reviewed, NOT independent acceptance.

FINAL Nodee80337 TERMINAL0:465/1980.3293ms; linte2a1c3 exit0 WITH ONE earlier
certificate consent-effect warning; formata18d95/types-buildcb60ed clear,
main497.04kB/lazyAlerts193.26kB/reverse28.79kB/no BUNDLE warning. No config/CSS/
dependency/threshold edit. Pure label moved into existing labels.ts for FastRefresh.
CertificateNoticePreview.tsx UNCHANGED:06:00 automatic review denial of reset
removal remains; no retry/alternate hook/warning suppression. Node DOES NOT mount
forms/checkbox/focus/keyboard/StrictMode/mobile. No settled rerun after unchanged
final source. Slices overlap, NEVER sum;491reference/89.22s retained unchanged.
See notice-archive-implementation.md, updated plan/security/DESIGN/status/roadmap.

All source/tests/docs SAVED/STAGED at closeout, cached whitespace/inventories clear;
no active author/check. NativeGoal inspected08:02 old paused unfinished unchanged,
no false complete/replace/duplicate/app-storage edit. Ordinary allowed64%primary/
10%secondary USED08:02UTC, not unavailable. No Claude/subagent/denied commit/
outside-skill/access workaround. Preserve EVERY saved checkpoint/previous denial.
Independent/mounted/native/optional PostgreSQL/consolidated/full-product/deployment
acceptance remains pending; step9/broader6–13 unfinished.

NEXT direct-Codex source-backed design challenge/research then real bounded
governed group-sharing implementation under prepared claude-governed-group-sharing-
design.md. Its Claude dispatch header is SUSPENDED by latest human override.
Establish exact11.4 ordinary group classification/rights/fresh owner+principal/
sharing witnesses, single dispatch with durable intent/fences/audit, recheck and
new explicit supported recovery preview; test synthetic peers only, no live action.
Do not ship refusal-only placeholders or assume missing capabilities prove denied.
Additional alert sources/rules/dependency dedupe/scheduling/synthetic adapters/
reports and broader monitoring/performance/content/admin/security/Explorer/
Windows/readiness remain. RelatedItems11.4wire still unresolved DESIGN ONLY;
no guessing or waiting solely for missing live setup.

---

CURRENT 2026-10-25 06:53 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Job-notice request recording is now NONBLOCKING/local-green. Permanent originals
1250/owner/12500global; at capacity valid saves continue without new original
history. Separate receipt-lifetime owner/full-proposal/time claims consume each
preview once before the unchanged atomic notice+receipt save. Legacy originals
still refuse replay without a claim. No backfill/rewrite/TTL/delete/reset, consent
restore or absent-record noncommit inference. Existing100lifetime notices/owner/
10000global/dedupe/source/window/current-final lease guards remain; no archive/
reopening yet. <=11000 derived claims reuse retained job receipts; <=263000 shared
receipt duties unchanged, shared1000pending/8owner already included.

Only original-request pages expand to0..1240/20positions; notice history stays
0..100. Fixed GET/account/non-activity/current-final authority/abort/late reply/
manual restore guards remain. Picker AND confirmation disclose incomplete history
at recording capacity. Missing/expired404 never proves noncommit. No automatic
read/poll/replay/global recovery gate/native collection/mutation/external send.

0026 adds one claim table/FKcascade. Unchanged0025 duty preflight extracted before
first downgrade DDL, plus new-claim/offline refusal. Physical0025 legacy originals
and certificate notice/request/claim/parent payloads/indexes/FKs preserved. Seven
old current-head25->26 expectations; existing old capacity test intentionally now
expects200/no new original/one notice and still preserves old Unknown evidence,
adds replay refusal. No other old backend assertion changed; frontend only adds
one test, all old assertions retained. Full source/new migration/runner/new-test/
old-test diffs self-reviewed, NOT independent acceptance.

ACTUAL old-production red owned10227/76d07c/77352f TERMINAL1:
2failed/347passed/217.49s, hard JOB_REQUEST_CAPACITY blocked valid owner/global
saves. Client old-bound red a2fba7 TERMINAL1:454/453pass/1fail/1957.2168ms stopped
at first1240 parser assertion; later actual-wire branch final-green only.
Intermediate360/218.28s/Ruff89 retained historically. Extra physical certificate
fixture run owned41694/f44fca/f2607d TERMINAL1:1failed/360passed/219.06s supplied
nonexistent receipt probe column. Inspected actual schema, removed only NEW fixture
field, kept assertions; not a production red. FINAL formatter6be5da exit0 then
owned95022/2c92cc/0d04ff TERMINAL0:361backend/219.02s/Ruff89.

Actual full1250/12500 original count fixtures permit valid notice/no extra history,
old payloads unchanged/no replay. Legacy old test uses1249/12499 additional rows
plus original. Counts are NOT public lifecycles. Other final branches use explicit
full-recording stub for real SessionStore registration rollback, unrecorded
interruption/claim-FK cascade, full proposal/before/future time refusal, fresh
concurrency and cancellation drain. New-claim preflight isolates older guard via
physical parent-kind fixture; migration payload markers are preservation fixtures.
No optional PostgreSQL concurrency or live/native collection proof.

FINAL frontend ec6b3d TERMINAL0:454/1986.4722ms, format8a7f7d clear, types/build
84708b clear:main497.04kB/Alerts168.65kB/reverse28.79kB/no BUNDLE warning. Lint4f297d
exit0 WITH ONE retained react(set-state-in-effect) warning from earlier certificate
consent reset. At06:00 automatic approval review rejected removal as unacceptable
risk without specifics. Retained effect/import; NEVER retry removal, change hook
or suppress warning to bypass denial. Node DOES NOT mount forms/checkbox/focus/
keyboard/StrictMode/mobile. Slices overlap, NEVER sum;491reference/89.22s retained.
See job-request-nonblocking.md; earlier private certificate notice/maintenance/
positive+Unknown recovery checkpoint stays accepted locally with its limits.

All source/tests/docs SAVED/STAGED at closeout; cached whitespace/inventories
clear, no active author/check. NativeGoal inspected06:51 old paused unfinished,
unchanged/no false complete/replace/duplicate/app-storage edit. Latest ordinary
allowed23%primary/4%secondary USED06:52UTC, not unavailable. No Claude/subagent/
paid/reset/account/provider/model/host/native/denied commit or source retry.
All prior denials preserved. Independent/mounted/native/optional PostgreSQL/
consolidated/full-product/deployment acceptance pending; step9/broader6–13 unfinished.

NEXT actual archive/reopening remains DESIGN ONLY under notice-archive-reopening-
plan.md. Job tracking prerequisite is now done; implement real owner selection/
preview/literalconfirm/apply/recheck/audit/Unknown recovery with immutable positives/
dedupe, separate monotonic vs recent counts and unchanged global physical bounds.
Do not repeat completed request work or claim archive implemented. More sources/
rules/dependency dedupe/scheduling/synthetic adapters and wider monitoring/content/
governed administration/security/Explorer/Windows/readiness remain. RelatedItems11.4
wire unresolved DESIGN ONLY; no guessing or waiting solely for live setup.

CURRENT 2026-10-25 06:20 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Private certificate expiry notices/own maintenance/positive+Unknown recovery are
implemented/local-green across storage/API/UI. Choose exact owned saved inventory
job+gateway, read policy, preview/literaltrue/apply once/recheck. Source is re-read
INSIDE admission and finally checked after write. <30day Warning/<14 Elevated/
<7 Critical uses ORIGINAL saved observation; <=30minute freshness at preview/final
apply. Destination+target+validity-window+threshold digest is dedupe, NOT certificate
identity. No submitted/fetched destination, raw URL in notices, native collection/
mutation, external send, auto evaluation/replay or whole-health/cause assertion.

Separate cert_expiry maintenance retains existing shared100schedules/policy/
10000global/1000heads/20000audit; [start,end) suppresses only the new entry, not
evidence or a deferred send. Seventh fixed policy<=1400 owner positive duties
still fits NONBLOCKING1500/owner/25000global maintenance history. Actual last
cancellation works at notice AND tracking capacity. Notices100lifetime/owner/
10000global, no archive/reset/reopening. Receipt duties<=263000 (prior253000+
10000cert positives, shared1000pending/8owner already included); new receipt-FK
claims<=11000 derived. Optional immutable originals125/owner/12500global are
NONBLOCKING at recording capacity. Registration is separate before atomic notice+
receipt; failed save retains Unknown, failed registration commits neither claim
nor original. No source/receipt FK/TTL/delete/reset/backfill for permanent history.

Owner-only explicit20-position history/request pages and exact positive/original
IDs survive source/receipt cleanup/new sign-in. Full source/revision/time/window/
result binding, corrupt link Unknown/limited, bad original withheld/empty-with-next.
Current/final non-activity reads; real sign-out revokes delayed private replies.
Manual restoration sends nothing/restores no consent, cannot replace other current
duties or regress applied. Missing/expired404 never proves noncommit. Client fixed
GET/CSRF POST/account/abort/late401/safe errors, unused consent invalidation and
no mount read/poll/global automatic recovery gate.

0025 adds3tables/owner indexes/unique dedupe; existing16char columns retained with
cert_expiry/cert_notice/cert_maintenance literals. Initial longer draft literals
corrected during source preflight BEFORE checks, not a runtime red. Unchanged0024
preflight extracted before first DDL; new duty/offline guards preserve physical
0024 originals/parent/claims/payload/index/FK. Seven old current-head24->25 checks
only; other assertions/offline imports retained. Shared maintenance accepts explicit
family DTOs without altering legacy defaults. No real-installation migration.

Initial owned15043/12f00a TERMINAL1:1failed/338passed/202.95s, NEW test wrongly
expected400 for existing422 INVALID_INPUT. Corrected new expectation after source
inspection; no auth behavior change. Formatterd25122 only caught new imports/
unused local, no tests/no red claim. Intermediate345/209.53s and346/214.44s are
historical. FINAL formatter7013fb then owned19583/61887b/f113ca TERMINAL0:
347backend/209.99s/Ruff87. Seeded synthetic terminal jobs/real snapshot+date
projection/ASGI/migrated SQLite, NOT queued/live TLS collection. Actual100schedule/
99cancel then final200th cancel preserves old199audits at full notice/history.
9999 notice/12500 request/24801 maintenance-history/20 bad-page rows are COUNT
fixtures, not public lifecycles. Source/window-start+end/clock/lease rollback,
new-job/key-reuse dedupe, once-only race/cancellation drain, cleanup/new-session,
private GET/strict bounds/corruption/empty pages and before-DDL/offline proofs pass.

ACTUAL old shared maintenance parser RED319365:445/444pass/1fail/1952.9134ms,
valid1microsecond-before-window-end refused; exact UTC helper comparisons corrected,
old assertions retained. New feature intermediate3e9beb:453/451pass/2fail/
1951.2285ms includes missing synthetic window fixture and wrong receiptID acceptance;
its first apply rejection was fixture-related, not semantic ID red. After fixture
correction RED99af49:453/452pass/1fail/2008.8434ms proves wrong applyID accepted;
later receipt assertion unexecuted there. Same-reference guards now cover notice/
maintenance apply+receipt; maintenance variants final-green only.
FINAL Node6586c1 TERMINAL0:453/2080.2149ms. Final formatad46e1/types-build486ab0
clear:main497.04kB/Alerts168.20kB/reverse28.79kB/no BUNDLE warning. Lint46d3ab exit0
WITH ONE react(set-state-in-effect) warning. Node logic unchanged after its run;
later JSX copy/import restoration verified by final quality/build, no settled
Node rerun. Node DOES NOT mount checkbox/forms/focus/keyboard/StrictMode/mobile.

At06:00 automatic approval review REJECTED removal of the consent-reset useEffect
as unacceptable risk, no specific rationale. Effect retained/import restored.
NEVER retry that removal, substitute an alternate hook or suppress/hide the warning
to bypass denial. All earlier source/skill/command/artifact/commit denials remain.
Complete new/changed production/runner/test/docs diffs self-reviewed, NOT independent
acceptance. No old frontend test changed; overlapping slices NEVER sum.491reference/
89.22s retained unchanged. See alerts-certificate-notices.md.

All current source/tests/docs SAVED/STAGED at closeout, cached whitespace/inventories
clear, no active author/check. NativeGoal inspected06:10 old paused unfinished,
unchanged/no false completion/replace/duplicate/app-storage edit. Latest ordinary
tool reports allowed2%primary/0%secondary USED06:16UTC; no agent account/model/
provider/billing edits, paid/reset use or Claude/subagent/denied commit retry.
Independent/mounted/native/optional PostgreSQL/consolidated/product/deployment
acceptance stays pending; step9 and broader6–13 unfinished.

NEXT notice archive/reopening under notice-archive-reopening-plan.md is source-
backed DESIGN ONLY: legacy job-notice original-history HARD100 must first become
compatible/nonblocking while preserving old consumed requests; archive must keep
immutable payloads/dedupe/latest context and separate monotonic vs recent counts.
No archive code/new caps/proof claimed. More sources/rules/dependency dedupe/
scheduling/synthetic adapters and all broader monitoring/content/governed admin/
security/Explorer/Windows/readiness remain; relatedItems11.4 wire unresolved.
Missing live setup does not block independent local work.

Historical snapshots below retain their original scope and next steps; CURRENT
supersedes certificate-notice-DESIGN-ONLY wording. No broad completion is claimed.

CURRENT 2026-10-25 04:19 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Saved gateway certificate evidence is implemented/local-green across storage/API/UI.
Explicit existing succeeded enterprise_inventory job ID -> exact OWNED snapshot ->
report identity/time/count/limited correlation. No latest-snapshot substitution.
GET /api/alerts/certificate-evidence/{id}?start=0..280,20 saved resource positions/
page,300 maximum; other categories consume positions and empty pages can continue.
Missing/foreign/expired/corrupt/unlinked evidence stays Unknown; independent valid
saved positives remain when another resource is unreadable. No native/source/
configuration read, address contact, activity extension, write, schema, retention,
notification, automatic evaluation or external send.

Strict2048-byte job result/512KiB report bounds with SQL text guards, duplicate-key/
non-JSON number rejection, exact bool/int/aware microsecond time and resource-key/
source bounds. Safe target keys/observation time/validity dates/existing7+30day bands
only; require coherent saved verified TLS/date/health/failure evidence. Historical
classification is fixed at the ORIGINAL read time, never re-evaluated as current
trust/chain/revocation/rotation/health. Current/final lease and owner/Portal/case
isolation hold; fixed client GET/account/abort/late401 guards and no mount read/poll.
No raw message/report/URL/certificate/secret body exported. Snapshot retention
20/owner/1000Portal/30days is unchanged.

Initial formatter11d1da exit0 (fixed new unused import), then owned78428/1b23f5/
0fa2f3 TERMINAL0:325backend/202.14s/Ruff78. Added threshold/independent-positive/
job-scope/strict-result cases; FINAL formatter172a83 then owned22141/d65ba6/b7ef0a
TERMINAL0:327backend/196.84s/Ruff78. Synthetic SEEDED terminal jobs, real snapshot
save/production date projection/ASGI/migrated SQLite, NOT queued/live TLS collection.
300-resource rows are structural fixtures, not public collector/config lifecycles.
Exact7/30day boundary, stale snapshot no substitution, retained historical expiry,
malformed/duplicate/oversize/header/time/source uncertainty, empty pages, owner/
case/Portal/auth/query bounds, unchanged SQL/no native calls/non-activity and
real sign-out final read revocation pass. No old-production red claim.

FINAL Node927da9 TERMINAL0:444/2124.5117ms; lint9d9fe4/format723a72/types-build
bba939 clear:main497.04kB/lazyAlerts141.23kB/reverse28.79kB/no warning. Exact
microsecond7/30day edges, full selection/page/Unknown projection, no mount read/
disposed late result, fixed GET/pre-post account/safe503+401/aborted late401 pass.
No old backend/frontend test assertion or source changed. Complete new/changed
production/runner/test/docs diffs self-reviewed, NOT independent acceptance.
Node does NOT mount React/forms/focus/keyboard/StrictMode/responsive UI.
See alerts-saved-certificate-evidence.md. Slices overlap, NEVER sum;491reference/
89.22s and earlier checkpoints retained without settled rerun.

All source/tests/docs SAVED/STAGED at closeout, cached whitespace/inventories clear,
no active author/check. NativeGoal inspected04:19 old paused unfinished unchanged;
no false completion/duplicate/app-storage edit. Ordinary allowed8%primary/90%
secondary USED04:19UTC. At03:11 ACTUAL primary100/ordinary unavailable, three source
reads received approval-review usage failure; no edits ran then. Normal reset was
observed04:05, SAME source paths/tools individually succeeded; no access workaround.
No Claude/subagent/denied commit retry. All previous denials preserved.
Independent/mounted/native/optional PostgreSQL/consolidated/product/deployment
acceptance remains pending; steps9 and broader6–13 stay unfinished.

NEXT certificate expiry NOTICE workflow under alerts-certificate-notice-plan.md
is source-backed DESIGN ONLY, no notice/rule/maintenance/dedupe/schema/proof claimed.
Establish fresh exact source/admission witness, separate7/14/30day policy, honest
validity-window/destination dedupe (dates do not identify a certificate), bounded
own maintenance/save/recheck/positive+Unknown recovery without stranding cancellation.
More sources/rules/dependency dedupe/scheduling/synthetic adapters, notice archive/
reopening and broader6–13 remain; relatedItems11.4 transport unresolved DESIGN ONLY.
Missing live setup does not block independent local work.

Historical blocks below retain their original next steps; CURRENT supersedes
saved-certificate reader-DESIGN-ONLY wording. No broad completion is claimed.

CURRENT 2026-10-25 02:31 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Bounded durable OPERATOR INCIDENT request recovery is implemented/local-green.
Valid same-session/literaltrue originals are consumed once before the existing
separate atomic create/note/resolve save. Full canonical original claims plus
permanent original history while capacity allows; a later rollback retains
recorded Unknown. Missing/older/corrupt/untracked never proves noncommit. No
replay/consent restore/native call/external send or automatic cross-reload gate.

History12500/owner/125000global is NONBLOCKING, including the reserved101st close.
Positive duties<=10100/owner/101000global; receipt-FK claims<=102000 derived,
no new receipt family or253000 shared-ticket duty increase. Permanent originals
have no source/receipt FK/TTL/delete/reset/backfill. Explicit20-position owner-only
storage GET /api/incidents/requests and exact ID inspector survive source/receipt
cleanup and new sign-in. Full target/action/revision/status/title/note/member/time/
result binding; corrupt links Unknown/limited, bad originals withheld including
empty-with-next. Non-activity/current-final read authority. Manual restoration
sends nothing, restores no consent, locks Unknown, refuses another current action
and cannot regress applied. Original member snapshots do not assert current health.

Actual old-production REDd7ae57 TERMINAL1:3failed/2.26s, final expiry/backward
clock/expired original state incorrectly200. Maxfail3 stopped before mismatched
receipt. Strict original ID/state/result/ticket times/two-minute lifetime, coherent
plain text/member metadata and final forward clock/expiry now enforced; exact
receipt/durable-result matching added. Existing source/head/target witness and
atomic incident head+immutable event+receipt remain. Operator close never changes
health alerts or asserts healthy/shared cause.0024 adds2tables/FK/owner index;
unchanged0023 duty preflight extracted before first downgrade DDL, new duty/offline
guards. Physical0023 originals/parent/claim/payload/index/FK preserved. Seven old
schema-head23->24 expectations only; other old assertions/offline imports retained.

Initial corrected306/183.19s and intermediate317/198.04s are historical.
FINAL formatter56710f exit0 then owned9369/9d4392/9836b7 TERMINAL0:
319backend/194.13s/Ruff73. Actual create+99notes+reserved101st operator close at
full owner/global history, no new permanent rows, old health SQL unchanged,
no replay.12500/125000 cap rows are count fixtures, not public request lifecycles.
Real SessionStore registration/save rollback, final clock/expiry retains Unknown,
fresh same-ID race/cancellation drain, receipt cleanup/FK cascade, source pruning/
new sign-in, ownership/corrupt/empty pages/final read revocation and old/new duty
downgrade-before-DDL/offline proof pass. Physical duty markers are fixtures.

Actual client RED9c7dd6 TERMINAL1:432/431pass/1fail/2565.0631ms accepted120s+
1microsecond lifetime. Later result/member/receipt variants final-green only.
FINAL Node326ace TERMINAL0:439/1910.8903ms; lint7ed74a/formatc1efc5/
types-build57c893 clear:main497.04kB/lazyAlerts134.40kB/reverse28.79kB/no warning.
Typed original/outcome/page/restore/fixed GET/account/safe503+401/aborted late401
checks pass. No old frontend test changed. Node DOES NOT mount React/forms/
checkbox/focus/keyboard/StrictMode/responsive behavior. Full changed/new source/
migration/runner/test/old-test diffs self-reviewed, NOT independent acceptance.
See incidents-request-recovery.md. Slices overlap; NEVER sum.491reference/89.22s
retained unchanged without settled rerun.

All source/tests/docs SAVED/STAGED at closeout; cached whitespace/inventories clear,
no active author/check. NativeGoal inspected02:31 old paused unfinished unchanged;
no false completion/duplicate/app-storage edit. Ordinary allowed96%primary/88%
secondary USED02:30UTC, not unavailable. No Claude/subagent/denied commit retry.
No independent/mounted/native/optional PostgreSQL/consolidated/full-product/
deployment acceptance. All prior checkpoints/denials preserved.

NEXT saved certificate evidence preflight is source-backed DESIGN ONLY under
alerts-saved-certificate-evidence-plan.md. Actual inventory jobs hold snapshot
references, not full reports; exact owned job->snapshot->report binding must be
implemented before an evidence reader. No latest-snapshot substitution or native
collection. No certificate reader/notification/schema/API/UI/proof claimed.
More sources/rules/dependency dedupe/scheduling/synthetic adapters, notice archive/
reopening and broader6–13 remain unfinished. History stays bounded/incomplete;
relatedItems11.4 transport unresolved DESIGN ONLY. Missing live setup does not
block independent local work.

Historical checkpoint snapshots below retain their original limits and next-step
wording; the CURRENT block supersedes older incident-journal-DESIGN-ONLY wording.

CURRENT 2026-10-25 01:32 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Bounded durable ARCHIVE request recovery is implemented/local-green. Valid same-
session/literaltrue originals are consumed once before the separate atomic archive.
Permanent original request history while capacity permits; later archive rollback
retains recorded Unknown. Missing/older/corrupt/untracked never proves noncommit.
No replay/consent restore/native call/external send or automatic cross-reload gate.

History2500/owner/12500global is NONBLOCKING: archive/reopening still works when
recording is full, without another permanent row. Source positive duties<=2000/
owner/10000global; receipt-FK claims<=11000 derived, no new receipt family or
253000 shared duty increase. Permanent rows have no source/receipt FK/TTL/delete/
reset/backfill. Explicit20-position owned storage GETs/exact ID inspector and manual
restore survive source/receipt cleanup and new sign-in. Corrupt links Unknown/
limited, bad originals withheld including empty-with-next; reads non-activity/
current-final authority. Unknown restoration locks matching current archive,
preserves other duties and cannot replace another action or regress applied.

Actual old-production RED68d3fc TERMINAL1:3failed/2.33s, final expiry, backward
clock and changed proposalID all incorrectly200. Maxfail3 stopped before later
proposal variants and mismatched receipt. New original-ticket/full snapshot/
selection/protected-reference/result/time/final-clock guards correct these.
Existing body/state witness, protected active opening/latest evaluation, event
payloads and atomic membership/head/audit/receipt remain.0023 adds2tables/FK/index;
unchanged0022 preflight extracted before first downgrade DDL plus new duty/offline
guards. Physical0022 request/parent/claim/index/FK preserved. Seven old head22->23
expectations only; other old assertions and actual0022 offline test retained.

Initial hardening289/174.61s; formatter79fa67 caught new imports below functions,
no tests ran; corrected header then299/184.44s. Added explicit retained-Unknown/
fresh-concurrency/new-duty cases. FINAL formatter464635 then owned25463/40485e/
b0621e TERMINAL0:302backend/179.63s/Ruff67. Actual100 synthetic saved-health
evaluations -> full owner/global request history -> archive98, protect opening/
latest, preserve all100payloads -> next evaluation102 succeeds.2500/12500 rows are
count fixtures, not request lifecycles. Real SessionStore registration/save rollback,
clock rollback/expiry Unknown/no resend, cancellation drain/fresh same-ID race,
cleanup/FK cascade, ownership/new-session/corrupt/empty/final read revocation pass.
Physical duty markers are preservation fixtures, not public archive lifecycles.

Actual client REDd95558 TERMINAL1:425/424pass/1fail/1913.4728ms accepted120s+
1microsecond lifetime. Exact existing UTC helper moved unchanged to common
alert-contract-values.ts and re-exported for job callers; archive uses it without
rounding/import cycle. FINAL Node7121df TERMINAL0:431/1968.54ms; later copy-only
clarification, no logic/test change or settled Node rerun. Final lintd2ab60/
formatba25c5/types-build800d17 clear:main497.04kB/lazyAlerts126.68kB/reverse28.79kB/
no warning. DTO/restore/fixed GET/account/safe503+401/aborted late401 pass. Node
DOES NOT mount React/forms/checkbox/focus/keyboard/StrictMode/responsive behavior.
No old frontend test changed. Full changed/new production/runner/test/old-test
diffs self-reviewed, NOT independent acceptance. Slices overlap, NEVER sum;
unchanged491reference/89.22s retained. See alerts-archive-request-recovery.md.

All source/tests/docs SAVED/STAGED at closeout, cached whitespace/inventories clear,
no active author/check. NativeGoal inspected01:32 old paused unfinished unchanged;
no false completion/duplicate/app-storage edit. Ordinary allowed73%primary/84%
secondary USED01:32UTC, not unavailable. No Claude/subagent/denied commit retry.
No independent/mounted/native/optional PostgreSQL/consolidated/full-product/
deployment acceptance.

NEXT: operator incident request recovery under incidents-request-recovery-plan.md
is source-backed DESIGN ONLY; no incident journal/code/proof claimed. Preserve
reserved101st operator close at recording limits and never infer healthy/shared
cause. More sources/rules/dependency dedupe/scheduling/synthetic adapters, notice
archive/reopening and broader6–13 remain unfinished. History remains bounded/
incomplete; relatedItems11.4 wire unresolved DESIGN ONLY. Missing live setup does
not block independent local work. Preserve every prior checkpoint/denial.

## Previous saved checkpoints (CURRENT above takes precedence)

CURRENT 2026-10-25 00:39 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Bounded durable request recovery for BOTH endpoint and job-kind maintenance is
implemented/local-green. Valid same-session/literaltrue originals are consumed
once before the existing separate atomic configuration save. Full proposal/family
claim; immutable original history while capacity permits. Later save rollback
leaves recorded Unknown. No replay, consent restore or absence/noncommit inference.

Permanent history1500/owner/25000global across both families is NONBLOCKING:
existing scheduling/last cancellation still work at the recording limit, without
a new history row. Actual positive duties<=1200/owner/20000global; receipt-FK
claims<=21000 derived, no new receipt family/253000 shared duty change. Permanent
rows have no receipt/source FK, TTL/delete/reset. Manual20-position owner/family
pickers and exact GETs survive receipt cleanup/new sign-in; corrupt links stay
Unknown/limited, originals withheld with honest empty continuation. Restoration
sends nothing, locks Unknown, preserves other duties and cannot regress applied.
No mount read/poll/global auto-gate/native/source call or external send.

0022 adds2tables/FK/index; unchanged0021 preflight extracted before first DDL,
plus new history/claim/offline guards. Physical0021 original request/parent/claim
payloads/index/FK preserved. Seven old schema-head21->22 expectations only;
other old assertions and actual0021 offline test retained. Existing receipt/result
predicate extracted unchanged; original state/window/revision/current-final lease/
time/atomic head+audit+receipt guards retained.

First green owned36871/c70294:272backend/165.86s. Added final cases exposed only
a new test's expected refusal ordering: owned70108/da58c1 TERMINAL1,
1failed/276passed/168.37s; older private receipt guard correctly refused first.
Kept that check and isolated new guards with explicit physical fixtures.
FINAL formatter91315c then owned25875/11d4c9/a9e3ab TERMINAL0:
279backend/166.78s/Ruff61. Both family lifecycles100 schedule/99 cancel + full
owner/global history permit final200th cancellation, preserve old199audits and
refuse replay.1301/24801 cap rows are count fixtures, not public request lifecycles.
Real SessionStore registration/save rollback, same-ID race, cancellation drain,
cleanup/FK cascade, ownership/new-session/corrupt/empty/final-read revocation pass.
Initial formatter699a8c and check6483fc only found a missing new COOKIE import;
no tests ran/no old-production red claim. All current production/new-test/runner/
old-test diffs self-reviewed; self-review is NOT independent acceptance.

FINAL frontend3b153d TERMINAL0:424/1899.8941ms; lint4da6d7/format06df15 clear.
Types/build eab866:main497.04kB/lazyAlerts118.94kB/reverse28.79kB/no warning;
unchanged production after that build, later test-only addition green. Actual GET/
scope/account/safe503+401/aborted late401/no replay restoration checks pass.
Node DOES NOT mount React/forms/checkbox/focus/keyboard/StrictMode/responsive UI.
No old frontend test changed. See alerts-maintenance-request-recovery.md.
Overlapping slices NEVER sum; unchanged491reference/89.22s retained.

All source/tests/docs SAVED/STAGED at closeout; cached whitespace and inventories
checked, no active author/check. NativeGoal inspected00:38 old paused unfinished,
unchanged/no false completion/duplicate/app-storage edit. Ordinary allowed57%
primary/81%secondary USED00:38UTC; not unavailable. No Claude/subagent/denied
commit retry or outside-skill/access workaround. Independent/mounted/native/
optional PostgreSQL/consolidated/full-product/deployment acceptance pending.

NEXT: archive request recovery under alerts-archive-request-recovery-plan.md is
source-backed DESIGN ONLY; no archive journal/code/proof claimed. Establish
original-ticket/full-selection/result/final-time regression evidence, nonblocking
archive-reopening history, then separate incident request recovery preserving
101st operator close. More sources/rules/dependency dedupe/scheduling/synthetic
adapters, notice archive/reopening and broader6–13 remain unfinished. Existing
history is bounded/incomplete; relatedItems11.4 transport unresolved DESIGN ONLY.
Missing live setup does not block independent local implementation.

## Prior checkpoints (preserved; CURRENT above takes precedence)

CURRENT 2026-10-24 23:57 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Bounded durable recovery for ORDINARY ALERT EVALUATION requests is implemented/
local-green. Valid same-session/literal-confirm previews are consumed once before
the existing atomic evaluation. A receipt-lifetime claim binds the full original
proposal; permanent original request history is also saved while capacity allows.
A later evaluation rollback leaves a recorded request Unknown; neither entry nor
absence proves commit/noncommit. No replay or consent restoration.

Permanent bounds2500/owner/125000global sit above existing positive evaluation
duties2202/owner/111000global. At a full journal, evaluation/101st settlement/
archive reopening STILL work through all existing authority/evidence/business
guards, with no permanent request entry. This incomplete tracking is disclosed in
the picker AND confirmation. No new receipt family or business-cap gate.
Claims are bounded by evaluation receipts/pending previews (<=112000 derived);
FK cascade removes them during existing cleanup. Permanent rows have no source/
receipt FK, TTL/delete/reset. Older/unreachable/at-cap requests may remain absent.

Owner-only storage GETs /api/alerts/requests and /requests/{id}; explicit20-row pages,
strict full original/evidence/time/outcome binding; corrupt links stay Unknown/
limited and corrupt originals are withheld, including empty-with-next. Source/
receipt pruning, archive and new sign-in preserve recorded requests. Manual
restoration makes Unknown the current locked evaluation, never sends a request
or revives consent, preserves other local duties and cannot regress known applied.
No new picker mount read/poll/global auto-gate or native/external call.

0021 adds two tables/one FK/owner index; unchanged0020 preflight is extracted and
runs before first DDL, plus new claim/request/offline guards. Physical0020 request
payload/index preserved. Existing apply adds original ticket/time/state/claim
binding and final expiry/backward-clock/maintenance-boundary rollback. Seven old
head20->21 expectations only; all other assertions/actual0020 offline imports kept.

First formattera7b77b and owned49112/1cd4dc/597a2c exit0:253/146.10s.
Final source-pruning/window-start/fresh-concurrency cases: formatter4842f6 exit0;
FINALowned44370/25db98/fb2f8b TERMINAL0:255backend/147.87s/Ruff55.
Production health serialization with synthetic SEEDED terminal jobs/ASGI/migrated
SQLite, not new queued/live collection. Actual100 evaluations -> full owner/global
journal ->101st settlement succeeds, no replay, old100events unchanged, then archive
and new opening still succeed.2400/124900 cap rows are count fixtures, not full
journal lifecycles. Authority/time rollback, cascade cleanup, sign-out read revocation,
source/new-session recovery, corrupt/empty pages and cancellation drain pass.

Initial frontend4af856:407old tests pass/one new file fails before its7cases load;
build0f7a22 flags two TS1294 parameter properties. Corrected new constructor to the
existing explicit-field pattern, no assertion change. Intermediate414/1981.5476ms passed, then review regression329a69 TERMINAL1:
415/414pass/1fail/1795.2702ms exposed an untrusted account-change error suffix.
Only a private local context-change type now keeps a fixed account message; other
upstream text uses a fixed unavailable message. The later fallback-classification
assertion is final-green only. FINAL6326ad TERMINAL0:415/1911.6569ms;
lintc1e2b7/format863ace/types-build603765 clear; main497.04kB/lazyAlerts109.48kB/
reverse28.79kB/no warning. DTO/controller/actual GET/account/
safe503+401/aborted late401 checks pass. Node does NOT mount checkbox/forms/focus/
keyboard/StrictMode/responsive UI. Full new/changed source/migration/runner/test/
old-test diffs self-reviewed, NOT independent acceptance. See
alerts-evaluation-request-journal.md. Slices overlap; NEVER sum.491reference/89.22s
retained without settled rerun.

ALL source/tests/docs SAVED/STAGED at closeout; cached whitespace/inventories clear,
no active author/check. Ordinary allowed30%primary/77%secondary USED23:47UTC.
NativeGoal inspected23:08 old paused unfinished unchanged; no false complete/
duplicate/app-storage edit. Cell396 docs-compose approval review timed out, no
action assumed; ONE identical approved tool/path retry succeeded, no bypass.
No Claude/subagent/denied commit retry. Independent/mounted/native/optional
PostgreSQL/consolidated/full-product/deployment acceptance remains pending.

NEXT source-backed design/implementation: maintenance + job-maintenance request
recovery, then archive/incident requests, preserving cancellation/settlement/
operator close at tracking limits. Do not apply job-notice hard100cap to critical
existing recovery. Ordinary evaluation tracking is bounded/nonblocking, NOT complete
historical coverage. Additional rules/sources/dependency dedupe/scheduling/synthetic
adapters, notice archive/reopening and all broader6–13 remain unfinished.
RelatedItems11.4 wire remains unresolved DESIGN ONLY; do not guess or wait solely
for live setup. Preserve all prior checkpoints, source/command/artifact denials.

Older dated checkpoints are historical where superseded above.

CURRENT 2026-10-24 22:32 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Permanent accepted-request tracking for JOB NOTICE saves is implemented/local-green.
A valid same-session/literal-confirm request first commits its immutable owned
original proposal/reference, then enters the existing separate atomic notice save.
A later save rollback keeps the request Unknown. Registration never proves commit
or noncommit. Repeated use of its preview ID refuses before another save; no replay.
Current/final lease/time/source/config/window guards and notice+receipt rollback hold.

Owner-only storage GETs /api/alerts/job-notices/attempts and /attempts/{id},
explicit20-row pages plus continuation, exact full-proposal/outcome correlation.
Missing/older/unreachable/corrupt evidence remains Unknown; no legacy backfill,
source/native read, activity extension or external send. Manual UI inspection/
restoration sends no POST and restores no consent; current unknown references
cannot be replaced, known applied state cannot regress. No mount read/poll.
Only job-notice applies are covered: maintenance/evaluation/archive/incident
requests remain unjournalled. This is manual restoration, not global auto-blocking.

100 lifetime request rows/owner across kinds/10000global; failed requests can reach
this cap before the separate notice cap. Capacity refuses new registration before
notice save and preserves existing recovery. No TTL/delete/dismiss/archive/reset.
No new receipt family; earlier<=253000 shared ticket duties remain, plus<=10000
journal rows. 0020 adds one table/owner index, preserves physical0019 notices/
unique constraint and invokes unchanged extracted0019 duty preflight before any
downgrade DDL; new journal duties/offline bind also refuse.

Formatterca6ead and first owned51892/e30480/5ee336 exit0:239/123.51s.
Three extra concurrent/cancellation/corrupt-positive cases added; formatter6545f0
exit0. FINALowned99671/8e0118/185cad TERMINAL0:242backend/124.59s/Ruff50.
Real queued synthetic failures/ASGI/migrated SQLite, two-stage cancellation drain,
same-ID one-request/one-notice, final registration lease rollback, notice rollback
retains request through cleanup/new sign-in, source/owner/time/corrupt/empty page
and delayed read sign-out proof.99/9999 cap rows are count fixtures, not full
public lifecycles. Seven old schema-head19->20 expectations only; all other old
assertions and actual0019 offline test preserved. No old-production red claim.

FINALNodedbedc1 TERMINAL0:407/1843.0996ms; lintb7226c/formatb893a4/types-build7e4c16
clear; main497.04kB/lazyAlerts101.48kB/reverse28.79kB/no warning. Contract,
controller and actual GET/account/error guards pass. No old frontend test changed.
Node does NOT mount JSX/checkbox/forms/focus/keyboard/StrictMode/responsiveness.
Complete new/changed production/migration/runner/test and old-test diffs self-reviewed;
not independent acceptance. See job-notice-attempt-journal.md. Overlapping slices
NEVER sum; unchanged491reference/89.22s retained without settled rerun.

All source/tests/docs SAVED/STAGED at closeout; cached whitespace/inventories checked.
No active author/check, Claude/subagent dispatch or denied commit retry. NativeGoal
inspected22:13 old paused unfinished unchanged; no false completion/duplicate/
app-storage edit. Ordinary Codex allowed9%primary/74%secondary USED22:31UTC.
No independent/mounted/native/optional PostgreSQL concurrency/consolidated/
full-product/deployment acceptance. Step9 and broader6–13 remain unfinished.

NEXT actual design/work: extend durable request recovery to remaining alert action
families from their actual source, WITHOUT stranding existing health settlement,
maintenance cancellation or incident close at a journal capacity limit. Do not
blindly reuse this notice-only100cap for critical existing recovery actions.
Additional sources/rules/dependency dedupe/scheduling/synthetic adapters, notice
archive/reopening and wider monitoring/content/governed administration/security/
Explorer/Windows/readiness capabilities remain. RelatedItems11.4 transport remains
unresolved DESIGN ONLY; no guessing or waiting solely on missing live setup.

Earlier checkpoint text is historical where superseded above.

CURRENT 2026-10-24 21:58 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Private failed-job notices and separate job-kind maintenance are implemented/
local-green across storage/API/UI. Choose a retained owned failure, explicitly
read policy, preview, literal true confirm/apply once, recheck receipt/durable
record. Unique canonical owner+job dedupe; immutable original proposal/result
survive source/receipt cleanup and new sign-in. Failed job is not component health
or shared cause. No native action, external send, automatic evaluation or replay.

Four fixed job policy keys are separate from public Portal/Sharing health rules.
Exact source/proposal/maintenance/window witness, two-minute expiry, shared admission
and current/final lease/clock/source checks; atomic notice+receipt rollback on
final expiry, maintenance boundary or lost authority. [start,end) suppression
removes only the new in-app entry, preserving the historical failure.
100 lifetime notices/owner across kinds/10000global; no archive/prune/reset.
Existing maintenance100schedules/policy/10000global/1000heads/20000audit and
shared1000pending/8owner duties are reused; <=253000 combined duties.
0019 adds one table/unique owner+job key, preserves physical0018 correlations/
payloads and refuses older/new duties before first downgrade DDL/offline bind.

Actual intermediate receipt red owned66115/ee200b TERMINAL1:
1failed/224passed/119.52s, changed result ID accepted; exact shared binding fixed.
ID was first failing loop case; later changed time/window final-green only.
After225/118.48s, three final rollback/downgrade cases added. Formatterb03881 exit0.
Owned65735 final output was lost during tool truncation; no artifact recovery or
guessed result. Repeated same approved runner for unresolved proof:
FINAL owned36697/019189/fb3ebf TERMINAL0:228backend/121.09s/Ruff45.
Real synthetic queued jobs/ASGI/migrated SQLite;98/9998 cap rows are count fixtures,
not100/10000 public lifecycles. Shared maintenance capacity tests pass; no separate
100-window job-policy lifecycle or optional PostgreSQL concurrency proof.
One formatter/check pair failed Ruff on a new import; no tests ran/no red claim.

Client fixture setup initially2failed/399; corrected chronology, assertions kept.
Actual intermediate ff44df:399/398pass/1fail/1859.1625ms accepted59.999999s
maintenance; exact microseconds fixed. First assertion failed, later matrix
fields final-green only. FINAL4f54c5 TERMINAL0:401/2015.1129ms plus
lintfab293/format517753/types-buildbce089 clear; main497.04kB/lazyAlerts95.59kB/
reverse28.79kB/no warning. Exact outcome binding, consent consumption/unknown lock,
explicit record/history, safe errors/account abort/late401 guards. Node does NOT
mount JSX/checkbox/forms/focus/keyboard/StrictMode/responsiveness. Six old schema
head expectations18->19 only; all old preservation assertions retained.
Full source/new-test/runner/old-test diffs self-reviewed; not independent acceptance.
See job-notice-implementation.md. Overlapping slices NEVER sum;491reference/89.22s
retained without settled rerun. Step9 and broader6–13 remain PARTIAL/unfinished.

All source/tests/docs SAVED/STAGED at closeout; cached whitespace/inventories checked.
No Claude/denied commit retry. NativeGoal inspected old paused unfinished unchanged;
no false complete/replace/duplicate/app-storage edit. Latest ordinary Codex usage
allowed97%primary/72%secondary USED22:01UTC, not unavailable. No active author/check. Independent/mounted/native/consolidated/product/deployment
acceptance is pending. NEXT prepare actual source-backed permanent unresolved-
attempt journaling design (current locks/references are page-held), then implement;
additional sources/dependency dedupe/scheduling/synthetic adapters and broader
monitoring/content/governed administration/security/Explorer/Windows/readiness gaps
remain. Do not repeat the completed failure reader/notice workflow or guess
relatedItems11.4 transport. Missing live setup does not block independent local work.

Historical checkpoint details follow; CURRENT above supersedes their unfinished-notice statements.

CURRENT 2026-10-24 20:42 UTC — CODEX DIRECT, NO CLAUDE; English communication.
Saved job failure evidence is implemented/local-green across owner-only storage,
API and the existing lazy Alerts route. Explicit20-position pages inspect only
retained failed collection jobs, with one continuation witness and a10020-position
inspection cap. Valid historical failures survive missing/foreign/inconsistent
traces; only exact owned failed job/operation/time matches create trace links.
Unknown kinds/unusable/future metadata are withheld with honest limited/empty/
cap flags. No result/message/summary bodies, health/cause inference, auto read,
notification, retry, schema/index/retention/configuration/native action or source
write. Session reads are non-activity with current/final authority and before/
after client account binding, abort/late reply withholding and fixed safe failure
messages. See docs/alerts-job-failure-evidence.md.

Worker own-deadline attribution was corrected first. Actual old-production red
e66560 TERMINAL1:3failed/2.10s, all false30-second budget messages before/after
steps and an inner deadline. Retained expired() guard preserves unrelated failure
as safe CONSOLE_INTERNAL; genuine outer expiry remains TIMEOUT. Worker-only
owned79469/bd4510 TERMINAL0:208/111.07s/Ruff34 retained, superseded by combined proof.

Failure-review initial owned33501/cabc7b TERMINAL1:2failed/211passed/115.74s,
new fixture assumptions only (identity.username and anonymous403). Intermediate
owned57438/63d826:1failed/212passed/114.95s retained the wrong anonymous401
expectation; inspected source policy and corrected the new test to exact403
SIGN_IN_REQUIRED plus separate unknown-session401. No auth behavior changed.
FINAL owned82561/c49319/b45989 TERMINAL0:213backend/115.27s/Ruff38, formatter9423aa.
Actual queued failed-Unknown/succeeded-Down, readonly SQL/owner/case/Portal scope,
trace uncertainty/future time, bounded empty pages, real sign-out/new sign-in
proof passes.20unknown/10021cap rows are SQL count fixtures, not public lifecycles.

Client intermediate continuation red82f130:392/391pass/1fail/1823.9781ms;
privacy reda359bd:393/392pass/1fail/1802.3024ms exposed gateway503 detail.
Each loop stopped at its first new failing case; later fields/malformed200 case
are final-green only. FINAL57e708 TERMINAL0:393/1804.5474ms; linte6de33/
format026d51/types-build209174 clear, main497.04kB/lazyAlerts75.97kB/reverse28.79kB,
no warning. Node does NOT mount JSX/forms/focus/keyboard/StrictMode/responsiveness.
Complete production/new-file/runner/test and existing-file diffs self-reviewed;
no existing test assertion/source changed. Self-review is not independent acceptance.
Overlapping213/208/204 and393/392/387 slices NEVER sum;491reference/89.22s retained
without settled rerun. New N6/N7/N8/alerts independent acceptance remains pending.

Failure NOTIFICATION rule/dedupe/own maintenance/durable save is NOT implemented.
NEXT actual local work is its explicit preview/literal-confirm/apply/recheck,
source witness/unique owner+job dedupe/owned audit/receipt/positive outcome recovery
under docs/alerts-job-failure-plan.md; establish real capacity/shared ticket duties
and separately scoped job-kind maintenance before fixing bounds/schema. Do not
repeat the completed evidence reader or infer bulk/native admin jobs exist.
Permanent unresolved-attempt journaling, other alert sources/scheduling/synthetic
adapters/dependency dedupe and broader6–13 remain unfinished. No independent/
mounted/native/consolidated/full-product/deployment acceptance.

All source/tests/docs SAVED/STAGED at closeout; preserve every older checkpoint.
No denied commit retry or Claude dispatch. NativeGoal inspected20:10 old paused
unfinished, unchanged; no false complete/replace/duplicate/app-storage edit.
Latest ordinary allowed57%primary/66%secondary USED20:38UTC, not unavailable.

CURRENT2026-10-24 19:45UTC — CODEX DIRECT, NO CLAUDE; English communication.
Durable positive evaluation outcome recovery is implemented/local-green across
storage/API/UI. New committed events atomically retain their original public
preview ID/proposal beside the unchanged immutable event payload. Owner-only,
storage-only exact read and20-event explicit picker survive receipt cleanup,
archive and new sign-in. Missing/legacy/unlinked/corrupt records stay unknown;
no backfill guess, noncommit inference, native read, POST replay or consent restore.
Current unknown preview resolves only from an explicit bound saved record with
the same original window/full evidence/proposal. New schema0018 adds2nullable
columns/unique preview-ID index, preserves prior payloads and preflights older
duties/correlation loss before downgrade DDL; offline downgrade refuses.

Initial backend owned45092/b41cb0 TERMINAL1:3failed/63passed/63.79s exposed
preflight reason ordering and an old-schema fixture selecting new columns.
Next56815/c46765 TERMINAL1:1failed/197passed/106.91s found the second legacy
column fixture. Corrected production preflight order and explicit old physical
columns, retaining all old preservation assertions; five current-head17->18
expectations updated. Then201/111.71s. FINAL owned10071/56e42d TERMINAL0:
204backend/111.90s/Ruff32 after formatter1aeb19. Actual cleanup/new sign-in/archive,
ownership/closed paging/no native/activity extension, delayed read revoked by
real SessionStore sign-out, empty limited pages, strict corrupt-pair refusal,
physical0017 payload preservation/new index and offline/before-DDL refusal pass.
20legacy page rows and physical legacy payload markers are SQL fixtures, not
public evaluation lifecycles.

Client setup186b5a failed1/386pass because a new mock used .restore instead of
.mock.restore; final late401 branch had not executed yet. After setup correction
387/1839.3669ms. Actual intermediate guard RED83fffb TERMINAL1:
387/386pass/1fail/1826.8875ms accepted a shifted window before the new exact
guard; the later full-evidence loop variant is final-green only. FINAL7bc0d2
TERMINAL0:387frontend/1871.5943ms. Lint e805fc/format ca8a8e/types-build c88c2b
clear; main497.04kB/lazyAlerts69.76kB/reverse28.79kB/no warning. Final wording
separates a committed save from Unknown health. Node does not mount JSX/focus/
forms/StrictMode/responsive behavior. Full changed/new source, runner and old-test
diffs self-reviewed; self-review is not independent acceptance.

All source/tests/docs SAVED/STAGED; prior491reference/89.22s retained without
settled rerun. Slices overlap, NEVER sum. Durable positive recovery/picker is done
locally, but permanent unresolved-attempt journaling beyond retained previews is
NOT implemented; old8 local unknown refs remain page-held. Other rules/sources/
dependency dedup/scheduling/synthetic adapters and broader6–13 remain unfinished.
No independent/mounted/native/consolidated/full-product/deployment acceptance.
See alerts-durable-outcome-recovery.md. No Claude dispatch or denied commit retry.

CURRENT2026-10-24 18:28UTC — CODEX DIRECT, NO CLAUDE; English communication.
Bounded address coverage is implemented/local-green: current item metadata url
and case-insensitive configuration url/serviceUrl/layerUrl fields. A positive
metadata path can survive a completed unreadable configuration response. Rejected
metadata URLs and non-comparable addresses keep URL evidence incomplete; valid
independent positives remain. Separate typed URL-comparison uncertainty preserves
accepted item-ID/asset/picture behavior and notes. Arbitrary custom fields/code/
resources, native version-specific layouts, global/transitive/registered indexing
and relatedItems transport remain unassessed. No target URL fetch/persistence,
extra native request, schema/cursor/retention/gate/budget increase or auto replay.

Actual pre-production RED owned22517/2a1ddc TERMINAL1:3failed/106passed/26.93s:
metadata/alias positives absent and2 non-comparable address cases incorrectly
unflagged. Maxfail3 stopped before later metadata/unit variants. Intermediate
owned41219 TERMINAL1:2failed/488passed/90.44s caught whole-configuration scope
regression; old assertions retained. A formatted replacement did not land;
owned82652 TERMINAL1:3failed/182passed/31.42s still showed that branch. Exact
fresh-source correction landed/read back before final check; no approval bypass.
FINAL owned96164/5faa19 TERMINAL0:491backend/89.22s/Ruff23. Real synthetic route
checks cover metadata despite unreadable config, alias fields, malformed and
non-comparable metadata/configuration, fixed8GET example.test-only reads, unchanged
index and no selected URL/secret persistence. Scope/credential tests pass.
Frontend text-only change: lintd4aa26/format ef29a1/types-build906d1c clear,
main497.04kB/lazyAlerts63.21kB/reverse28.79kB/no warning. Prior381frontend/
1933.7264ms retained without settled Node rerun; tests do not mount JSX/copy.
Full changed source/new-test/old-test diffs self-reviewed; no old assertion changed.
See reference-address-coverage.md. No independent acceptance substitution.

All source/tests/docs SAVED/STAGED; cached whitespace/inventories checked together.
Prior N8/ordinary-alert projection and all older checkpoints preserved. Overlapping
slices NEVER sum. N6/N7/N8 and later alerts independent acceptance remain pending;
no Claude dispatch. Durable unknown reconciliation/picker, additional alert rules/
sources/dedup/scheduling/synthetic adapters and broader6–13 remain unfinished.
No native/mounted/consolidated/full-product/deployment acceptance.

CURRENT2026-10-24 17:22UTC — CODEX DIRECT, NO CLAUDE; communicate in English.
N8 display bounds are implemented/local-green. Item-ID and explicit URL reverse
matches retain at most3 paths and carry a strict per-match paths_truncated flag
only when additional distinct current paths were observed. Both views show an
omission notice; no hidden total/completeness/deletion inference. Old replies
without the optional flag project false. Shared item metadata projects only
nonnegative exact integers through2^53-1; unusable modification time becomes null,
preserving the visible item/positive reference without rounding or extra reads.
No storage/schema/cursor/retention/native/action/gate/budget change.

Actual backend RED owned67100/71d1b3 TERMINAL1:3failed/103passed/23.08s, URL4/10
path omissions and unsafe modified_ms; maxfail3 stopped before shared timestamp
matrix. Item-ID branches follow URL assertions, so their old-tree red was not
executed. Actual client RED562125 TERMINAL1:381/380pass/1fail/1805.0789ms stopped
at the first item-ID flag case; later fields/URL parser final-green only.
FINAL owned71399/6123f0 TERMINAL0:480backend/85.18s/Ruff23; frontend319960
TERMINAL0:381/1933.7264ms, lintd42d36/format9f2774/types-build2487ff clear,
main497.04kB/lazyAlerts63.21kB/reverse28.50kB/no warning. Complete source/new-test/
old-test diffs self-reviewed; all old assertions retained. Node does not mount
React or prove notice placement/focus/responsive behavior. Self-review is not
independent acceptance; see reference-display-bounds.md.

Prior ordinary-alert full response projection is SAVED/STAGED:379/1789.0093ms
and quality/build. No settled alert-backend rerun;195incidents/104.58s retained.
Overlapping slices NEVER sum. N6/alerts/N8 independent acceptance pending; no
Claude dispatch. Durable unknown reconciliation/picker, N7 metadata/custom/
noncomparison addresses, relatedItems11.4wire and all broader6–13 remain.
No independent/mounted/native/consolidated/full-product/deployment acceptance.

CURRENT2026-10-24 17:12UTC — CODEX DIRECT, NO CLAUDE; English communication.
Full ordinary-alert response projection is implemented/local-green: bounded
allowlisted status/evidence/evaluation/history/preview/receipt fields, fixed
policies/counts, UTC timestamps, active/inbox/suppression consistency and exact
two-minute microsecond receipt boundaries. Unknown evidence stays unknown;
extra response fields are dropped, malformed successes withheld without replay.
Initial 4c98b9 TERMINAL1:379/378pass/1fail/1856.7965ms was an additive current-wire
fixture count conflicting with an older fallback-capacity test. That test now
explicitly omits the optional count; capped fixtures carry100/101. Every old
assertion is retained; no old-tree production red is claimed.
FINAL bf05ca TERMINAL0:379frontend/1789.0093ms; lint90c92a/format5bd4a7/
types-build4bfb84 clear, main497.04kB/lazyAlerts63.21kB/reverse28.12kB/no warning.
Backend unchanged:195incidents/104.58s and467reverse/82.52s retained without settled
rerun; overlapping slices are never summed. Full changed/new-file source and
old-test diffs self-reviewed. Node does not mount React; self-review is not
independent acceptance. See alerts-response-projection.md for exact scope.
Durable unresolved-reference reconciliation/picker, more rules/dependency-aware
dedup/scheduling/synthetic adapters, N7/N8 and broader6–13 remain unfinished.
No independent/mounted/native/consolidated/full-product/deployment acceptance.
Latest human requires English and prohibits launching/resuming Claude.

CURRENT2026-10-24 15:25UTC — CODEX DIRECT, NO CLAUDE: private operator incidents
implemented/local-green. Choose owned saved openings (including archived), title,
immutable plain notes/timeline and operator resolution through exact preview/
literal confirmation/apply/recheck/receipt or durable record. Underlying health
alerts/inbox/evidence remain unchanged; grouping is not inferred cause or health.
100incidents-owner/1000global/10members/100ordinary timeline+one reserved close;
<=243000 combined ticket duties.0017 preserves earlier state and preflights older
downgrade duties before DDL. Verified historical evidence survives an unreadable
current head; current state stays unknown.
FINAL195backend/104.58s/Ruff28 and372frontend/1866.4037ms plus lint/format/types/
build; main497.04kB/lazyAlerts60.07kB/reverse28.12kB/no warning. Node does not mount
React. Only four old schema-head expectations0016->0017 changed; all other old
assertions retained. See private-incidents.md for exact manifest/failures/limits.
No independent/native/mounted/consolidated/product/deployment acceptance.
Full ordinary-alert DTO/durable unknown reconciliation/more rules/dependency-aware
dedup/scheduling/synthetic adapters/N7/N8 and broader6–13 remain. Old entries below
are historical where superseded; no Claude dispatch or denied command retry.

CURRENT2026-10-24 14:35UTC — CODEX DIRECT, NO CLAUDE: private fixed-policy
maintenance implemented/local-green. Explicit UTC schedule/cancel preview,
literal confirmation/apply/recheck, exact receipt or durable audit. Evaluation
time [start,end) suppresses only new in-app opening/recovery entries; alert state/
evidence remain recorded, unknown stays unknown, no deferred send/replay/native/
external call. Separate configuration revision fences evaluation/archive, exact
saved action/window witness and final suppression comparison;0016 preserves old
state and refuses active/archive/maintenance downgrade before DDL.
FINAL180backend/97.75s/Ruff21 and365frontend/1885.6238ms, lint/format/types/build
clear, main497.04kB/lazyAlerts39.79kB/reverse28.12kB/no warning. See
alerts-maintenance.md for actual failures/corrections, exact bounds/manifest and
proof limits. No old assertion weakened; only three old current-head version
expectations0015->0016. Node does not mount React; independent/native/mounted/
consolidated/product/deployment acceptance remains pending. Incidents/more rules/
scheduling/synthetic adapters/full ordinary DTO/durable unknown reconciliation/
N7/N8 and broader6–13 remain. Old entries are historical where superseded.

CURRENT2026-10-24 13:06UTC — CODEX DIRECT, NO CLAUDE: bounded private alert
archive implemented/local-green. Explicit preview/literal confirmation/apply/
receipt or exact durable record; immutable event payloads and active opening/
latest dedup preserved, monotonic revision never reset.100 recent+one recovery
reserve,100/batch,1000 archived/policy/10000global; pending ticket pool1000global/
8owner with bounded applied receipts retained.0015 preserves old alert/index
state and refuses duty-losing downgrade. Actual capacity and clock failures
corrected; FINAL163backend/84.39s/Ruff16 and357frontend/1752.2131ms plus lint/
format/types/build, main497.04kB/Alerts26.99kB/reverse28.12kB/no warning.
See alerts-archive-workflow.md for exact tests, fixtures, bounds and limits.
Node does not mount React. Maintenance/incidents/other rules/scheduling/synthetic
adapters/fullDTO/durable unknown reconciliation/N7/N8 and broader6–13 remain.
No independent/mounted/native/consolidated/product/deployment acceptance.
Older entries below are historical where superseded; no Claude dispatch allowed.

CURRENT2026-10-24 12:22UTC — CODEX DIRECT, NO CLAUDE: reserved settlement is
implemented/local-green.100 ordinary lifetime evaluations plus ONE slot only for
evidence-backed recovery of the existing active alert. Unknown/unchanged/new
opening cannot use it; at101 further evaluation refuses. No deletion, revision
reset, schema/runner/native change. Real100-event ASGI red then final148backend/
45.59s/Ruff11; actual-client red then final350frontend/1725.6899ms plus lint/
format/types/build, main497.04kB/Alerts17.14kB/reverse28.12kB/no warning.
Full changed source/tests reviewed, old assertions preserved. See
alerts-settlement-reserve.md. Ordinary archive/capacity reopening remains
unfinished; active settlement is no longer stranded solely by the100 cap.
Latest human forbids launching/resuming Claude, including prior queued reviews.
Independent acceptance remains pending, not replaced by self-review. No mounted/
native/consolidated/full-product/deployment or broad security acceptance.

CURRENT2026-10-24 05:50UTC: CODEX fallback explicit unknown-alert view dismissal
local-green. Fresh same-account receipt/status/history plus literal bound unknown
ack; eight page-local unresolved references preserved,9th refuses; new status/
server preview/consent required, no404 auto-unlock/replay or server history change.
Reproduced failed-parallel-read late401 fixed by final request abort. Three actual
delayed apply/revision/final-authority cases pass with existing backend production.
FINAL145alerts-backend/36.34s/Ruff11;347frontend/1755.8805ms plus lint/format/types/
build, main497.04kB/Alerts16.81kB/reverse28.12kB/no warning. All older assertions
retained;467reverse unchanged/no settled rerun; slices overlap. See
alerts-unknown-dismissal.md. SAMEf19 thenSAME08 N6 thenSAME782 ONE combined alerts
reply/dismissal/cancellation review only after ACTUAL09:10UTC reset/no writer.
Safe100cap/archive/maintenance/fullDTO/durable reconciliation, N7/N8 and broader
6–13 remain. No independent-new-delta/native/mounted/consolidated/product/
deployment/broad security acceptance. Preserve all saved/staged checkpoints.

CURRENT2026-10-24 05:25UTC: CODEX fallback alert reply/state binding local-green:
actual4fail/336pass red, final340frontend/1879.1148ms plus lint/format/types/build,
main497.04kB/Alerts11.69kB/reverse28.12kB/no warning. Wrong apply/receipt outcomes
withheld, nonterminal receipt stays unknown, applied ticket cannot become reusable.
All old assertions retained. Backend467reverse/82.52s/Ruff23 and142alerts retained,
no settled rerun. N6 and new alert delta await SAMEf19/SAME08/SAME782 source reviews
after ACTUAL09:10UTC reset; no early Claude retry. Earlier closures preserved.
Missing-receipt local dismissal plan is DESIGN ONLY; safe cap/archive/maintenance,
N7/N8 and broader6–13 remain. No mounted/native/consolidated/product/deployment or
broad security acceptance. See CURRENT continuation and alerts-reply-binding.md.

CURRENT2026-10-24 05:10UTC: Four queued source reviews + later URL nit closure are
accepted locally with explicit limits (69address/picture70920,08URL70411/73609,
f19forward94106,NEW782alerts55814). New N6 budget trace correction is local-green,
NOT independently accepted:467reverse/82.52s/Ruff23, nativeTIMEOUT remains NETWORK,
own REFERENCE_OBSERVATION_TIMEOUT maps TIMEOUT with504/fixed messages retained.
Claude saved production/tests before ACTUAL session limit24804 reset12:10Cairo/
09:10UTC; Codex fallback aligned one old reason assertion and verified/docs.
Latest336frontend/1852.0103ms/quality/build/main497.04kB/reverse28.12kB retained,
no settled rerun. SAMEf19 then SAME08 N6 review only after actual reset/no writer.
N7/N8, alerts receipt/reply/capacity/maintenance and broader6–13 remain unfinished.
No native/mounted/consolidated/full-product/deployment acceptance or broad security
checklist signoff. See CURRENT continuation and reference-budget-traces.md.

CURRENT2026-10-24 04:27UTC: Address-evidence + narrow picture-resource source closure
accepted with limits, SAME69/owned70920 TERMINAL0. Claude authored picture tests/
correction, Codex actual red then final298content/44.91s and465reverse/78.86s/Ruff23,
complete old-test/source/doc diffs reviewed. Relative image names only under exact
esriPMS/esriPFS; malformed/service/item/credential/wrong-type evidence remains
unknown and historical-edge safety holds. No frontend change/settled rerun;332/
1773.2954ms/quality/build retained. SAME08 combinedURL, SAMEf19 forward and NEW
alerts source reviews remain queued; N6/N7/N8 and broader6–13 unfinished. No broad
security/native/mounted/consolidated/product/deployment acceptance. See CURRENT
continuation and reference-address-evidence-independent-review-2026-10-24.md.

CURRENT2026-10-24 01:25UTC: First saved public-health alerts workflow implemented
by CODEX fallback during ACTUAL Claude limit until04:10UTC/07:10Cairo. Explicit
private preview/confirmation/evaluation and durable in-app history, zero native/
external calls. Unknown evidence stays insufficient; job pruning preserves open
obligations.142backend/36.96s/Ruff11 and332frontend/1796.4093ms/quality/types/build,
main497.04kB/lazyAlerts11.35kB/no warning.0013-to0014 synthetic index preservation
and active downgrade refusal proved. No independent/mounted/native/consolidated/
product acceptance. Step9 partial: maintenance/incidents/other sources/channels/
scheduling/safe cap management still owed. See alerts-saved-health.md and CURRENT
continuation for exact proof/remaining review queue; all older checkpoints retained.

CURRENT2026-10-24 00:24UTC: URL N1–N5 follow-up local-green431reverse/74.91s/Ruff23
and323frontend/2381.1272ms plus lint/format/types/build, main496.64kB/reverse27.77kB.
Claude authored source and partial rework; ACTUAL limit owned33348 terminal1 reset
07:10CairoOct24/04:10UTC, no early retry. Codex fallback reviewed complete old-test/
source/doc diffs and independently verified saved changes. SAME08 new-delta source
closure pending under claude-reverse-url-followups-closure.md; original review is
not reused. Batch/refresh guards are independently closed SAMEf19 owned29497.
Known N6/N7/N8/forward timeout and broader6–13 remain unfinished; no native/mounted/
consolidated/full-product or broad security checklist acceptance. See CURRENT
continuation and exact review records; keep all prior staged checkpoints.

CURRENT2026-10-23 23:32UTC: Original group/scalar source plus extractor B1 work-bound
correction independently closed with limits by SAME69ee31da/owned66757 terminal0.
Claude authora970 resolved declared Portal scopes once; fail-fast real-extractor
and256/257scalar boundary cases preserve prior assertions. Codex focused271content/
42.33s,162directory/39.45s,412reverse/71.30s plus quality clear;318frontend unchanged.
See item-group-scalar-independent-review-2026-10-24.md for exact evidence gaps.
State/deadline and URL reviews remain queued; native/mounted/full-product not proven.

CURRENT2026-10-23 20:11UTC: CODEX fallback corrected old item-ID lookup's unrelated
TimeoutError classification after real target/source counterexamples. Final
410backend/71.49s/Ruff23files, unchanged318frontend/quality/build retained. Genuine
pre-selection504 and post-selection partial behavior are preserved; raw unexpected
errors no longer become false budget evidence. See reverse-lookup-deadline-hardening.md.
SAMEf19 independent manifest now combines this guard with state-refusal traces
after actual22:10UTC reset. Earlier407URL checkpoint is preserved; no new
independent/native/mounted/product acceptance or broader roadmap completion.

CURRENT2026-10-23 19:55UTC: CODEX fallback added explicit service/layer URL reference
checks over10already-indexed source IDs/page, fresh configuration, <=20fixedGETs/
20s cooperative budget, exact owner/run/revision and final authority. Target URL
never fetched/persisted; no index/schema/cursor/retention write or org-wide coverage.
407backend/72.55s/Ruff23files and318frontend/1744.8339ms/lint/format/types/build
clear, main496.64kB/lazyreverse25.63kB/no warning. Positive/partial/withheld stays
honest; input/account/item/index/status changes withdraw results and no automatic
page/retry/replay occurs. See reverse-url-reference-checks.md. Independent URL,
group/scalar and trace delta acceptance pending ACTUAL Claude reset22:10UTC Oct23;
ordered briefs in CURRENT continuation. Native/mounted/product/consolidated proof
remains pending. Prior scalar269content/162directory/387reverse proof and accepted
checkpoints preserved; this is a bounded step8 extension, not step8 completion.

CURRENT2026-10-23 18:50UTC: Reverse B3 independent source closure is accepted locally;
section source review remains accepted, with runtime limits. NEW item-group reviewer
69ee31da/owned65162 hit ACTUAL Claude limit without a findings report: reset01:10Cairo
Oct24/22:10UTC Oct23; no early retry or independent acceptance claim. Authorized CODEX
fallback hardened directory/profile and item metadata scalar projections with real
native escaped-JSON counterexamples, safe refusal/optional unknown and preserved
valid pairs. Final focused content264/49.72s, directory162/47.16s, reverse378/71.69s
plus scoped quality gates clear. Frontend unchanged311/quality/build, main496.64kB.
Resume same reviewer after reset under claude-item-group-scalar-resume-review.md.
See CURRENT continuation and scalar hardening records. Full roadmap/native/mounted/
consolidated acceptance remains unfinished.

CURRENT2026-10-23: Normal usage/app connection recovered. Section recovery's
independent source review and docs-only closeout are accepted locally; mounted
navigation/render/chunk/focus/action acceptance remains pending. See
section-recovery-independent-review-2026-10-23.md. Reverse final review closed
B1/B2/retention but found B3 refusal/unknown copy; Claude wrote the targeted409
correction and trace-label proof. Final reverse373backend/65.20s and quality gates
pass after strengthening the wrong new native trace-step expectation. SAME
independent B3 closure remains pending. Item-group offline/
query/timeout/Unicode/trace corrections are local-green259backend/43.72s and
311frontend/2412.0734ms plus quality/build (main496.64kB/panel4.09kB); NEW independent
correction closure remains pending. See checkpoint-2026-10-23-review-corrections.md.
Earlier220/307/370 local figures predate these corrections.
Follow CURRENT continuation/owned stdout;6–7 partial,8–13 and full acceptance open.


CURRENT2026-10-22 18:15UTC: Reported item-group sharing is implemented/local-green:
signed-in fixed GET plus lazy automatic item-detail list/group links/refresh;
220backend/307frontend and quality gates, main496.59kB/panel3.65kB/no warning.
Unknown visibility stays unknown; no sharing apply/full matrix/effective-access
proof. Independent source and mounted/native acceptance pending. Normal usage
app connection returned Transport closed; checkpoint saved for normal retry, no
new Claude dispatch. The older actual08:10UTC Claude reset has passed. See current
continuation and item-group-sharing-review.md; wider6–13 remain unfinished.

CURRENT2026-10-22 05:12UTC: Section load/render recovery implemented by Codex
ordinary fallback; final303existing frontend regressions/951.3015ms and quality/
build clear, main496.28kB/no warning. Stable healthy child identity retained; no
automatic reload/action replay. New boundary runtime/mounted and independent
review remain pending; it is not full deployment readiness. Backend unchanged.
See section-load-recovery.md and current continuation for the ordered review queue.

CURRENT2026-10-22 05:02UTC: Private operator-resumed item-ID reverse lookup and
explicit refresh of an already-indexed app/map are implemented/local-green
370backend/303frontend plus quality gates, main495.15kB.
Independent architecture review passed boundaries with two copy findings now
corrected. Final retention/UI/known-source refresh delta review remains queued after Claude's
actual11:10Africa/Cairo reset (08:10UTC), not accepted yet. See current continuation
and reverse-reference-refresh-review.md. URL/layer/registered/transitive/global/
automatic whole-index rescan/full validation/matrix and broader6–13 remain unfinished; no
native/mounted/full-product completion. Ordinary Codex fallback is authorized.
Older checkpoint text below is historical where superseded here.

## Current checkpoint state — 2026-10-22

Gateway/catalogue, automatic metadata and dependency-sharing independent source
reviews are now accepted locally, with exact limits in the three2026-10-22
independent-review records. Claude corrected two gateway timestamp/coverage doc
clauses and the choose-user link wording; Codex reviewed the complete diffs and
final frontend lint/format/types/build (main499.79kB/lazy panel2.03kB, no warning).
Existing593gateway-backend/212content-backend/283frontend scoped local proof is
preserved; no broad new or native/mounted/full-product proof is claimed. Reverse-
reference design is next, not implementation. Wider roadmap remains unfinished.

Dependency broad-sharing comparison is implemented/local-verified by authorized
Codex fallback:212backend/283frontend and quality gates, main499.79kB/no warning.
It automatically highlights audience-review links and preserves unknown/effective-
access distinctions; no new native read or mutation. Independent review is queued
after gateway/catalogue and metadata. See dependency-sharing-review.md. Reverse
indexing, full sharing matrices and broader step8 remain unfinished, as do6/7 and9–13.

Automatic item metadata presence review is implemented/local-verified with194
backend/281 frontend and quality gates; main499.07kB/lazy panel0.69kB, no warning.
This is a read-only slice of step8, not full validation or effective-access proof.
Independent final fallback review is queued after ordinary Claude reset, following
the gateway/catalogue review. See item-metadata-review.md and current continuation.

Certificate catalogue unknown/expiry-policy correction is implemented and locally
verified in the expanded593-test backend slice/quality gates. Frontend unchanged
from278-test gateway proof. Gateway/catalogue final fallback independent review is
queued together after ordinary Claude reset; native/mounted/full-product proof is
pending. See certificate-catalogue-validity.md. The broader roadmap remains open.

Gateway transport/leaf-expiry evidence is implemented and locally verified with
573 backend/278 frontend plus quality gates, main497.94kB without warning. Claude
core work hit its actual session limit; authorized Codex fallback completed the
review/corrections/tests/docs. Independent review of that final fallback delta is
queued after05:20Africa/Cairo, not claimed complete. Native/mounted/full-product
acceptance remains pending. See gateway-evidence.md and gateway-evidence-review.md.

IIS application-pool state/recycle monitoring is accepted locally after complete
Codex source/test/doc review and independent1034 backend/273 frontend checks;
quality gates clear, one existing Starlette TestClient deprecation warning, no bundle
warning. Optional literal selectors, bounded duplicate probes, honest unknowns,
live/saved/hour evidence and lazy pool UI are implemented. Native IIS/provider and
mounted/full-product acceptance remain pending. See iis-pool-monitoring-review.md.

Data Store review corrections and temporary-logging's matching default-role gate
are accepted locally after Claude corrections, complete Codex diff/test/doc review
and independent559 backend/305 logging-authority/257 frontend checks, with quality
gates clear. See data-store-validation-final-review.md. Real11.4 roleId/default-role
representations and native/mounted/full-product verification remain pending.
Next independent gateway fallback review and certificate-catalogue policy correction
remain.6/7 remain
partial and8–13 unfinished. Current role/schedule/source rules remain in continuation.md.

## Latest state — Data Store independent-review corrections, 2026-10-22

Claude is available again on normal signed-in usage. Independent read-only review
returned concrete navigation/uncertainty, projection, retention and UI findings;
Codex checked these and resolved default-role versus custom-role evidence using
official Esri roleId documentation. Same Claude session is correcting the feature
and temporary-logging's matching authority check. Prior529/253 focused green proof
predates this rework. Acceptance and new independent gates remain pending.
See data-store-validation-final-review.md and current continuation for owned execution.
Next scope is IIS pool state/recycles; not implemented.6/7 partial,8–13 unfinished.
Current role policy permits Codex direct implementation when Claude is limited.
The follow-up is ACTIVE hourly at minute10 from00:10Africa/Cairo2026-10-22.

## Latest authorization — Codex fallback active, 2026-10-21

The human now explicitly authorizes Codex to implement directly while Claude is
limited. Older Claude-only/Codex-review-only/wait instructions below are superseded.
Claude remains the normal implementer when available; no competing writer. Codex
has finished the Data Store corrections with529backend/253frontend focused checks.
Independent review of its final delta, native/mounted acceptance and consolidated
product proof remain pending. The scheduled follow-up
starts2026-10-22 at00:10Africa/Cairo, then hourly at minute10. Existing safety/source/
tool/credit boundaries persist. See continuation.md and the Codex fallback checkpoint.

## CURRENT: Work resumed — 2026-10-21 (latest instruction)

The human explicitly resumed: "you can continue now". Scheduled follow-up is ACTIVE.
Accepted restart-indicator and Portal platform/filter-reset proofs below remain.
Federation validation is accepted locally with independent bounded proof below.
Data Store validation is SAVED/UNFINISHED in Claude session786bac44-25b6-4398-8294-41c952802e31.
Owned6088 is TERMINALexit1 after the signed-in session limit (reported reset12am
Africa/Cairo); no active author remains. Previous author523 backend/251 frontend
proof predates the latest partial rework and is not current independent acceptance.
Resume after ordinary availability under claude-datastore-validation-resume-after-limit.md.
Source/tests/UI have no independent proof or acceptance yet. Continue the remaining roadmap
with Claude implementing and Codex guiding/reviewing/verifying, without per-step gates.
The old native Goal lifecycle remains paused; the current repository contract governs.

## Federation validation — implemented with independent bounded proof

Configured-registration-only fixed Portal GETs, strict ID-and-same-configured-site
status admission, documented admin-site/API-root comparison, separate validation
rows/coverage and legacy missing-coverage notice are implemented. Discovered native
addresses never become destinations; generic target trust remains unchanged.
Validation results, Console-host readiness and health remain distinct. Counts show
eligible, retained and omitted scope. Existing collection/request/resource bounds,
authority/session, private traces/storage and backend collector boundaries persist.

Claude authored all production/tests/runner/feature docs and same-session corrections.
Codex reviewed every diff and existing-test change, directed distinct-site credential/
response-association proof and precise scope/deadline wording, then independently
verified350 backend/36.63s (no warnings, Ruff/13-file format) and235 frontend/636.5507ms
plus lint0/Prettier/types/build. Docs-only closeout26360 was reviewed and accepted.
No production/test changes during independent proof or docs-only closeout.
See [review](federation-validation-review.md), [behavior](federation-validation.md),
[checkpoint](checkpoint-2026-10-21-federation-validation.md).

Native11.4 status/adminUrl/privilege/timing/Portal-side effects, mounted navigation/
keyboard/responsiveness and full consolidated product verification remain pending.
No real native connection/mutation or deployment. Monitoring/performance remain
partial and8–13 unfinished. Data Store validation POSTs remain unimplemented.

## Historical stop and checkpoint — 2026-10-21 12:46 UTC (superseded)

The human requested a stop and implemented/remaining status. Scheduled continuation
and the native Goal are PAUSED; no further implementation or feature checks until
an explicit human resume. Windows restart indicators and Portal index/license
observations with inventory filter reset are accepted locally, as detailed below.
Federation validation source/tests/UI/docs and partial review corrections are saved
IN PROGRESS, UNVERIFIED. Initial author348 backend/235 frontend checks do not establish
independent acceptance; review corrections, independent gates and doc closeout remain.
Monitoring/performance remain partial; roadmap8–13, consolidated full verification
and native/mounted acceptance are unfinished. See [stop checkpoint](checkpoint-2026-10-21-stop.md).

## Historical work resume — 2026-10-21 (superseded by current stop)

The human explicitly resumed with "Can Continue NOW". Earlier saved checkpoints
remain intact, usage and the first-party Claude account are available, and the
restart-indicator increment is now accepted locally. Claude authors implementation/
tests/feature docs; Codex guides/reviews/verifies. The older pause below is historical.

## Portal index/license observations — implemented with independent bounded proof

The existing signed-in inventory now reads fixed Portal index status and license
resources, projects only bounded allowed fields, saves them in the private snapshot
and exposes a Portal platform section. Three documented index counts and independent
native sync status, five entitlement groups and individual exact dates retain
unknown/partial/duplicate/limit distinctions; they do not establish health, cause,
reindex need, global expiry, capacity or usability. Existing backend collectors use
their own identity. Two global checks run first within the unchanged overall bounds.

Claude implemented/reworked production/tests/runner/feature docs. Codex reviewed
all diffs and existing-test changes, directed bounded held-read cleanup and stable
page identity so six inventory sections start with fresh local filters, independently
verified276 backend/18.35s (no warnings, Ruff/7-file format),235 frontend/671.8126ms
plus zero-warning lint/format/types/build, then accepted docs-only closeout. All29
reviewed paths saved/staged, preserving previous work; no commit retry.
[Review](portal-platform-observations-review.md), [behavior/limits](portal-platform-observations.md),
[checkpoint](checkpoint-2026-10-21-portal-platform.md).

Native11.4 response/privilege/date-unit acceptance, mounted navigation/keyboard/
responsive proof and full consolidated product verification remain pending. The
interactive save still can commit an actor-owned snapshot during final-save signout
while withholding the response; no stronger pre-storage promise is made. Older
readers may not accept new-category saved reports; retention policy is unchanged.
Next prepared task: native federation-validation observations. Data Store POST
validation and broader platform monitoring/health/thresholds/alerts/administration
remain unfinished. Monitoring/performance remain partial and steps8–13 unfinished.

## Selected Windows restart indicators — implemented with independent bounded proof

Three optional fixed local registry-presence checks preserve observed/not-observed/
unknown states and fixed reasons through live results, private retention and each
historical capture's inspectable named evidence. No value payload/type/size is
requested. No restart need, health, urgency or cause is inferred. Default-disabled
wire/storage compatibility, authority/freshness and other native evidence remain.

Claude implemented and corrected the work in one task session. Codex reviewed all
production/tests, including additive default-False helpers, directed bounded test
cleanup and named historical details, independently verified935 backend/95.95s
(one existing warning, Ruff/13-file format) and235 frontend/673.261ms plus lint/
format/types/build, then accepted the docs-only closeout. All reviewed paths are
saved/staged, preserving earlier work; no commit retry.
[Review](windows-restart-indicators-review.md), [behavior/limits](windows-restart-indicators.md),
[checkpoint and next work](checkpoint-2026-10-21-restart-indicators.md).

Real native Windows/service-identity/latency/view/link and mounted UI acceptance,
other restart sources, alerts and full-product verification remain pending. Next:
bounded Portal index/license observations (now accepted above). Monitoring/performance remain partial;
steps8–13 unfinished. SQL Server remains the monitored database.

## Historical work pause and saved checkpoint — 2026-10-21 (superseded)

The human requested a checkpoint and all tasks stopped. Scheduled continuation
is PAUSED and no further implementation or verification is authorized until an
explicit resume. Host-clock observations retain811 backend/227 frontend bounded
independent proof. Restart indicators have an accepted design only; Claude's
implementation job was interrupted before any product/test delta was observed.
[Exact stopping point and remaining work](checkpoint-2026-10-21.md).

## Reported host-clock observations — implemented with independent bounded proof

Claude Opus5.5 High implemented a fresh nonce-bound agent response stamp, exact
Console request-bracket difference interval, closed unknown/freshness contracts,
private saved/hour projection and small typed display. Codex challenged cached
timestamps, unsupported padding and width-only checks; reviewed every production/
test delta; directed reproduced carrier/status/kind corrections and bounded test
cleanup; independently verified811 backend tests/86.03s with one existing warning,
Ruff/12-file format, plus227 frontend tests/lint/format/types/build.
[Review](host-clock-review.md), [behavior/limits](host-clock-observations.md).

No existing test file was changed. Clock faults preserve otherwise valid native
evidence, while native freshness-only failures still withhold that evidence.
Reported precision is not accuracy; no NTP, drift, health, token-error or causal
verdict is established. All code/tests stayed frozen during/after independent
gates; the two feature/security doc closeout changes were reviewed and accepted.
Real agent/proxy/
native/mounted acceptance and full consolidated verification remain pending.
Next prepared task: bounded local Windows restart indicators. Steps6/7 remain
partial and8–13 unfinished; SQL Server remains the monitored database.

## Windows system handle count — implemented with independent bounded proof

Claude Opus5.5 High authored the optional system-wide point-count reader, strict
agent/Console/retention/capture contracts, small typed UI, tests, runner and feature
docs. Codex challenged the native layout, reviewed every diff and existing-test
change, directed bounded sign-out cleanup and explicit evidence-isolation proof,
then independently verified637 backend tests/61.80s with one existing warning and
Ruff/15-file formatting, plus217 frontend tests/lint/format/types/build.
[Review](windows-handles-review.md), [behavior/setup/limits](windows-handles.md).

Only the unsigned DWORD HandleCount leaves the native boundary. Zero, unavailable
and unreported remain distinct; old agents/snapshots remain compatible. No new
route, dependency, schema, scheduler or worker was added. Counts do not establish
health, a leak, process ownership, rates or cause. Real Windows/native and mounted
UI acceptance, and full final-product verification, remain pending. Monitoring and
performance remain partial; roadmap8–13 remain unfinished. The human approved the
remaining-work source boundary on2026-10-21; no repeat progression/source question
applies within its exclusions. Next queued task is reported host-clock differences.

## Windows disk latency — implemented with independent bounded proof

Claude Opus5.5 High authored the optional local-volume latency reader, agent/
Console contracts, retained collections/hour-capture projection, small UI components,
synthetic tests and feature docs. Codex reviewed/challenged the design and actual
diffs, directed the alias-error privacy fix and independently verified532 backend
tests/48.57s with Ruff/16-file formatting and210 frontend tests/lint/format/types/
build. No previous assertion was weakened. [Independent review](windows-disk-latency-review.md),
[configuration, behavior and limits](windows-disk-latency.md).

Up to8 configured volumes provide counter-delta read/write means with exact completed
operation counts, explicit intervals and strict unknown/idle/reset/identity states.
Native drive identity stays agent-local. No sleep, worker, new route, schema or
scheduler was added; old agents/snapshots remain compatible. Real Windows native,
mounted UI and fixture-seed acceptance remain pending. Consolidated final product
verification has not run for this increment. SQL Server remains the monitored DB.
Roadmap6/7 remain partial and8–13 unfinished; hourly continuation remains active.

## Current working authorization — 2026-10-20

All remaining checkpoints are resumed without per-step approval gates. The existing
hourly follow-up is ACTIVE. Claude authors implementation/tests/feature docs using
Opus 5.5 High or Sonnet 5.5 High according to complexity; Codex guides, reviews,
requests corrections and independently validates only. This supersedes the older
WAIT language in historical checkpoint records below. Windows network is complete
locally; disk-latency evidence now also has independent bounded proof above.
SQL Server remains the
monitoring target. Existing live-action, secret, source-transfer and tool restrictions
remain; see the current completion contract and continuation record.

## Windows network-interface monitoring — complete locally, 2026-10-20

The human approved the scoped Claude implementation and requested Codex review
only. Claude Opus5.5/high authored all product/test/runner/feature-doc changes;
Codex reviewed the design and actual diffs, sent corrections and independently
validated the result. [Independent review](windows-network-review.md).

The optional agent now reads six cumulative counters for up to eight explicitly
configured interfaces, without enumeration. Native identities stay agent-local;
exact unsigned64 decimal strings survive live reads, saved collections and hour
captures. Zero and unknown remain distinct. Current grants/TLS/session/freshness
and retention apply; no new route, schema or scheduler was added. Disabled network
monitoring keeps the old wire shape. No rates, host totals, health or continuity
are inferred. [Configuration, behavior and limits](windows-network-metrics.md).

Root focused309 tests/42.35s, fifteen-file source checks and frontend203 tests,
lint0/format/types/build pass. Consolidated4021 tests pass with13 environment skips,
one existing TestClient/httpx warning/510.11s and Ruff/381-file format clear. No
product/test source changed during that run. Review corrections enforce strict
configuration aliases and unknown empty scope; regressions disproved a suspected
JavaScript anchor issue, so valid parser behavior was preserved. The guide example
was corrected. Real Windows/native provisioning and mounted browser acceptance
remain pending. The monitored database is still SQL Server; no live configuration
or connection changed. Report this checkpoint andWAIT; Goal/automation stay paused.
Monitoring/performance remain partial and steps8–13 unfinished.

## Weighted hourly average ranking — complete locally, 2026-10-20

The human authorized ONE next checkpoint and confirmed SQL Server as the database
monitoring target. [Environment profile](environment-profile.md) separates that
target from the Console's default SQLite history store; optional PostgreSQL
compatibility is not a prerequisite for this environment.

The resource table now admits average-only resources, shows a sixth request-weighted
average-response column, and offers **Show slowest 10**. Only complete retained
averages rank; missing/mismatched weights or zero total request weight remain unknown, while genuine
zero with valid weights ranks normally. All six metrics share forty admitted pairs.
The exact five-item sum/max contract, two grouped SQL reads, UTF-8 budget, native
contact budget and current/final owner/source/session/visibility fences are preserved.
Lost average visibility removes all average metadata. No per-row baseline expansion,
native mutation, schema change or background action is introduced.

Focused backend: 524 tests/61.75s and thirteen-file Ruff/format pass. Frontend: 196
tests, zero-warning lint, format, TypeScript and production build pass. Independent
backend/frontend source reviews found no blocker, including the intentional legacy
hint-only average remaining unknown. Consolidated backend owned16074 terminated
successfully: 3,920 tests passed, 13 environment skips and one existing TestClient/
httpx warning in489.77s; Ruff/377-file formatting clear. No production/test file
changed during the run; all owned runners are terminal. Documentation review
corrections are saved. Mounted and real-environment acceptance remain pending.
SQL Server native ODBC/TLS/grants
and monitoring configuration are unverified. [Workflow and proof](resource-average-ranking.md).
Report this one checkpoint after verification and WAIT; Goal/automation remain paused.
Steps 6/7 remain partial and 8–13 unfinished.

## Completed-hour resource comparison table — complete locally, 2026-10-20

The human's "Let's go buddy" authorizes this single checkpoint. A selected existing
report now automatically lists the last completed UTC hour's currently admitted
resources. All/Top10, five fixed sort metrics, twenty-row pages and local evidence
selection avoid per-resource searching and request fanout. Only complete retained
values rank; zero remains zero and partial/unknown evidence stays visible in All.
Native names/paths remain private; report resources and retained coverage may be
incomplete or overlapping. The optional deeper investigation remains explicit.

Strict models and an exact-owner/source/current-pair batch repository bound SQL to
two grouped SELECTs and at most forty 4096-byte UTF-8 payloads. Initial/final native
report and registration checks, source fingerprint, session, UTC/monotonic and
90-second deadline fences prevent historical evidence replacing current admission.
Lost visibility masks cells or removes rows; newly visible pairs require a refresh.
No report mutation, service query, schema or background action is added.

Fresh focused backend: 294 tests/32.97s, Ruff/seven-file formatting and frontend 191
tests/lint/format/types/build pass. Initial JSON reopening and UTC success-fixture
failures were corrected without relaxing scope or evidence checks. Independent
local source reviews found no demonstrated blocker. The first consolidated run
exposed an existing exact-idle-deadline float rounding bug. A deterministic failing
regression and the narrow deadline comparison fix preserve all existing security
assertions; expanded focused 376 tests/48.38s and nine-file source checks pass. Final
security-diff review passed on 2026-10-20. A further full run passed 3,850 tests but
exposed competing overall-timeout behavior in one Oracle cleanup fixture. Its
reviewed test-only deadline correction preserves the existing 30-second guard and
strict assertions; focused 147 Oracle tests/19.69s pass. Production Oracle code is
unchanged. Final consolidated regression passes 3,851 tests, 13 environment skips
and one existing TestClient warning in 496.14s; Ruff/374-file formatting clear.
All owned runners are terminal and no production/test file changed during that
run. This checkpoint is complete locally. [Workflow and limits](resource-hour-table.md).
Mounted browser, actual PostgreSQL and live acceptance remain pending. Automation
and the old Goal remain PAUSED; report this one checkpoint and WAIT. Steps6/7 remain
partial and8–13 unfinished.

## Saved query-capture browser — previous checkpoint, 2026-10-19

Performance now automatically lists private capture operations for the last
completed UTC hour. Operators can choose another retained hour, filter recorded
aliases/outcomes, page through 25 rows at a time and open one saved comparison
without knowing its ID. The index reads at most 201 scalar rows and returns at most
200; it never expands each row's payload or baseline. Exact owners on both joined
tables, operation/version, UTF-8 bounds, strict UTC/retention/session/deadline and
shielded cancellation cleanup apply. Recorded aliases and operation status do not
establish current association, query outcome, eligibility, health or full coverage.

Fresh focused backend 245 tests/37.93s, Ruff/seven-file formatting and frontend 181
tests/lint/format/types/build pass. Independent backend/frontend reviews pass after
the reservation-start cache-binding fix; the uniqueness fixture correction was
separately reviewed without weakening assertions. Consolidated backend 3,748 tests
pass with 13 environment skips and one existing TestClient warning in 491.45s;
Ruff/367-file formatting pass. The human chose local review only; no Claude source transfer occurred.
[Workflow, proof and limits](query-capture-history.md). Mounted browser, actual
PostgreSQL and real-environment acceptance remain pending. Report this checkpoint
and WAIT; automation remains PAUSED and steps 6/7 remain partial, steps 8–13 unfinished.

## Selected-hour resource statistics — previous checkpoint, 2026-10-18

The next human-authorized checkpoint adds five retained sum/max statistics to the
existing hour context: requests, failures, timeouts, maximum response seconds and
sampled maximum running instances. Exact current/final metric visibility and
private owner/source/report/resource bounds precede retained evidence. SQL emits
at most five 4096-byte payloads; strict reopening and browser projection preserve
zero/partial/unknown distinctions and reject contradictory coverage or values.
No extra native request, report mutation, schema change or background action is
introduced. Resource statistics remain whole-hour intervals independent of event
filters and do not imply rates, percentages, percentiles, health, capacity or cause.

Focused backend 323 tests, Ruff and eight-file formatting pass. Fresh frontend
172 tests, zero-warning lint, formatting, TypeScript and build pass. Consolidated
backend 3,660 tests pass with 13 environment skips and one existing TestClient
warning in 462.36s; Ruff/362-file formatting pass. Independent backend/frontend reviewers confirmed the
coverage/value coherence and native-slice label fixes and found no remaining
demonstrated issue in scope. New Claude transfer scope remains awaiting approval;
no new source was sent. [Workflow, review, proof and acceptance limits](hour-service-statistics.md).
Mounted browser, actual PostgreSQL and native 11.4 acceptance remain pending.
Report this checkpoint and WAIT; automation remains PAUSED. Steps 6/7 remain
partial overall and steps 8–13 unfinished.

## Selected-hour timeline — previous checkpoint, 2026-10-18

The human's "Let's go" authorized one next checkpoint. Existing validated hour
evidence now has 12 five-minute slots per lane, local evidence-type filters,
cross-lane window selection and 25-record pages. The service average stays a
whole-hour interval. Gaps, distinct reported clocks, metric native sample times,
private action uncertainty and unknown target association/coverage/cause remain.
No backend/native/storage behavior or request lifecycle changed.

The approved 12-file Claude review and same-session challenge found no demonstrated
blocker. Codex then fixed unknown-vs-ineligible average labels, marker toggle
semantics, text-column alignment and empty-state guidance, with precise time-axis
copy and both 44px target dimensions. Final root edits passed independent local
source review. Fresh full frontend 164 tests, zero-warning lint, formatting,
TypeScript and build passed. [Review scope and decisions](hour-timeline-review.md).
Mounted React/keyboard/reset/paging focus/responsive and live evidence acceptance
remain pending.
[Workflow, proof and limits](hour-investigation-timeline.md).
After this checkpoint's report, WAIT for another human go-ahead. Automation
remains PAUSED. Steps6/7 remain partial overall;8–13 remain unfinished.

## Forward observed query comparisons — previous checkpoint, 2026-10-18

The manual query/observations action, private reservation/segment storage and owned
retained comparison read are implemented. Real transport-phase JSON reopening is
fixed while strict Python validation remains. A successful query can remain visible
when supporting evidence is unavailable, with comparison eligibility excluded.
Comparisons require five-to-fifty strictly prior successful query-only measurements
from the same observed segment/version, bounded to30 days before the selection.
Clock, overlap, failed/missing capture and retained predecessor gaps never join old
segments by digest. Physical continuity, complete history, health and cause remain
unestablished. [Workflow and bounds](observed-query-cohorts.md).

Focused backend17677 passed339 tests/85.49s with Ruff/35-file formatting. Fresh
frontend156 tests, zero-warning lint, formatting, TypeScript and build passed.
Independent cohort source review found no material issue. Full backend11229 passed
3,554 tests with13 environment skips and one existing TestClient warning in484.73s;
Ruff/356-file formatting passed. This scoped implementation checkpoint is complete
locally. Mounted React, actual PostgreSQL and Enterprise11.4 acceptance remain
pending. [Review and limits](observed-query-review.md).

The human now requires a report and explicit go-ahead between steps. Scheduled
continuation is PAUSED; no next capability may start after this checkpoint without
that instruction. Monitoring/performance remain partial overall and8–13 unfinished.

## Explicit FeatureServer lifecycle mapping locally verified — 2026-10-17

Configured FeatureServer probes can explicitly declare the same named administrative
MapServer, with strict before/after evidence of one enabled FeatureServer extension.
Unmapped or unsupported layouts are refused; destinations are never inferred.
Focused767 and full3476 backend tests passed (13 environment skips, one existing
TestClient warning; Ruff/344-file formatting clear). Frontend148 tests, lint, format,
types and build passed. Independent source/test reviews are clear. No live settings
changed. [Mapping guide](service-lifecycle-mapping.md). Mounted/native11.4/PG proof,
forward observed cohorts and the wider roadmap remain unfinished.

## Current MapServer lifecycle locally verified — 2026-10-17

The manual MapServer lifecycle workflow is saved and independently source-reviewed.
Frontend148 tests/lint/format/types/build passed; backend focused52200 passed727
tests/62.22s/Ruff26-file format. Full96031 passed3436 tests/13 environment skips/one
existing TestClient warning/426.11s; Ruff343-file format passed.
[Exact scope and bounds](service-lifecycle.md). Mounted/live/PG acceptance remains
pending. The mapping extension above supersedes this earlier MapServer-only scope;
forward cohorts and the wider roadmap remain unfinished.

## Declared comparison boundary — 2026-10-17

An optional known-change UTC boundary now scopes prior weekly hours without
changing selected usage, log, capture or audit windows. Earlier and straddling
whole hours are excluded before retained payload reads;12 candidate slots/minimum5
remain. Responses and browser consumers confirm exact microsecond cutoff and
operator-declared basis. Malformed/ambiguous inputs fail before native/retained
work; session/visibility/owner and cancellation boundaries remain. Continuity,
native change detection and historical causality stay unknown.

Focused56596:248 tests/44.87s/Ruff10-file format. Full45825:3376 passed,13 environment
skips,one existing TestClient warning/419.82s/Ruff339-file format. Frontend139 tests,
zero-warning lint, format, TypeScript and build passed. The new main-bundle warning
was resolved through the incumbent lazy/Suspense route pattern: main433.08kB,
usage-history68.16kB, no size warning. Independent backend/API/test/frontend and
route reviews are clear. Mounted React/date-input/keyboard/responsive, new
PostgreSQL predicate execution and live11.4 verification are pending.

Guide: [comparison boundary](usage-comparison-boundary.md).
The [service lifecycle plan](service-lifecycle-plan.md) identifies the next actual
read workflow and later forward cohorts; it is not implemented behavior. Steps6/7
remain partial and8–13 remain unfinished. No live mutation, runtime migration,
host setting, deployment or new Claude source transfer occurred.

## Current associations and combined hour evidence — 2026-10-16

Configured native-resource relations require fresh/final visibility, exact registered
endpoints and separate metric grants/fingerprints; public output is aliases only.
Full12468:3326tests/13skips/one existing warning/415.93s/Ruff335fileformat and independent
reviews passed. Separate synthetic fixture/runtime Settings isolation has focused32044:
175tests/35.74s/Ruff12fileformat and independent review proof. Full3326 predates only
that test-only extension; production backend is unchanged.

The primary hour action now collects one native context, optional one saved metric
source and own audit, with independent timestamp axes and explicit gaps. Separate
controls remain under details. Strict projection, child cancellation,401 refusal,
purge and stale-result hiding have131-test/lint-without-warnings/format/types/build
proof and independent reviews. Review fixed late cancelled-account401 expiry and
metricµs boundary drift, with passing regressions. Root also corrected unsupported
TypeScript parameter-property syntax and extracted shared labels. Mounted/live proof
is pending. Guides: [sources](usage-source-associations.md), [hour view](hour-investigation.md).

The human-approved16-file Claude review confirmed Sonnet5.5/xhigh/read-only/apiKeySource
none, but6m and same-session2m attempts timed out without a report. No Claude verdict
is claimed. Steps6/7 remain partial (lifecycle baselines/richer probes/diagnosis);
8–13, including sharing controls and administration, remain unfinished.

## Logging-history full regression and retired-source links — 2026-10-16

Full owned69501 passed3274 backend tests/13 environment skips/one existing TestClient
warning/400.62s; Ruff/329-file format clear. Independent frontend review then found
retired recorded aliases were replaced by current-catalog fallback when reopening
saved status. The root-reviewed correction preserves valid recorded alias+action,
including empty catalogs, with saved GET-only authority; controller and hook scope
guards block preview/apply/native recheck/stale callbacks. Invalid/duplicate URLpairs
cannot trigger fallback requests. Six regression tests bring frontend proof to112,
with lint/format/types/build clear. New configured-association work is separate and
not covered by these proofs. Browser/live acceptance and the full roadmap remain owed.

## Recorded logging-change context — 2026-10-16

Added a protected owner-private audit-event read for one completed UTC hour within
90 days, with a manual panel beside performance comparison evidence. Scalar-only
storage returns up to200 events plus truncation, preserving recorded source aliases
and reported/refused/unknown/observed stages. It makes no native request or state
change. Physical target association, complete coverage and causality remain unknown.
Session/clock fences and private cache cancellation protect late reads. Independent
storage/API review identified a retention-cutoff exception; safe refusal and its
deterministic regression now pass. Focused8955 exit0:141 tests/22.72s, Ruff/six-file
formatting clear. Frontend106 tests, lint, formatting, TypeScript and production build
passed. Root frontend source review completed; mounted UI/real ArcGIS/PostgreSQL
execution and a new full backend run remain pending. Earlier3206-test full proof
predates this increment. Claude source approval was requested against the exact
prepared brief; no new source transfer or Claude model run has occurred. Details:
[recorded logging changes](logging-change-history.md).

Roadmap6/7 are still partial. Source associations, lifecycle-aware baselines and
unified timelines remain owed;8–13, including group-sharing administration, remain
unfinished. This saved read does not complete the Console.

## Synthetic metric capture seed — 2026-10-16

An exacttrue test-only opt-in seeds four fixed owner-private captures through current
metric grants/source fingerprints and actual storage. Current matching hours are
preserved across restarts; zero/MAX/missing database values and zero/unknown CPU keep
native and capture times distinct. No native source is sampled. Independent local
helper/test/wiring/runner review clear; focused84432 passed55 tests/19.52s with
Ruff/three-file formatting clear. The3206-test full proof below predates this test-only
increment; production/frontend are unchanged. Setup is in
[capture history](metric-capture-history.md#synthetic-seed-for-manual-testing).
No preview was launched; mounted/live/PostgreSQL query proof remains pending.

## Private metric capture history — 2026-10-16

The new protected history read selects up to80 exact-owner/current-source snapshots
captured in one completed UTC hour within14days. Current grants and physical source
identity are confirmed before SQL, around waits and before returning. SQL withholds
payloads beyond8MiB aggregate/2MiB perrecord before Python materialization; native
retention/metadata and postwait UTC-clock checks remain enforced. Only CPU/memory or
database aggregates and their distinct timestamps are projected. There is no native
read, new schema, health verdict, inferred dependency or continuous coverage claim.

Usage history adds an explicit granted-source capture table beside response/log
context. Strict mapped browser DTOs preserve exact database counts and reject malformed
rendered evidence; account/source/hour changes, rereads/errors and private cache purge
withhold old results. Source association, lifecycle continuity and cause remain unknown.

Focused52193 passed87 tests/24.76s, Ruff/six-file formatting clear. Independent local
source/API/storage/test review cleared the subsequent PostgreSQL UTF8 byte-count fix;
actual PostgreSQL execution is pending. Frontend97 tests, zero-warning lint,
formatting, TypeScript and production build passed; frontend/docs reviews clear.
Full backend68104 finished exit0:3206 tests,13 environment skips,one existing
TestClient warning/393.64s; Ruff/322-file formatting clear. The3140/88 proofs below
predate this increment. A separate test-only seeded UI fixture is next; its changes
are not covered by this full run until separately checked.
Mounted/responsive/actual React lifecycle and live verification remain pending under
the existing browser block. No live source, real configuration, deployment or host
settings were changed. Bounds/setup: [capture history](metric-capture-history.md).
Roadmap6/7 remain partial;8–13 and group-sharing administration remain owed.

## Synthetic temporary logging fixture — 2026-10-16

The test-only opt-in now supplies complete mock Portal/Server settings, distinct
original/recovery credentials and reported or timeout-after-FINE scenarios through
the actual application lifespan. Default-off explicitly overrides all four logging
settings and preserves the existing missing-retention example. Unknown edits retain
locks and cannot be replayed even after fresh FINE evidence.

Focused owned37320 passed49 tests/23.11s; Ruff/five-file formatting and independent
local source/test/runner review clear. No production/frontend change, live contact,
real configuration change or preview launch occurred. The3140/88 full proofs below
predate this test-only increment. Mounted/live acceptance remains pending. Setup:
[synthetic logging workflow](log-debug-fixture.md). Roadmap6/7 remain partial and8–13 owed.

## Governed temporary logging backend — 2026-10-15

Four protected routes now provide preview, single-use apply, owner-only saved status
and explicit recheck. One verified original session owns the native client and action;
apply/recheck refuse a replacement login before native contact. Saved status remains
readable by its exact owner after relogin or feature disable, without native contact,
trace creation or session activity. Fixed FINE/900-second writes preserve native fields.

Current Console grants, original and separate recovery native authority, recovery
lifetime through latest possible reservation plus headroom, and live worker readiness
are checked through admission/send. Worker readiness belongs to the current periodic
task/configuration and expires by both wall and monotonic time; manual pumps cannot
refresh it. Refused readiness cannot revive after clock correction.

Public status separates request certainty from observed settings. Pending dispatch
is distinguished from overdue/unknown work; stale pre-intent retry budgets require
attention without inventing a scheduled retry. Valid older read-only restoration
rechecks retain their schedule. Native-edit failure and crash-recovered trace guidance
direct saved-status inspection instead of repeating an uncertain edit.

Focused owned90670 passed313 tests/71.26s; Ruff/eighteen-file formatting and independent
source/test reviews clear. Full backend owned87744 passed3140 tests,13 environment
skips,one existing TestClient warning/380.87s; Ruff/315-file formatting clear.
Logs Center now includes an explicit review/checkbox/apply flow, saved-status and
fresh-recheck controls, human evidence/block reasons and a reloadable internal action
link. Account/source replacement aborts owned work and removes old facts; an attempted
preview cannot be replayed. Closing a saved view changes no backend duty. Status reads
suppress browser activity events while preserving401 handling. Known pending pre-intent
recovery retries retain their schedule by disabling conflicting interactive rechecks.
Frontend88 tests, lint with zero warnings/errors, formatting, TypeScript and production
build passed. Independent reviews and root final callback/lifecycle review are clear;
mounted/StrictMode/responsive proof remains pending under the existing browser block.
Feature and recovery worker
remain disabled by default; real credentials/configuration, native11.4 compatibility,
and deployment checks remain pending. No live target/settings were changed.
Monitoring/performance remain partial; administration/group sharing and roadmap8–13
are not complete. Contract: [logging API](log-debug-api-contract.md).

## Opt-in logging recovery worker — 2026-10-15

Application lifecycle now owns a separately opted-in recovery task. Each cycle handles
up to four expired zero-intent reservations and one native recovery page. Native work
still requires the separate currently verified recovery identity; new-action disable
does not revoke existing duties. Status exposes only safe latest-pass observations,
with reported requests distinct from confirmed restorations and cursor kept private.

Worker disable/tenant changes abort admission without consuming retry budgets. Stop
cancels and drains active and queued passes, rejects new passes while stopping, and
prevents restart until concurrent stop callers finish. Native requests remain cancellable;
their bounded durable outcome writes finish before application storage closes.

Focused owned48238 passed424 tests/84.07s; Ruff/fifteen-file formatting and independent
source/test review clear. Full backend owned47667 passed3015 tests,13 environment
skips,one existing TestClient warning/359.97s; Ruff/305-file formatting clear.
Earlier full2962 below
predates this worker and reservation cleanup. CONSOLE_LOG_DEBUG_RECOVERY_WORKER_ENABLED
defaults false, and only the example file was changed; no real environment or native
target was changed. Public preview/apply/status/recheck API/UI and broader monitoring/
performance/full roadmap remain unfinished. No uncertain-settlement/retry is exposed.

## Private expired logging reservation cleanup — 2026-10-15

An expired reservation with proven zero native intent can now complete as `not_applied`.
Exact owner/session/snapshot/version/tenant, lock and audit checks precede atomic
state/audit/release. Original history and deadline remain; no native restoration is
claimed. Committed or unknown attempts remain locked. No schema migration is needed.

Focused owned2331 passed237 tests/39.88s; Ruff/eleven-file formatting and independent
source/test review clear. Review tightened the queued-race barrier; actual Portal/Server
writer tests also prove zero HTTP after abandonment. Full2962 below predates this
increment. The later opt-in worker lifecycle is described above; public API/UI remain
unfinished. No live Portal or runtime setting was changed.

## Internal finite logging recovery coordinator — 2026-10-11

The coordinator processes at most four overdue duties per pass, verifies the separate
recovery account and complete current settings before claiming a restore, and then
rereads the native level. Already restored settings need no POST; external changes
remain conflicts. A reported request and a confirmed restoration are separate results.
Unknown requests are excluded from automatic replay and keep their recovery lock.

Check failures have a durable budget: transient failures wait 60 then 120 seconds;
the third failure requires manual recovery. Configuration and authority refusals block
immediately. Failure audits do not claim a verified executor. Migration0009 and
synthetic tests cover restart, competing database workers, cancellation, timeouts,
clock regression, retry scheduling, attribution and guarded downgrade.

Focused gate owned96609 passed306 tests/53.71s; Ruff/ten-file formatting and independent
production/test review are clear. Fresh full backend owned78660 passed2962 tests,
13 environment skips,one existing TestClient warning/375.15s; Ruff/302-file formatting
clear on2026-10-15. Old full79757 is unavailable and its final result remains unknown.
The2887-test proof below predates this increment. No production worker, mutation API/UI or live
native write is enabled. Lost-intent/manual settlement and governed workflow remain
unfinished. Steps6/7 remain in progress;8–13 remain planned.

## Internal logging restoration claims and transport — 2026-10-11

Durable recovery claims retain the original operator and record a separately verified
executor. A thirty-second pre-intent lease permits at most three claim generations;
committed restore intent cannot be reclaimed or replayed. The fixed Portal/Server
request restores only the captured previous level and preserves all supported fields.
Native admission binds the request to the verified credential owner. A synchronous
final permission/lease/send check runs after cancellation delivery, before native HTTP.

Acknowledgement is audit evidence, not restored-state proof. Unknown original or
restoration attempts retain their physical-target lock even after baseline reads.
Fresh settled baseline evidence completes recovery and releases the lock atomically.
Focused transport321 tests/25.72s and storage199 tests/47.46s passed; Ruff/formatting
clear. Independent source/test review is clear after credential-binding and asynchronous
final-check misuse were fixed. Full backend owned24080 completed exit0:2887 passed,
13 environment skips,one existing TestClient warning/434.86s/Ruff/297-file formatting
clear. The earlier2799 proof applies to the preceding foundation. No recovery coordinator, API/UI or live
write is enabled. Steps6/7 remain in progress;8–13 remain planned.

## Internal backend logging recovery identity — 2026-10-11

Restoration has an explicit private configuration and expiring credential, separate
from interactive, CLI and collector identities. Exact selected-source configuration,
current credential separation, sticky expiry and monotonic lifetime fence use. New
action disable/grant removal leaves separately authorized recovery setup intact.
Fresh native administrator admission verifies the recovery account independently.

Focused167 tests/4.98s/Ruff/five-file format pass. Independent review is clear after
a Unicode comparison fix. Full backend2799 passed,13 environment skips,one existing
TestClient warning321.54s/Ruff/291-file formatting clear. Previous2713 proof is
historical. At this checkpoint, claims/worker, recovery write/recheck, ambiguous
outcome policy and public API/UI remain unfinished; no production recovery is enabled.
No real environment changed. Full roadmap6/7 remain in progress;8–13 planned.

## Internal current native logging authority — 2026-10-11

Fresh admission verifies the exact enabled built-in Portal administrator and current
organization. Server admission revalidates configured registration and Portal ownership
after token exchange. A private15-second monotonic permit cannot be extended by clock
changes; original session/credential and current local configuration remain required.
Custom-role support remains pending. Native APIs still enforce permission when called.

Focused294 tests/4.63s and Ruff/two-file formatting pass; independent review is clear.
The2713 full-suite proof below predates this new source/test pair. Restart-safe
restoration claims/worker and settling, public API/UI and complete product
verification remain unfinished. No live contact/mutation, runtime migration, frontend
or deployment changed; no new commit is claimed. Steps6/7 remain in progress.

## Internal native logging transport and recheck — 2026-10-11

Fixed Portal/Server FINE POSTs join durable intent with body-only credentials and
safe acknowledgements. Fresh reconciliation records observed FINE or source/settings/
level conflicts. Original-baseline confirmation releases the lock atomically only
for a settled dispatch; unknown requests remain unresolved even past their deadline
or after an old-level read, because remote processing may still apply later.

Focused checks: transport **310 passed /9.18s**, recheck **94 passed /10.18s**;
Ruff/formatting clear. Independent review is clear after equal-time evidence and
early unknown-outcome release were corrected. Full backend **2713 passed,13 environment
skips,one existing TestClient warning /314.21s**; Ruff/285-file formatting clear.
Earlier full-run handle67040 is unavailable
and its result remains unknown. Frontend is unchanged at the previous66-test proof.

This remains internal and disabled in production composition. Current native write
authority is described above; restoration claims/settling policy and restart worker,
explicit preview/apply/status/recheck API/UI remain unfinished. No real Portal,
runtime database, credentials or host settings changed. Step6/7 remain in progress;
8–13 remain planned. No new commit is claimed; HEAD remains8b75c47.

## Private durable logging dispatch states — 2026-10-10

Single-attempt dispatch intent and audit-only outcome states are implemented locally.
Exact original admission/owner/session/fresh baseline/source/lock/expiry checks precede
intent commit; a private receipt binds completion to the action/owner/target/version.
Completion survives browser expiry and always requires fresh recheck while retaining
lock/deadline. No native transport, recovery worker or public API/UI is enabled.
Final focused gate159 tests /30.95s passed; its full-run result was not recovered.
Current reviewed transport/recheck source and gates are recorded above.
Prior2649-test proof below applies to the reservation foundation. The existing Git
checkpoint restriction remains; changes are saved without claiming a new commit.

## Durable temporary logging admission — 2026-10-10

The internal storage foundation now persists actor/session-scoped two-minute
previews and atomically reserves one physical native target with a recovery deadline
and audit event. Fresh baseline/source drift, expiry, replay, changed session/actor,
overlap and unavailable storage refuse admission. Reserved obligations survive
reopen/cancellation and are never purged as expired previews. Migration0007 refuses
unsafe downgrade. No native write, restoration worker or public API/UI is enabled.
See [current bounds and remaining workflow](temporary-detailed-logging.md).

Focused backend138 tests /29.03s and Ruff/eight-file formatting passed. Independent
local production/test review is clear after its three findings were fixed. Full
backend **2649 passed,13 environment skips,one existing TestClient warning /315.18s**;
Ruff/280-file formatting clear. Prior2619-test proof below is historical.
Frontend remains unchanged at its prior66-test/lint/format/types/build proof. Live
PostgreSQL/ArcGIS11.4, mounted UI, deployment/security and full-roadmap acceptance
remain pending. No runtime database, native settings or real configuration changed.
The verified storage increment is saved and staged; Git checkpoint creation was
blocked by the lean-ctx shell allowlist. HEAD remains8b75c47; no new commit is claimed.

## Admitted private logging baseline — 2026-10-10

An internal complete native baseline reader now reuses current settings transport
and original-session/source/organization/registration fences. Final revalidation,
configuration/session drift, deadline and cancellation withhold private captures;
incomplete or unavailable native settings refuse them. Path-free identity snapshots
separate physical native admin base from registration identity, with one physical
key across aliases. No durable lock, write authority, mutation endpoint or automatic
restoration is supplied. Public settings responses retain their existing behavior.

Private baseline checkpoint all-backend test run: **2619 passed,13 environment skips,one existing TestClient
warning /308.46s**; Ruff/eight-file formatting clear on changed native source and tests.
Independent local production/test review is clear. Frontend remains unchanged at66
verified tests/lint/format/types/build. Foundation checkpoint: `5f9e948`; the next
work is [durable preview/apply/restoration](temporary-detailed-logging.md).
Whole-roadmap, mounted/live and deployment acceptance remain pending.

## Temporary detailed logging foundation — 2026-10-10

Disabled-by-default exact Console grants and private native settings preservation
are implemented locally. Grants bind the configured Portal, exact operator and
Portal/configured Server source. A private baseline validates complete settings,
retains OFF/zero, projects a path-free recovery snapshot and detects preserved-field
drift. No native mutation endpoint, durable preview/apply, recovery worker or UI is
implemented by this foundation. See [remaining acceptance](temporary-detailed-logging.md).

Foundation checkpoint backend: **2580 passed,13 environment skips,one existing TestClient
warning /307.13s**, Ruff/273-file formatting clear. Independent local production/test
review is clear. Frontend remains the previously verified66 tests/lint/format/types/
build; no frontend source changed. Full-roadmap and mounted/live/deployment acceptance
remain pending. The earlier native settings checkpoint is `f89f8a5`.

## Current native logging settings — 2026-10-10

Logs Center now manually reads current Portal/configured Server logging settings
through fixed native paths and existing source/session/admission boundaries.
Reported OFF/zero values remain explicit; missing, invalid and unavailable evidence
stay unknown. Private raw settings and directories are withheld. Account/source
changes, failed refetches and current source/session failures withhold stale results.
No logging settings are changed. See [implementation and proof](log-settings-read.md).

The cancellation hang was corrected in short owned trace-storage units, preserving
ordinary transaction and native request cancellation. Actual held SQLite statements,
rollback, subsequent healthy storage and disposal regressions pass. Independent
source review is clear. Approved scoped Claude review found a stale-refetch issue;
that issue is fixed and covered with a real QueryObserver regression.

Native settings checkpoint backend verification: **2,519 passed, 13 environment skips and one
existing TestClient deprecation warning in 312.35s**, Ruff/268-file formatting clear.
Settings gate535 /76.83s, cancellation gate73 /24.21s, and synthetic fixture gate12
/5.60s passed. Current-tree frontend66 tests, lint/format/types/build passed.
Mounted/responsive/live checks, fresh deployment security/dependency acceptance and
the full remaining roadmap are still unfinished. The next monitoring slice is
[governed temporary detailed logging](temporary-detailed-logging.md); group-sharing
choose-group/preview/apply/recheck remains owed in administration.

## Named-user default and resumed roadmap — 2026-10-10

Access Investigation now defaults to the verified signed-in username. Selecting
another user keeps that subject when choosing another item; leaving the advanced
username input blank preserves the selection. An unverified or expired account
cannot trigger an implicit anonymous investigation. Public-audience checks require
**Advanced: check the public audience**. Conflicting or duplicate audience
parameters are refused locally before a request.

The report compares observed sharing and reported memberships for the selected
user. It does not impersonate that user or prove their feature-service operations.
Unknown evidence remains unknown. Group sharing still needs the supported
choose-group/preview/apply/recheck administration workflow at roadmap step 10.
No live sharing or membership change was performed.

Verification: 66 frontend tests passed, including eight audience/API cancellation
regressions; lint, formatting, TypeScript and production build passed. Independent
local source review found no actionable issues. At that checkpoint these totals
included separately unaccepted logging-settings work; its later backend acceptance
is recorded above. Mounted keyboard/responsive
and live Portal checks remain pending. The newest human continue instruction
resumes the full roadmap and scheduled follow-up; older hold notes are historical.

Latest selected enhancement, 2026-10-10: corrected the default Content browse
request and simplified browsing/access controls after the user's live screenshot
showed an empty opening page. The opening request uses a fixed inclusive creation
range instead of a bare wildcard; filters retain native clauses. Search is primary,
Filters/Sort are optional disclosures, cards emphasize names and Check access,
and access findings use short structured sharing explanations with full evidence
available below. Stable forms preserve focus across selection changes and reset
draft/error state on URL navigation. Backend content-browse: 187 tests plus
Ruff/formatting passed; frontend: 57 tests, lint/format/types/build passed.
Independent frontend source review is clear after its focus/error-reset findings.
Mounted keyboard/responsive and live Portal compatibility are still pending;
restart the development backend before checking changed Python behavior.
No Portal write capability or roadmap advancement is claimed. This browsing increment was completed during the earlier hold; the newest
human instruction above resumes the roadmap and scheduled follow-up. Logging-settings changes were unfinished
and excluded from this browsing checkpoint; their later acceptance is recorded above. See
[the corrected browsing handoff](browse-and-investigate.md).

Latest user-selected enhancement: [browse and investigate](browse-and-investigate.md).
Users, Groups and Content now open as cards with filters and bounded paging;
user/group sorting is native across pages. Privileges load on expansion, and
Access/Dependencies have named item choosers. Portal administration actions and
effective-user operation tests remain unfinished. Backend 152 tests and frontend
53 tests/lint/format/types/build passed; independent frontend source review is
clear. Mounted/responsive/live proof remains pending. The newest continue instruction above supersedes the hold; logging-settings
work was not accepted by that browsing increment; its later acceptance is recorded above.

Latest active work: roadmap step 6 now has protected Portal/Server monitoring
screens, private retained collections, session-bound polling tail, PostgreSQL
aggregates and a separately granted Windows/IIS agent integration. Fixed log/report
and database/host jobs and schedules, saved native metric snapshots and private
five-minute/hourly service usage history are implemented locally. The optional
isolated Oracle 19c transport is committed at `9768beb`; its driver is not installed
and native TLS/database compatibility remains unverified. Bounded Console/IIS
Logs Center reads now use private operation traces and separately granted native
IIS snapshots; neither source supports live tail. Fixed unattended Console/IIS
snapshot plans now reuse the existing monitoring worker and schedules, with current
local grants, private storage and lease/cancellation fences. Local-only runs do
not freshly verify the Portal account/token. See [native log collectors](native-log-collectors.md).
Optional SQL Server15–17 transport/composition is now implemented locally; native
driver installation/TLS/query compatibility remains unverified. Further source/correlation workflows and
governed detailed-logging writes are unfinished. Protected private Console trace
performance diagnosis is implemented within documented evidence bounds; further
end-to-end probes, lifecycle-aware service baselines and correlation remain unfinished. Current bounds and
verification are recorded in [monitoring-increment.md](monitoring-increment.md),
[usage history](usage-history.md), [metric collectors](metric-collectors.md) and
[native Logs Center](log-center-native.md) and [performance diagnosis](performance-increment.md). Earlier sections below
record their historical acceptance and must not be read as completion of the
full product. Whole-roadmap consolidated verification remains owed.

Current increment: [manual native log-code filters](log-code-filters.md). Backend
source-specific parsing, native forwarding, strict returned-code enforcement and
retained selector metadata are implemented locally. Final owner and independent
backend gates passed 378 tests in 60.53 and 60.79 seconds, respectively, with Ruff
and 13-file formatting clear. Final production/test/frontend review is clear.
The remote-only manual control and captured-result label passed 43 frontend tests,
lint, formatting, TypeScript and production build; independent frontend source
review is clear. Mounted and live verification remain pending.

The manual [Server logs for a usage hour](performance-log-context.md) panel now
connects fresh warning/severe logs and the private hourly comparison through an
actual request-local source admission witness and a single 90-second budget.
Same-Server/time context is explicit; service association, causality, clock
synchronization and historical continuity remain unknown. The composite is
transient, while separately committed snapshots can remain private history.
The focused owner gate passed **517 tests in58.81s** and the independent rerun
passed517 in62.75s, Ruff/eleven-fileformat clear. Independent source/test/UI review
cleared the admission-step classification correction.
Frontend **40 tests**, lint, TypeScript and production build passed. The opt-in
context preview passed40 tests17.40s and independent40 tests17.61s with Ruff and
three-file formatting clear. Broader regression passed; mounted visual and live source proof remain
unverified. No schema, dependency or source-trust expansion was introduced.

Earlier combined backend verification on 2026-10-10 (before current settings): **2,267 tests passed**, 13
environment skips and one existing Starlette/httpx TestClient deprecation warning
in 280.40 seconds, with Ruff and 254-file formatting clear. The approved background
log contains its final success sentinel. This includes the connected Server hour
context, admission-step correction and its opt-in private preview. Full-roadmap
implementation and consolidated verification remain unfinished.

Previous combined backend verification on 2026-10-09: **2,206 tests passed**, 13
environment skips and one existing Starlette/httpx TestClient deprecation warning
in259.66 seconds, with Ruff and247-fileformat clear. The approved background log
contains its final success sentinel. This includes the source-admission correction,
owned Server/service preview and unattended Console/IIS collector extension.
No optional native dependency, live source or mounted visual compatibility is
established. Full-roadmap consolidated verification remains owed.

Previous combined local verification on 2026-10-09: **2,132 backend tests passed**,
13 environment skips and one existing Starlette TestClient deprecation warning
in229.99 seconds; Ruff and241-file formatting passed. This includes both configured
Server/service probe checkpoints and the shared observation/Settings changes,
but predates the source-admission classification correction and their opt-in preview
fixture extension and unattended Console/IIS snapshot plans. Frontend **34 tests**,
lint/format, TypeScript and production build passed. This is a regression check
of current local code, not whole-roadmap completion. The latest dependency audits belong to
the earlier `09e7b95` checkpoint and reported zero known vulnerabilities. The
optional Oracle dependency overlay remains uninstalled and unaudited.

The source-admission correction passed the 667-case service-probes gate in52.77s.
Independent review and the isolated 78-case performance-admission gate passed
in20.27s, with Ruff and three-file formatting. Controlled unverified Server/service
admission now retains `SOURCE_UNVERIFIED` and safe recovery guidance; timeout,
session, storage and unrelated policy classifications are preserved. This narrow
check does not cover the preview fixture extension or complete the roadmap.

The opt-in [Server/service preview fixture](service-probe-fixture.md) is now locally
verified: builder35 tests14.01s and independent35 tests13.94s passed, with Ruff and
four-file formatting. The owned HTTPS peer exercises final-only native facts,
metadata-established connection reuse, actual owner/reader results, private reload,
cancellation cleanup and strict fixed inputs. Original inventory/usage/collector
identities are preserved and the extension defaults off. Expiry retention relies
on earlier production/API proof; mounted visual acceptance remains pending.

Unattended Console/IIS snapshots passed the final owner240-case gate in46.07s and
independent source review/corrected240-case gate in46.19s, Ruff/14-fileformat clear.
Actual native zero-Portal-contact, mixed verification, current configured/runtime
grants and credential rotation, private rereads, self-trace exclusion, real worker
cancellation/rollback/pool release, stale lease withholding and durable schedules
are covered. An existing0.2s timing-dependent deadline test was corrected to expire
a real timeout after the first commit; production deadlines remain unchanged.
Native acquisition success stays distinct from incomplete coverage. Mounted visual
acceptance and live/native compatibility remain unverified.

Console source passed 37 focused tests, IIS projection 39, and real ASGI/runtime
integration 34; independent reruns and backend/API review cleared these boundaries.
Actual synthetic browser checks covered all four source types, source-specific
filters, exact private trace links, three IIS events and two saved warning rows.
Desktop/mobile captures and fresh UI review cleared the extension. The mobile
Logs Center table contains overflow and demonstrated focused ArrowRight movement;
this does not change the separate history-table keyboard limitation below.
No live Portal/agent/database proof or whole-product completion is claimed.

Private performance diagnosis passed42 focused domain/API cases and an independent
rerun. Exact Portal/account ownership, retention before pruning, bounded causal
baseline selection, decimal-string native durations, safe projection and actual
sign-out/expiry checks are covered. Reads create no new trace, extend no idle
activity and contact no upstream peer. Actual synthetic success/failure browser
flows and four desktop/390px captures passed a fresh bounded UI review. Mobile
step overflow is contained and focused keyboard movement was observed. At320px,
no-overflow was not established; this remains a documented narrow limitation.
The full performance section is not complete.

Fixed Portal probe backend foundation passed22phase cases plus independent22,
207focused service/existing-read cases,5actualHTTPS plus independent5, and85
connected application/session/storage cases (18new). Independent review cleared
fixed paths/params, safe DTOs, real callback privacy, verified TLS/reuse and the
corrections for response-shape recording and admission timeout. Actual request
traces are durable. Native collections now have immutable typed private payloads
and retained diagnosis:103storage/API cases plus independent103/source review,
207probe regressions and reversible migration/cancellation-pool proof passed.
React controls/results passed22tests/lint/format/types/build and source review;
owned HTTPS fixture110passed. Actual manual/double-click/no-replay/account/reuse/
failure/retained-reload browser flows and four desktop/mobile captures were reviewed.
A source-reviewed correction now separates Console recording status from fixed
read failure. Post-correction visual/clean-log proof remains pending after browser
security refused the saved internal error page. See
[fixed probe foundation](performance-probes.md); no live Portal proof is claimed.

Retained hourly native average-response comparison is now implemented locally:
12 prior UTC weekday/hour slots, five complete-hour minimum, conventional median,
explicit missing/partial evidence, unknown continuity and private current-source
admission. The focused backend gate and independent rerun both passed152 cases;
actual ASGI capture/lookup cancellation, rollback/pool release and late sign-out
are covered. Root reproduced19 fixture checks; frontend26tests/lint/format/types/
build and independent source review passed. Browser visual acceptance remains
pending under the documented saved-page security block. Comparison-specific idle
expiry/storage outage and PostgreSQL execution were not newly reproduced. See
[hourly comparison](usage-comparison.md). The1460combined gate above predates this
increment; whole-roadmap consolidated verification remains owed.

Optional SQL Server transport/setup passed183focused cases; independent transport
gate152 and composition source review clear. Root verified official5.3.0 Windows
CPython3.14 wheel hash/ABI/no-runtime-dependency metadata. The shared startup owner
also corrects Oracle's creation-phase cancellation gap: root and independent
Oracle setup178passed, including three actual Windows startup regressions. These
gates are synthetic process/composition proof; optional dependencies remain
uninstalled/unaudited and no native contact occurred. The1460combined gate above
predates these changes; consolidated whole-roadmap verification remains owed.

Configured public Server information probes are implemented locally. Strict
configured aliases, current unique public/admin registration and one fixed
anonymous GET precede target-only native evidence. Server operation baselines
remain withheld because legacy history cannot establish a physical-target cohort.
Safe input refusal and logical admission-timeout trace labels were corrected in
review. The owner gate passed512 cases in36.71s; independent review and512-case
rerun in37.05s cleared the source, with Ruff and20-file formatting. Root reproduced
frontend30 tests,152-file lint, formatting, TypeScript and production build.
Real migrated ASGI tests cover private reopening, session/cancellation/storage
fences and legacy Portal compatibility; isolated HTTPS tests establish actual
TLS/refusal/reuse/bounds. Mounted/responsive UI and production environment-proxy
exclusion are not established. Service queries and whole-step completion remain
unfinished. See [configured Server read](server-information-probe.md).

Configured service empty-count probes are implemented locally. Default-empty
backend-only selections, exact registration, distinct scoped Server credentials
and current strict layer capability checks precede fixed integer-zero queries.
Only the final query contributes native/HTTP facts. The local catalog creates no
trace or idle activity, and Server/service baselines remain unavailable without
physical cohort provenance. Real migrated ASGI tests cover credential rejection,
private reload, native/body/credential absence from SQLite/WAL, actual session
expiry/sign-out, cancellation cleanup and required-storage withholding. Owned
HTTPS verifies connection reuse without borrowed phases, TLS/redirect refusal and
response bounds. The owner gate passed666 cases51.52s; independent source review
and666-case rerun51.58s cleared the increment, with Ruff/22-file formatting. Root
frontend34 tests/lint155/format/types/build passed; independent React source review
cleared. Mounted/responsive/manual visual proof and live compatibility remain
unverified. See [fixed service query](service-query-probe.md). Step7 and consolidated
whole-roadmap verification remain unfinished.

Native history's final correction passed **71 focused tests** and an independent
71-case rerun. Late/equal-time additions update protected buckets only with exact
reconstruction from surviving previous native evidence; expired/evicted siblings
cannot be fabricated. Metric collection passed **30 focused tests** and independent
review of source identity and worker lease fences. Browser checks used the actual
synthetic session/storage/worker composition: complete/partial/unknown UTC history,
six-page navigation, two saved native metric sources and a paused schedule, exact
int64 and genuine zero values. A fresh bounded UI review cleared the extension.
Horizontal keyboard movement in the new history table was not established by the
immediate ArrowRight measurement; the focusable region and contained mobile
overflow were inspected. No native/live or whole-product completion is claimed.

Scheduled log/report extension: root focused monitoring **152 passed**;
independent scheduler review **150 passed** before two additional root coverage
regressions. Frontend **16 tests**, lint/format and post-fix TypeScript/build pass.
Actual production-composition fixture queued a run, saved two private selections
and created a paused120-second schedule. Desktop/mobile inspection and a fresh
bounded UI review cleared the extension after correcting settled error wording.
Shared inventory identity regression:228 passed with Ruff/172-file format;
full whole-roadmap
verification still remains owed. See [collector limits](monitoring-collectors.md).

## Foundation increment

Acceptance: documented architecture guidance; a runnable Windows development
setup; separate FastAPI and React apps; navigation covering the agreed product;
real read-only Portal health and Sharing API probes with bounded concurrency,
timeouts, TLS verification, ArcGIS error-body handling, and explicit Unknown states;
an API-backed overview and Health page; focused backend tests and frontend checks.

The foundation increment did not implement authenticated administration, inventory,
dependency extraction, user-access testing, database persistence, workers, alerts,
or full Enterprise diagnosis. Those remain part of the product roadmap.

Verified on 2026-10-07: 31 backend tests, backend lint/formatting, frontend
lint/type checking/production build, and both dependency audits passed. Real
read-only Portal Health and Sharing API probes returned expected HTTP 200 JSON
responses from the Windows Console host. These are endpoint observations only.

Manual refresh bypasses the normal 30-second cache after a five-second minimum
interval. Concurrent retries share one probe cycle. Malformed Sharing API field
values remain Unknown. Mobile table scrolling is contained within the results
region; its hidden column label is positioned relative to that scroller.

The independent finish review resolved the manual-refresh, Sharing-response,
and mobile-overflow findings. The corrected desktop and mobile captures match
the implemented direction. This is approval of the bounded foundation only;
the remaining product capabilities stay Planned.

## Content, dependencies, and access increment

Acceptance: working Content & Apps search with query, owner, type, sharing filters,
pagination, and safe item details; bounded common item-data dependency extraction;
public sharing restriction and named-user prerequisite reports; explicit visibility,
unknown states, and recovery; organized OOP backend services and small React
components; regression tests, desktop/mobile verification, updated design and
security documentation, and a local checkpoint.

Implemented read-only endpoints: `/api/content`, `/api/content/{item_id}`,
`/api/dependencies/{item_id}`, and `/api/access/{item_id}`. All item IDs, search
parameters, and depth inputs are validated. ArcGIS HTTP-200 error bodies are
errors, malformed search responses are not presented as empty successes, and
pagination must advance. The UI uses 20-item pages and asks for narrower filters
at the 10,000-start limit.

Content reads use a fixed HTTPS Portal origin, verified TLS, no redirects, a
four-request semaphore, and a 2 MB response limit. An optional `SecretStr` token
is sent through the Esri authorization header only. Raw configuration, descriptions,
credentials, URL query strings, and external error details are not returned to
the frontend. Public health probes remain independent of that token.

Dependencies preserve cycles, duplicate relationships, JSON reference paths,
missing metadata, and unverified URLs. Limits: depth 3, 25 nodes, 80 edges, and
20 seconds including queue time, with explicit partial-result warnings. External
services, custom code, resources, relatedItems, reverse dependencies, and a full
organization graph remain outside scope. Access traces show one shortest path
per node; the dependency report retains every extracted edge within its bounds.

Public access restrictions follow observed sharing metadata. Named-user reports
show prerequisites only; username entry is not a user session. Group membership,
account state, service permissions, and effective access are not tested. Every
report retains `effective_access_tested=false`. Request access logging is disabled
by the startup helper so investigation usernames are not stored in server logs.

Verification on 2026-10-07: 64 backend tests passed, backend lint/formatting and
frontend lint/format/type-check/production build passed. Live anonymous search
returned zero visible indexed items. This is not proof of an empty Portal.
An isolated synthetic UI fixture verified mixed application references, a cycle,
unavailable metadata, external URLs, and public/named-user findings without
contacting the target Portal. Desktop and mobile navigation/report layouts were
inspected. Dependencies did not change; the foundation's clean dependency audits
remain the latest dependency audit evidence.

The independent finish verdict is Ship for this bounded localhost-only increment
(17/20 quality matrix), with no material finding left open. The review corrected
desktop form help wrapping, mobile evidence headings,
the unavailable-state label, path wording, and request-log privacy. The current
three sections were marked Read only; administration, sign-in, membership-aware
user checks, performance, server/data-store probes, and durable operations stay
Planned.

## Portal sign-in and local sessions increment

Acceptance: built-in Portal username/password sign-in, verified identity and
expiry, session-scoped content reads, explicit anonymous mode and sign-out,
origin/CSRF/input/attempt protection, cache isolation, security regressions,
browser verification, updated guidance/design, and a local checkpoint.

Implemented `/api/auth/session`, `/api/auth/login`, `/api/auth/logout`, and
`/api/auth/anonymous`. Credentials are exchanged only with the fixed configured
HTTPS Portal's Generate Token endpoint; Community Self verifies the token's actual
enabled account. The UI displays allowlisted account facts, role at sign-in, and
the current expiry. Any permitted Portal account can use this read-only slice;
the reported role does not authorize future administration operations.

The browser receives an opaque HttpOnly, SameSite=Strict cookie scoped to `/api`;
Portal tokens stay in a bounded backend store keyed by a cookie hash. Identity
changes rotate cookie, context, and CSRF state. Origin checks and per-session
CSRF protect mutations; login JSON is limited to 8 KiB and validation never echoes
submitted credentials. Failed attempts are limited to five per 15 minutes, with
Retry-After. The local development proxy shares that budget across browsers.

Sessions end after 15 minutes without content activity, at the earlier Portal
expiry (with a 30-second margin), or after at most one hour. Status polling never
extends the idle deadline. The expiry timestamp reflects the earlier idle or
absolute deadline; completed content requests refresh that timestamp. Logout
destroys the Console token copy, and late responses cannot return protected data
after the session ends. Backend restart ends all in-memory sessions.

All four content/investigation reads use per-request identity services with shared
request/traversal gates. They never use `CONSOLE_PORTAL_TOKEN` as a browser fallback;
that optional variable now applies to the CLI only. React query keys include the
public session context, and transitions cancel/remove previous private results.
Expired or unverifiable connections hide content and offer sign-in or explicit
anonymous recovery. Health remains independent and publicly observable.

Verification on 2026-10-07: independently rerun backend lint/format and **101 tests
passed**. Two frontend cache-isolation regression tests, lint, formatting, type
checking, and production build passed. The cache tests cover a polled expiry that
keeps the same context ID, in-flight cancellation, and account-change isolation.
Synthetic browser verification exercised invalid sign-in, verified identity,
reload, owner-to-reader switching (four to three visible items), sign-out, and
expired-session recovery after a fixture backend restart. Explicit anonymous
recovery restored only the three public fixture rows.
The sign-in screen was inspected at desktop, 643px, 390px, and 320px widths with
keyboard focus. The live configured sign-in screen was checked without submitting
credentials. Successful authentication against the real Portal remains unverified.
Dependencies are unchanged from the previous clean audits.

`CONSOLE_ORIGIN` is the exact allowed local browser origin. This is a single-process,
trusted-computer development setup. HTTP localhost omits Secure; cookies are
host-scoped across ports despite separate origin-derived names. HTTPS origins set
Secure. Shared deployment, Console permissions, durable audit/storage, SSO/MFA,
automatic renewal, and Portal-wide token revocation are outside this increment.
The next checkpoint adds real Users & Groups search; membership-aware access
evidence follows it.

The independent full review found one same-context polling/cache defect. Its
verdict pass scored that fix resolved and returned Ship for the reviewed local
slice. The fix clears expired/unverifiable content caches without refetch loops;
the expiry recovery capture contains no private rows. This is not full production
or successful live-authentication approval. The design extension is documented
in DESIGN.md and its sidecar.

## Users, groups, and roles increment

Acceptance: authenticated visible-user search and exact username inspection;
safe account facts, reported role/privileges/memberships; groups search/details
and separate paged members; permitted custom-role catalog; explicit unknown,
empty, permission, expiry, and truncation states; session isolation; browser and
regression verification; documentation and a local checkpoint.

Implemented six GET routes: `/api/users`, `/api/users/detail`, `/api/groups`,
`/api/groups/{group_id}`, `/api/groups/{group_id}/members`, and `/api/roles`.
These use documented Community search/profile/group/userList reads and the
organization's custom-role catalog. Community visibility/indexing applies; this
is not a complete organization roster. Profile membership types are accepted
only when attributed to the inspected user. Missing groups/privileges stay
unknown; explicit empty lists and bounded truncation remain distinct.

All directory reads require the verified browser session, share the existing
four-request transport gate, and retain fixed-origin TLS/size/token/late-response
controls. Usernames are encoded as a single validated path segment. Invalid
directory input receives a safe 422 with no raw input echo. Page counts must be
exact browser-safe integers. HTTP informational request logging is suppressed
to prevent outbound URLs logging searched subjects.

The frontend adds small Users, Groups, and Roles components with literal search,
exact lookup, typed account/group facts, membership tables, collapsible privilege
lists, separate member errors, and bounded pagination. All ten content/directory
query families are scoped to the current session. Anonymous transitions clear
private directory evidence even when the context ID is unchanged.

Verification on 2026-10-07: independently rerun backend lint/format and **228 tests
passed**; three frontend session-cache tests, lint/format, TypeScript, and build
passed. Synthetic browser checks verified 26 owner-visible/25 reader-visible
accounts, user/member pagination, lookup and evidence omissions/attribution,
role catalog, unavailable/empty results, permission denial, account switching,
logout, and directory expiry recovery after a backend restart. Public content
still showed only three fixture rows after anonymous recovery. Layouts were
inspected at 1440, 390, and 643px. Dependencies and environment keys are unchanged.

The independent full finish review returned **Ship** for this bounded localhost
read-only increment, with no material fixes. It opened all eleven supplied
captures and reviewed the new directory/session seams. The launcher/detector
remains unavailable under the shell allowlist; no detector pass is claimed.
The design comparison preserves the incumbent system and records the ordinary
extension separately.

The live configured directory gate was checked without credentials. Successful
live authentication/directory reads remain pending. This increment neither joins
directory evidence into Access Investigation nor tests effective service access;
the next goal is membership-aware sharing evidence. See [directory boundaries](directory-increment.md)
and [the finish review](directory-review.md) for the bounded verdict.

## Membership-aware access increment

Acceptance: join the selected subject's observed organization/memberships with
visible item sharing through the operator's own verified session; preserve unknown
effective access, visibility limits, anonymous behavior, and session isolation;
show subject facts and matched groups with profile/group links; bounded reads,
meaningful regressions, synthetic browser evidence, review, and a local checkpoint.

The existing `/api/access/{item_id}` route adds allowlisted `subject` facts and
per-reference matched groups, availability, and truncation. A profile's group list
reports membership for its subject; nested role attribution may remain unknown.
The item-group `admin/member/other` buckets describe the operator and are combined
only as visible shares. Exact Portal Self organization equality supports org
sharing. Explicit conflicting nonmembership excludes a positive match; absent,
empty, unavailable, or truncated evidence never becomes a definite named-user denial.
Public-sharing and ownership prerequisites retain their independent evidence.

Enabled/disabled observations are separate from sharing. A reported disabled
account or evidence timeout makes the overall report incomplete. Unavailable
profile facts remain explicitly unavailable even when every observed reference
already has public/ownership prerequisites. No account is impersonated, privileges
are not evaluated, and `effective_access_tested=false` remains on every report.

The evidence phase reads one profile, at most one Portal Self, and bounded item
groups only where useful. It retains the shared four-request gate, TLS/no-redirect
boundary and 2 MiB response ceiling, adds a 15-second queue-inclusive budget to the
20-second dependency phase, and retains at most 100 unique item groups per reference.
Profile memberships keep the existing first-100 bound. Finished partial facts are
preserved, pending tasks cancelled, and session rejection/sign-out/expiry withholds
the response rather than masquerading as unavailable evidence.

Verification on 2026-10-08: root reran backend lint/format and **324 tests passed**,
including the unchanged 228 regressions and 96 new access cases. Three frontend
cache regressions, lint/format, TypeScript, and build passed. Synthetic browser
checks showed group/org matches, restricted references staying unknown, disabled
and unavailable subjects, a consistent sharing-only result, and anonymous recovery
without private profile/group facts. Six valid captures cover 1440px, 390px, and
643px layouts. The expanded content fixture has eight owner-visible, six reader-
visible, and four public items; older increment counts describe their earlier fixture.

The fresh independent finish review returned **Ship** for this ordinary local
extension, with no material fixes. Its source and six-capture review did not
independently rerun root checks or establish live Portal/keyboard behavior. The
first review was interrupted by quota and replaced with one fresh review. The
launcher/detector remains unavailable under the shell allowlist; no detector pass
is claimed. Design comparison records the incumbent system separately.

No dependencies, environment keys, or Portal write routes added. Successful live
authentication and real private membership/sharing examples remain pending. Full
service authorization, durable records, workers, and administration remain roadmap
work. See [membership boundaries](access-membership-contract.md) and
[the bounded review](access-review.md). Next implementation is step 4.

## Operation records and public collectors increment

Acceptance: private durable traces and request steps; actual public health jobs
with measured results, cancellation/new-record retries, schedules and recovery;
versioned PostgreSQL/development SQLite storage; bounded execution, redaction,
owner isolation, visible storage outages; integrated UI, meaningful regressions,
independent review, setup guidance, design comparison, and a local checkpoint.

Implemented `/api/traces`, `/api/traces/{trace_id}`, `/api/jobs`, job cancellation
and retry, `/api/schedules` creation/update, and authenticated Console self-health.
All content/investigation/directory reads record actual safe outbound spans.
Current collectors use only public Portal health endpoints; unattended authenticated
collection needs a separate credential boundary and remains future work.

The database persists jobs, schedules, leases, ordered steps, safe results, and
retention policy. Competing claim/admission and late-owner completion are guarded.
Recovery marks expired work Interrupted and replays only safe reads within bounds;
stored cancellation prevents automatic replay even after a stale recovery snapshot.
Retention, resource limits, setup, and error semantics are documented in
[operation boundaries](operations-increment.md).

Verification on 2026-10-08: root backend lint/84-file formatting and **387 tests
passed**, with eight explicit opt-in PostgreSQL skips. **Eight separate actual
PostgreSQL 17.11 tests passed**, covering migrations, a runtime identity without
schema CREATE, persistence, account isolation, claims/admission, recovery, and real
concurrency regressions. Ten frontend Node tests, lint/format, TypeScript/build,
and both dependency audits passed. The new tests preserve the prior 324 backend
regressions and use real migrated storage with synthetic outbound HTTP.

Actual fixture UI checks covered recorded reads, completed/failed/cancelled jobs,
retry history, schedule changes, restart persistence, account switching/foreign
record denial, sign-out, empty own records, and unavailable schemas. Ten valid
captures cover 1440px, 390px, and 643px. The fresh finish review returned **Ship**
for the local section with no material UI changes or recaptures required. A separate
code review found two defects; real regressions reproduced both and its verdict
pass scored both corrections **Resolved**. See [review scope](operations-review.md).

Production PostgreSQL/TLS/backups, shared sessions, Console administration roles,
authenticated collectors, live credential verification and all remaining roadmap
steps are still incomplete. No real Portal mutations or deployment occurred.
Next work is step 5, whole Enterprise inventory and independent component health.

## Enterprise inventory and health increment

Acceptance: explicit backend trust; documented Enterprise 11.4 Portal/federation,
service/folder, machine, registration and certificate reads; independent resource
observations and catalog completeness; DNS/verified TCP/TLS for configured gateways;
private durable snapshots; actual request traces; separate authenticated backend
collector identity; cancellation/expiry/privacy/bounds regressions, browser evidence,
independent review and a local checkpoint.

Implemented `/api/inventory`, `/api/inventory/latest` and `/api/inventory/collector-status`.
Interactive reads use the verified browser account; the same inventory service runs
as `enterprise_inventory` jobs/schedules with a separately configured, expiring
backend token whose exact owning account is verified by Portal every run. No browser
token is retained for unattended work. Server-token exchange occurs only after both
reported public/admin bases match backend configuration. Reported addresses can be
safe evidence without becoming authority to contact them.

Actual service runtime is separate from configured state and pooling metadata.
Registration does not establish database/Data Store connectivity; machine catalogs
do not establish Windows CPU/RAM/disk health. Certificate date validity does not
establish a deployed TLS trust chain. Unconfigured, denied, malformed and interrupted
catalogs remain explicit; completed service observations survive later budget expiry.
Inspection is bounded to 90 seconds, 120 admitted checks and 300 resources. Snapshots
retain only projected DTOs, expire after 30 days, and cap at 20 per actor/1000 per Portal.
Idle worker pruning and read cutoffs enforce age without needing a new inspection.

Verification on 2026-10-08: full backend gate **618 passed**, eight optional PostgreSQL
skips, Ruff lint/111-file formatting; a later folder-count correction passed **52 focused
tests**. Two newly added optional PostgreSQL tests were subsequently formatted and
the complete **10-test real PostgreSQL 17.11 suite passed**, with runtime schema CREATE
revoked. New proof covers actual inventory API persistence, redaction, case-sensitive
ownership, concurrent actor caps and idle expiry. Ten frontend tests, lint/format,
TypeScript and production build passed. Dependencies did not change from the clean
step 4 audits. This is focused increment evidence, not the final whole-product gate.

Actual synthetic browser workflows exercised inspection, partial/denied catalogs,
stopped service runtime, expired certificate validity, unknown OS/data connectivity,
missing gateway configuration, a real durable inventory collector, backend restart,
empty reader isolation and ended-session recovery. Nine valid final captures cover
1440px, 390px and 643px; two screenshot crop defects were replaced with explicit
viewport capture bounds without UI changes. The fresh independent UI verdict is
**Ship**, with no material fixes. Separate code review approved corrected retention,
partial observation, safe reported-address, gateway-budget, credential-lifetime and
folder-count findings, then the narrow PostgreSQL additions. Reviewers inspected
source/evidence and did not independently rerun root tests. No detector pass is claimed.

No live Portal mutations, real credentials, host changes or deployment occurred.
Trusted server/gateway bases, network/CA trust, permitted live admin reads and separate
backend collector credentials still require setup. Standalone Server authentication,
OS agents and deeper Data Store health are not supplied by this increment. Steps 6–13
remain unfinished. See [inventory boundaries](inventory-increment.md) and
[independent review scope](inventory-review.md). Next work: Monitoring and Logs Center.

## Monitoring and Logs Center — historical foundation checkpoint

Step 6 is unfinished. Implemented backend readers query bounded Portal/Server logs,
project private diagnostic patterns and group them; existing Server report catalogs,
definitions and data are read without creating or modifying reports. A configured
Server must match exactly one current Portal registration by public and admin bases
before scoped token exchange. Registration discovery never creates a destination.
At that foundation checkpoint these services were not yet wired to routes or UI.
The connected read/UI increment is now described in monitoring-increment.md;
fixed log/report collectors are now described in monitoring-collectors.md;
scheduled database/host collection remains unfinished.

Log reads retain completed pages after later failures, preserve same-page repetitions,
stop on nonadvancing cursors and flag ambiguous timestamp-boundary overlap. Three pages,
600 scanned rows and a 24-hour query window bound each source. Subject/service/request
filters remain out of result text and traces. Fixed diagnostic sentences classify
symptoms, not root causes or original log messages. Server elapsed milliseconds are
documented; Portal elapsed units remain unverified.

Report selection resolves an opaque reference against a fresh bounded catalog; returned
metric/resource pairs must match the observed definition. Numeric values must be finite,
nonnegative and correctly integral for counts. Null/invalid values remain missing;
slice timestamps mark endings. Requested aggregation minutes are informational and
never become an invented bucket duration or request rate. Response-time values retain
their native seconds: Esri's existing-report example plots raw query values in seconds,
consistent with11.4 Manager's average/maximum response statistics. Report metadata,
names and resource paths are withheld. Limits retain
useful partial evidence: 100 report definitions, 40 series, latest 288 slices.

Verification on 2026-10-08: **718 backend tests passed**, ten optional PostgreSQL skips,
Ruff lint and 122-file formatting clean. The 99 monitoring cases compose the actual
InventoryClient and SessionStore against synthetic remote HTTP only. They cover exact
trust/token boundaries, source/component filters, privacy sentinels, huge integers,
null/nonfinite samples, page multiplicity, malformed/denied sources, report identity,
missing/extra/large series and sign-out. Independent source review corrected log
number/filter/multiplicity, large-definition retention, Unicode and ambiguous-registration
defects; the final narrow corrections were cleared source-only. No frontend or schema changed,
no new dependencies, no live access or mutations, and no complete monitoring verdict.

Next: protected source-selection/query routes with actual traces and total budgets;
Logs/Monitoring pages; session-bound live tail; durable private log/metric retention,
rollups and real collectors; Windows/database/IIS/Data Store sources with separate
pre-contact authorization. Portal elapsed-unit and supported wait-metric verification remain.
The later diagnosis, alerts, governed administration and deployment roadmap is unchanged.
See [acceptance contract](monitoring-acceptance.md).

## Ownership

| Boundary | Location | Responsibility |
|---|---|---|
| External communication | backend/app/clients | Read-only ArcGIS calls and interpretation |
| Health domain | backend/app/health | Models, aggregation, caching |
| Content domain | backend/app/content | Search, safe item details, reference extraction |
| Dependency domain | backend/app/dependencies | Bounded graph traversal and paths |
| Access domain | backend/app/access | Sharing findings and explicit access limits |
| Authentication | backend/app/auth, clients/portal_auth | Session lifecycle, cookie/origin/CSRF boundary, fixed Portal sign-in, identity-scoped read construction |
| Directory domain | backend/app/directory, clients/directory | Safe profile/group/member/role contracts, bounded mapping, identity-scoped reads |
| Operations and storage | backend/app/operations, storage, migrations | Private records, jobs/schedules, claims/leases, retention, versioned database schema |
| Public collector | backend/app/health/collector | Bounded actual probes, progress and safe measured results |
| Inventory domain | backend/app/inventory | Explicit target registry, bounded observed catalogs/health, private snapshots and separate collector credentials |
| Monitoring domain | backend/app/monitoring | Private bounded log/usage readers, configured-registration resolution, retained collections/tail, native service history, fixed log/report and metric collectors, and granted database/agent transport |
| Read-only local agent | backend/app/agent | Configured Windows volume/CPU/memory and reparse-aware bounded IIS reads; independent authentication, no deployment or write endpoints |
| API | backend/app/api | HTTP routes and dependencies |
| Runtime configuration | backend/app/core | Validated backend settings |
| Frontend data access | frontend/src/api | Typed Console API requests |
| Health lifecycle | frontend/src/features/health | Query hook and health components |
| Connection UI | frontend/src/features/auth | Sign-in, verified identity, expiry/recovery, scoped cache lifecycle |
| Directory UI | frontend/src/features/directory | Visible user/group search, exact profile lookup, memberships, members, custom roles |
| Operations UI | frontend/src/features/operations | Account-scoped history/steps, collector controls/schedules and Console self-health |
| Inventory UI | frontend/src/features/inventory | Five protected sections, shared explicit inspection, private snapshot and evidence disclosures |
| Monitoring UI | frontend/src/features/monitoring | Explicit source reads, native-unit timelines, private UTC usage history and saved collections, session-bound tail, exact database counters and Windows/IIS evidence |
| Content and investigation UI | frontend/src/features/content, dependencies, access | Filters, details, evidence lists, sharing reports |
| Navigation and layout | frontend/src/layout | Shared application shell |
| Feature catalog | frontend/src/config | Sections and honest readiness status |

## Overview surface

Mode: Operate. The first viewport must show the current observed status, the scope
of checks, an endpoint results table, and a clear connection recovery action.
Use English product labels initially, consistent with the ArcGIS terminology in
the specification. Arabic localization remains open.

## Direction contract

THESIS: An evidence-first operator workspace where observed endpoint results and
unconnected capabilities are immediately distinguishable.

OWN-WORLD: White work surface, slate navigation, blue action color, restrained
semantic status colors, Segoe UI, consistent small icons and thin table rules.

STORY: Identify what was checked, inspect its evidence, navigate to the responsible
section, and connect the remaining environment as later increments arrive.

FIRST VIEWPORT: Persistent navigation at left, environment and read-only indicator
above the workspace, a compact status summary and refresh action, an endpoint
table, then coverage and next-step information. On mobile, navigation opens as a
drawer with the same task order.

FORM: Direct implementation of the authorized administration workspace. The
Impeccable launcher is unavailable under the shell allowlist; no concept seed or
standing workflow preference is recorded. No generated raster assets are needed.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish
review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.
