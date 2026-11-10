# Portal index/license observations: controller design and review

Status2026-10-21: read-only design complete; internal Phase B approved with concrete
corrections. Implementation59393 is TERMINALexit0 in the same session, requested
Opus5.5 High. Author276 backend/18.79s,235 frontend/617.7ms and quality gates pass;
no independent checks yet and nothing is verified complete here.

Claude authors all production/tests/runner/feature docs. Codex guides/challenges,
reviews all diffs including existing-test changes and independently verifies.
Broad remaining-work source boundary is approved; minimal manifests and exclusions
persist. Exact Opus5.5 High requested, first-party signed-in account verified.
No actual init metadata or runtime-artifact inspection is claimed.

Owned Phase A85367: terminal exit1/error_max_turns25, no final report. Same session
3a48b18b-4c83-4961-b959-2e9217ac8500 resumed read-only as38252: terminal exit0,
complete report returned via process stdout. No readOnlyViolation metadata was
available in stdout; independent tracked-unstaged/untracked checks remained clear.

Codex source review confirms existing fixed authenticated InventoryClient, bounded
CollectionRun, private full snapshots and collector, generic facts/categories and
small inventory page can be reused. The separate-endpoint alternative was rejected
for unnecessary duplication, not an unavoidable migration. Interactive final
session confirmation withholds responses but may follow an actor-owned snapshot
commit; no stronger no-write-after-signout promise is made.

Design challenges/decision in claude-portal-platform-phase-b.md:
- prioritize exactly two platform reads inside the same90s/120request/300resource
  limits so large estates don't always starve them, explicitly costing discovery
  capacity and adding exactly two calls to the old bound-test fixture;
- fixed three expected index names, independent top-level sync boolean, strict
  counts/zero/differences and no health/cause/reindex conclusion;
- no prefix treated as unique when an oversized array can hide duplicates;
- five license groups, exact per-group fields and positive bounded date policy,
  no arbitrary extra metadata, global expiry/usability score or invented sentinel;
- exact integer date arithmetic and explicit Console-read-start time reference;
- missing historical categories mean not included, without an invented age/cause;
- meaningful real-route/current-final authority, private storage/collector and
  bounds/privacy regressions; old outcomes/assertions must stay.

Primary public Esri documentation checked on2026-10-21:
- https://developers.arcgis.com/rest/enterprise-administration/portal/indexer-status/
- https://developers.arcgis.com/rest/enterprise-administration/portal/license/
The singular license resource and top-level syncStatus are verified schema facts;
milliseconds follows the11.4 example rather than an explicit unit declaration.
No real target/credential/license information was inspected.

Restart indicators remain the last accepted checkpoint:935 backend/235 frontend
independent bounded proof, feature docs accepted and38 reviewed paths saved/staged.
Native/mounted/full-product proof and broader roadmap work remain pending.

## Initial source/test review and requested round1

Codex reviewed the full new platform projection/composition and477-line test file,
existing-test helper defaults and exact11-to13 budget adjustment, synthetic fixture,
7-file runner scope/test patterns, UI wiring and feature docs. The44 new cases
explain the276 slice count. No native-projection blocker identified. Existing
outcome assertions remain. Round1 requests: always release and boundedly settle
the held request in finally, express stable distinct InventoryPage identities so
cross-section search cannot hide new results, and correct related proof/POST/six-
section wording. See claude-portal-platform-review-round-1.md. The React identity
finding follows source and primary React documentation; no mounted reproduction
is claimed. Rework57528 is TERMINALexit0 in the SAME session, requested exact
Opus5.5 High. Codex inspected and accepted all rework: finally releases the peer,
uses at most two3s settlement waits and retrieves any finished exception, with the
final assertion after a passing body; arbitrary cancellation-resistant tasks are
not killed. Stable keys on the six page elements reset local section state without
changing private query identity or triggering native inspection. Docs now describe
six sections, no added POST (existing exchange preserved), actual source-only UI
proof and cancellation limits. Author276 backend/18.22s (no warning reported,
Ruff/7-file format),235 frontend/612.3ms plus lint/format/types/build pass;
main492.09kB. Unstaged whitespace clear. ALL affected code/tests/runner FROZEN for
independent verification; no full or real/native/mounted acceptance claimed.

## Independent verification

Backend81868 TERMINALexit0:276 passed/18.35s, no warnings reported, Ruff/7-file
format clear. Frontend235 passed/671.8126ms (no failed/skipped/cancelled),0 lint
warnings/errors, Prettier/types/build pass; main492.09kB, history96.04kB. Whitespace
clear. Code/tests/runner stayed frozen. Source/test review and local bounded proof
accepted; feature/security docs-only closeout88324 is TERMINALexit0, using
claude-portal-platform-doc-closeout.md in the SAME session. No real/mounted/full
product completion claimed. Codex inspected both final documentation sections,
accepted exact independent proof/scope/input/downgrade wording, and confirmed no
code/test/runner rework or gate rerun was requested after the verified source freeze.
The29 explicit feature/controller paths are saved/staged, with all earlier staged
checkpoints preserved and no commit attempt. Next prepared source assignment:
claude-federation-validation-brief.md.
