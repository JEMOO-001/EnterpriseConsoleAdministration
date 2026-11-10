# Reverse-reference design decision — 2026-10-22

Claude exact Opus5.5 High sessionc3f9a879-22c2-4638-9a7a-bb151c37e4b3 proposed
alternatives in complete owned35142 TERMINAL0 stdout (63turns). Codex challenged
eight source/coverage/authority assumptions. The revised complete owned58939
TERMINAL0 stdout (7turns) accepted those objections, with source evidence that
existing signed-in reads refresh activity and factory gates already span requests.
No design artifact was recovered from runtime storage; no source was edited by
either read-only run. This decision is implementation authorization, not proof.

Chosen: private durable item-ID reference indexing per exact backend Actor, advanced
one explicit bounded batch at a time under a fresh live session. A collector-wide
index is deferred because its identity and visible coverage differ from the viewer.
Only identifiers/closed codes/times/counts are retained, no credential/session/raw
path/title/body/URL data. Restart requires fresh login; no unattended impersonation.

Accepted corrections:
- Search is non-atomic and totals cap at10000. Created ties/order/index lag cannot
  establish exhaustive coverage. Validate pages/cursor, block safely at limits and
  expose walking/walk_finished/blocked with honest fixed uncertainty. No invented
  whole-index eligible, remaining or omitted counts.
- Stored edges are historical candidates. Re-read current source configuration
  before showing confirmed_now; metadata timestamps alone do not establish use.
  Current extraction can show absent/unknown with explicit non-use/delete limits.
- Do not persist arbitrary JSON dictionary paths. Current <=3 paths may be shown
  only after a newly observed match. Hidden or timed-out source rows are withheld
  completely; only a fixed partial/withheld indicator, never hidden IDs/titles/counts.
- URL/root/layer equality and aliases are deferred, not collapsed into ID proof.
- Run/owner/revision CAS, capacity, rebuild/delete/prune and lease checks share one
  transactional admission boundary; final confirmation still withholds late results.
  A lost response may have committed progress: Check status, never automatic replay.
- No auto-continue or native request on mount. Storage-only status does not refresh
  activity. One explicit50-candidate batch (<=101 GETs) and10-candidate lookup
  (<=21 GETs),20s each, existing shared gates and no retries.
- Inspect actual migration head, use structured extractor-limit evidence and
  preserve existing public content/dependency/metadata projection and cache behavior.

Codex chose all four requested decisions: full URL deferral, ten-row lookup,
explicit one-batch Continue for the initial workflow, and owner-private retention
of hidden past candidates until rebuild/prune with no individual disclosure.
This is not the whole reverse-impact/global index/transitive/rescan/relationship/
delete-safety/validation/matrix capability. Those remain roadmap work.

Implementation: same Claude session under claude-reverse-reference-implementation.md,
owned34427,95turn/45minute bounds. Code/tests/runner/feature docs and focused proof
are pending; Codex will review the complete delta and independently verify a frozen
tree before accepting. No live/native/host/SQL call, mutation, browser/server launch,
notification, credentials or paid/reset/API/account/model bypass is authorized.
