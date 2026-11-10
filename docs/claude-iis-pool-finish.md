# Finish the existing IIS pool implementation

Resume SAME f3137f03-427b-4789-8236-060f0405b48b, exact Opus5.5 High, normal writer.
Owned8507 TERMINALexit1/error_max_turns81, NOT a provider usage limit. No final
report was received; no gate or completion is claimed. Current source is saved
and UNVERIFIED. No competing author/check. Original scope and safety/source/live/
tool/usage exclusions remain in claude-iis-pool-implementation.md. No runtime reads.

Core source and new backend/frontend tests are present. Finish focused checks,
new feature docs/iis-pool-monitoring.md and relevant agent-readers/security report,
then return COMPLETE owned stdout. Do not restart exploration or rewrite the design.
Codex checked the new closed model: positive ambiguity withholds both facts, root
disabled omission and outer host-only capture checks look appropriately bounded.
These observations are source review, not gate acceptance.

Resolve these concrete frontend findings BEFORE freezing:

1. host-iis-pools.ts time() only checks a loose regex plus Date.parse. Use existing
exported isoMicros(value, refuse) from api/host-clock.ts (already strict calendar,
1..6 fractional digits and aware offsets), instead of duplicating a calendar parser.
Date.parse normalizes some impossible calendar times and truncates microseconds.
poolsMatchSample() must compare exact microseconds at30_000_000n, not rounded JS
milliseconds. The live result.sampled_at vs telemetry.checked_at equality must be
exact too; currently a1us mismatch is accepted. Preserve offset-equivalent instants.
Add real parser/API regressions for Feb30/non-leap Feb29,24:00, overprecision,
30s+1us skew,1us sampled_at mismatch, valid exact30s and equivalent offsets. Show
actual results; do not claim a RED unless you ran it. All live/saved/hour consumers
must use the corrected common helper and fixed contextual errors.

2. verifyHostIisPools() maps raw telemetry.iis.files/windows arrays and dereferences
items without structural checks. Malformed arrays/null elements can throw TypeError
instead of its fixed refusal. Guard array/item shapes before collecting aliases;
no native body/exception string is returned. Test actual live and saved parser calls
with null/non-array alias carriers and a pool-versus-disk/file alias collision.
Do not rewrite the entire old Windows parser or relax valid old absent fields.

3. Backend IisPoolTelemetry currently rejects casefold-duplicate labels while the
frontend checks only exact strings. Labels are display text, NEVER selection or
authorization identity. Use one clearly documented consistent contract. Codex prefers
EXACT distinct display labels at Source/model/frontend, keeping ASCII native
selectors CASEFOLD distinct and resource aliases strictly unique. This removes an
unnecessary Unicode-fold business rule instead of adding a casefold dependency or
restricting friendly Unicode labels. The new unaccepted feature tests may be adjusted
to that explicit design decision; old disk/host tests must remain unchanged. Explain
the disposition and prove labels never affect native selection.

Run approved backend host-iis-pools slice and frontend test/lint/format:check/build,
formatting only your exact changed paths. Preserve earlier Data Store/source gates
and staged work; no full-product suite, package install, browser/server/fixture
launch, native connection, stage/commit, direct interpreter or denial workaround.
No further production edits after green author gates and the complete report. List
every changed existing test/helper/runner file and actual remaining acceptance.

If the task cannot finish in this bounded turn, return a complete partial progress
report BEFORE the cap, exact remaining actions and actual checks. Do not leave
another no-report cap exit. No source/progression question is needed.
