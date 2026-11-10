# Data Store validation: same-session correction and finish

Resume SAME session786bac44-25b6-4398-8294-41c952802e31, exact Opus5.5 High,
normal scoped writer profile. Initial implementation51304 ended at91 turns,
error_max_turns, NO final report. Work is saved; no gate success is assumed.
Finish this checkpoint; do not restart design or open a different task/session.
Claude authors ALL production/tests/runner/feature docs; Codex only reviews,
guides, independently verifies and maintains controller records. Human continuation
and the approved remaining-work source boundary cover this task; no new approval
gate. Preserve ALL older staged checkpoints and unrelated work.

Use the existing Phase B brief as the contract. Source findings below are from
current saved code, not claimed independent failing tests. Verify each finding,
give meaningful failing regression before correction where practical, then fix
at the narrowest responsible layer. If a finding is wrong, explain source evidence
in the final report. Do not weaken old protections/tests or change unrelated code.

## Concrete corrections

1. Target consent and immutable labels

Panel operation/target dropdown changes currently leave the old preview and checkbox
active. Changing operation/source/selector, changed options, or reading saved status
must abort/drop stale pending work, invalidate old preview and consent immediately;
no old-target apply after choosing a new target. Bind apply responses to the actual
preview identity/operation/source/selector/kind, not ID only. Include race regressions
through the real controller; review the JSX event wiring too.

Preview/status/history currently resolve labels and kind via CURRENT options, so
config renames/retypes can relabel prior consent/evidence. Capture bounded configured
display labels in the server preview and saved action, use the immutable DTO kind,
and render old records without current-option reinterpretation. Native names/URLs
remain private. Missing legacy labels must be explicitly unavailable/recorded alias,
never backfilled from today's config. Make a compatibility-safe additive migration
if needed; do not inspect any runtime DB to decide whether0011 was ever applied.
Use existing migration conventions, no speculative framework or dependency.

2. Exact browser request and evidence boundary

Current regex `.test` accepts a final newline (`$`) for aliases/action IDs/CSRF;
validRequest also permits JS coercion without string guards. Reject malformed values
before ANY session or action fetch, including the controller's saved-ID entry point.
Use a whole-match helper/type guards rather than duplicating lax regexes in JSX.

time() currently admits calendar normalization and loses microsecond ordering.
Reuse the repository's strict UTC/microsecond approach (cohort-history.ts utc or
baseline-boundary.ts instant) with exact whole input validation; small local helper
is fine, no wide refactor. Require consistent kind/operation/facts and actual state
invariants: admitted response needs HTTP200 and an observation within intent/settlement,
claim/expiry and absent fields must agree. Bound options, reject duplicate aliases,
operations/history IDs and invalid machine-to-permitted-Server associations. Preserve
strict known-shape parsing and useful unknowns; do not add mirror-only parser tests.

Error JSON detail currently flows through consoleResult to rendered error.message.
Use fixed safe messages for known codes and generic unknown/gateway failures; preserve
genuine401 and aborted/late401 semantics. Never render native/proxy arbitrary detail.

3. Hydration, history and usable defaults

load() returns early while busy. Changing saved URL during initial load can let open()
abort context hydration, leaving options/history null with no refresh. Coalesce/await
the in-flight context load or a similarly small fix, latest scope/URL wins, preserve
session isolation. Always provide a usable private-history refresh including an empty
history, and make a newly completed first action discoverable without page reload.
No hidden native POST/poll/retry. Default to an actually permitted operation/target;
distinguish no grant from no configured selector. Remove development acceptance
commentary from the main operator preview; keep native-acceptance limitations in the
feature docs and concrete scope/uncertainty in the UI. Do not claim native proof.

4. Selected native identity and contradictions

_windows_name currently accepts printable Unicode then casefolds, whereas configured
machine segments are ASCII. A foreign Unicode name can fold into an ASCII selector.
Apply a compatible strict ASCII segment identity policy before Windows case folding;
demonstrate a Unicode-fold collision is withheld. unavailableMachines is parsed only
for tile_cache, so recognized contradictions can be ignored under a different declared
kind. Handle cross-kind contradictory/unsupported carriers conservatively; no healthy
selected fact from a listed-and-unavailable identity. Preserve status-less tile cache,
spatiotemporal nodes/store/cluster separation, all five configured kinds and closed
vocabulary. Kind is declared, not a proof of native topology.

5. Actual observation and clock provenance

