# Codex review: host-clock carrier consistency and bounded test cleanup

Resume SAME Claude session c808c4be-e50e-4bd4-a981-49472928f918,
exact claude-opus-5-5, effort high. Phase B16261 is terminal exit0.
The remaining-work source boundary is explicitly approved. Claude implements all
production/tests/runner/feature docs; Codex only guides, reviews and independently
verifies. No stage/commit. Preserve all older staged changes.

Read the Phase B brief and this delta. All load-bearing exclusions and real gate
commands from docs/claude-host-clock-phase-b-review.md persist. Do not read real
env, credentials, runtime/customer/browser data or protected test_config.py.
No live host/Portal/SQL connections, browser/server/fixture startup, deployment,
host changes, external notifications, nested agents/CLIs, paid API/credit/reset/
model fallback, direct .venv tests or denied command workaround. Use installed
lean-ctx CLI for shell commands. Native Windows tools are not OS isolation.

Codex reviewed every new test and production delta, plus feature docs. No existing
test files changed; keep their assertions intact. Author802/226 passing gates are
recorded, but independent proof is pending. Resolve the following before freezing.

## 1. Accepted-carrier availability/completeness contradictions

Candidate confirmed by source inspection, not yet executable regression proof:
HostMetricResult.clock_carrier accepted branch permits available + complete=False,
and partial/unavailable + complete=True. Runtime139-199 never generates these:
available is paired with complete=True, all other availability states with False.
MetricCaptureSnapshot and frontend checkClockCarrier have the same gap for fields
they actually represent. Such malformed stored/projected clock-bearing evidence
could pass the newly advertised carrier guard and show contradictory status.

First add focused regression cases against current code and record actual failure,
or disprove this with concrete source/execution evidence. Then apply the minimal
clock-bearing invariant in full backend carrier, represented capture and browser
verification. Do not recompute source completeness or invent failure fields for a
capture. Preserve legitimate IIS-only accepted captures with windows=None, accepted
partial/unavailable evidence, SOURCES_DISABLED + setup_required + not complete,
and legacy clock=None behavior. Strengthen existing new clock tests rather than
adding a generic schema/framework or unrelated validation changes.

## 2. Outer database capture kind

MetricCaptureSnapshot rejects database metadata beside a clock, but an otherwise
empty database snapshot can omit all database metadata. MetricCaptureHistory.kind
currently has no validator, so that outer database history can carry a non-null host
clock despite the stated contract; frontend explicitly rejects it by kind.

First demonstrate with a regression constructing an outer database history containing
a valid clock snapshot with empty database metadata (including an unknown/no-response
state if useful), or explain why another existing boundary already rejects it.
If reproduced, enforce the host-only clock rule where the actual kind is known,
with minimal changes. Keep legacy database clock=None valid. Preserve stored-source
validation and projected guards; no new route/schema marker/migration needed.

## 3. Held-read test cleanup

test_session_or_grant_ending_in_flight_exposes_no_clock uses bounded waits but has
no finally cleanup after creating the pending request. If arrival/auth assertions
fail, the stream remains held until deadline/loop teardown. Put release and bounded
cancel/await cleanup in finally so every exit releases resources. Preserve the
real in-process route, signout/grant operation and 401/403/no-clock assertions.

## Documentation and gates

Update docs/host-clock-observations.md and the appended Security-Checks entry for
the actual stronger carrier rules and regression proof. Keep pending real agent/
proxy/native/mounted acceptance honest. Do not edit controller continuation,
completion-goal, roadmap, implementation-status, briefs or review records.

Run scoped format as needed, then through lean-ctx:
python scripts/backend.py check --slice host-clock
Frontend: npm test; npm run lint; npm run format:check; npm run build.
No full backend run. All inputs synthetic, storage isolated. Report initial failing
regression evidence, the precise fixes/alternatives, exact changed paths (especially
any existing-test edits), final counts/durations/warnings and remaining limits.
After gates freeze affected code/tests and report ready for Codex independent checks.
