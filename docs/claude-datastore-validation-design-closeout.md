# Data Store Phase A: finish the read-only design report

Resume SAME session786bac44-25b6-4398-8294-41c952802e31, exact Opus5.5 High, READ ONLY.
Initial owned54838 ended error_max_turns at31turns without a final report. This was
an internal exploration cap, not permission for implementation or runtime reads.
No Git-visible product/source change was observed. Source scope/exclusions from
claude-datastore-validation-brief.md remain. Don't reread the whole manifest.

Finish the architecture report now using already inspected source. At most8 targeted
source reads are appropriate if needed to resolve a concrete blocker. Return the
complete report through stdout well before the turn cap; do not leave the answer
only in internal reasoning. No shell/edit/write/agents/artifacts/tool workarounds.

Prioritize exact implementable contracts and minimal paths, not generic framework:
1. Two alternatives and the chosen useful workflow(s), explicit configured-site
   validate-all versus selected managed Data Store/machine POST with honest fanout.
2. Current native/Console authority and single-use preview/apply, pre-dispatch durable
   intent/audit, final synchronous send fence, signout/CSRF/grant/config drift, bounds,
   no retry and uncertainty/crash semantics. No fake rollback or result-GET recheck.
3. Reliable selection/discovery: native findItems supplies item path/id, not a
   documented machine list in its generic example. Data Item GET examples contain
   secret-bearing info, but don't establish a portable machine-enumeration schema.
   Do not invent an undocumented GET or infer a machine from a connection string.
   If current machine discovery isn't justified, compare explicit backend-configured
   named selector references (browser sees aliases; no destination authority) with
   a smaller initial workflow. Precisely list what remains unsupported; no placeholder
   can be marked complete. Current configured scope and reported topology differ.
4. Strict bounded projection of machine role/status/health as reported source facts,
   not global topology/replication/availability; per-type/native11.4 acceptance pending.
5. Browser workflow/cancellation/cache isolation, exact schema/migration/retention,
   actual tests/gates, complete minimal file list and any new necessary source paths
   inside approved boundary. All executions stay synthetic; no real setup inspection.

Additional primary sources Codex checked (documentation facts only):
https://developers.arcgis.com/rest/enterprise-administration/server/finddataitems/
https://developers.arcgis.com/rest/enterprise-administration/server/dataitem/
The first is the correct Server findItems page; don't use Kubernetes find-items.

The human permits all remaining steps without per-section gates. Codex's internal
design decision follows your complete report; no new human source/next-step question.
Claude remains sole product/test/runner/feature-doc implementer. All prior denial,
source/privacy, native/live-action, no-stage/commit, model/billing and no-artifact
restrictions in the original brief persist.