settle() currently sets observed_at to its DB settlement timestamp; a storage wait
thus invents a later response observation. Capture the actual admitted response instant
after the client returns, carry it with the private settlement, preserve it across SQL
waits. Preview's min(native.checked_at,now) silently rewrites observation on rewind;
refuse or record explicit uncertainty instead. Do not fabricate source times using
clamps. If a clock anomaly prevents safe ordering, retain an honest bounded unknown
without claiming the invalid timestamp is a new native observation. Test held storage
and wall/monotonic boundaries meaningfully.

6. Authority and claim lifetime across awaited storage

claim() confirms before several SQL awaits, without final current-authority guard
before CAS/commit; claim_mono is stamped after commit. Capture wall/mono claim witness
together and confirm current session/grants/config immediately before reservation and
commit. A post-commit failure still needs its private receipt for best-effort settlement.
record_intent() checks mono expiry before waiting for transaction/admission gate, not
after the wait/before commit. Recheck after blocking awaits/before irreversible state.
Do not weaken final send_fence or authority_current after response, extend a claim by
storage delay, or send native bytes under revoked authority. SQLite BEGINIMMEDIATE is
already provided by Database; do not fix a nonexistent migration lock defect.

7. Persisted facts and process controls

Store _validated binds validate_all/not_applicable but not kind/carrier. A corrupt
relational record can contain node_listed/clusterGREEN. Enforce operation AND kind
invariants on saved rows; spatiotemporal has no per-node role/status/health and other
kinds cannot acquire cluster/node facts. Test an actual saved corrupt record fails
closed without native contact, not only direct DTO validation.

Dispatch catches BaseException after intent and propagates only cancellation/auth,
swallowing KeyboardInterrupt/SystemExit as normal outcomes. Best-effort private audit
then rethrow process-control exceptions; ordinary operation failures keep honest
unknown settlement and no automatic retry.

8. Fixture and feature documentation truth

Graph/object JSON fixtures are representative conservative common-shape inputs,
not documented/verified native Graph/Object JSON. Correct misleading support docstrings,
projection test names and feature claims. For graph, a representative PRIMARY fixture
better matches Windows primary/standby semantics than claiming CLUSTER_MEMBER proof.
Preserve explicit Console role acceptance policy and all pending native/mounted
requirements. Finish exact configuration/routes/schema/retention/recovery/operator
documentation and RUN-DEV/example/security delta owned by Claude.

## Minimal additional manifest

All existing paths in claude-datastore-validation-phase-b.md and its Phase A manifest
remain authorized, including the new data_validation_* modules, API/migration/tests,
frontend data-validation API/controller/hook/panel/preview/status/labels/tests, exact
composition/config/client/catalog/schema/runner, RUN-DEV.md/.env.example placeholders
and feature docs/security append. The newly created files in this same task are part
of this manifest. Also task-necessary READ ONLY reference:

- frontend/src/api/cohort-history.ts
- frontend/src/api/baseline-boundary.ts
- frontend/src/api/session-read.ts
- frontend/src/api/log-debug.ts
- frontend/src/api/auth.ts
- frontend/src/features/inventory/InventoryPage.tsx
- backend/app/storage/database.py and existing supported migrations/conventions

You may author an additional narrowly named data-validation label migration and
update the feature's runner targets and synthetic tests for it if necessary.
Do not edit these controller files: completion-goal.md, continuation.md, roadmap.md,
implementation-status.md, data-store-validation-review.md, any claude-* brief.

No .runtime artifact reads/writes by shell; relay owns its output location. Never
read secrets, real environment/session/native/customer data, ignored/runtime/profile
files or backend/tests/test_config.py. No live/native/host/DB/registry contact,
browser/server/fixture launch, package installs, paid/reset/API fallback or bypasses.
Existing command/commit/process/artifact/source denials remain binding. Do not retry.

## Finish and report within this run

Focus on the corrections, meaningful regressions and completion; avoid reexploring
the entire repo. Run only approved fixed runner `python scripts/backend.py check
--slice data-validation` and frontend npm test/lint/format/build after source settles.
No full backend suite here. Do not run gates concurrently with editing or claim
independence. Existing test changes must be identified/explained; no arbitrary test
deletions/xfails/relaxed guards. Author code/tests/runner must be FROZEN before reporting.

Return a COMPLETE final stdout report before the turn cap: findings addressed or
rebutted with evidence, changed paths and migration policy, meaningful RED/GREEN
evidence, exact gate counts/timings/warnings, existing-test effects, no-native/privacy
proof, known limitations and explicit freeze for Codex independent review. If gates
remain incomplete say exactly why; do not spend the final turns on extra exploration
or test expansion. Do not commit or stage. Codex owns final independent acceptance.
