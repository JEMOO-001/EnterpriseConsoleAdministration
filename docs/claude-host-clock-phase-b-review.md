# Codex decision and Phase B: fresh reported clock observations

Resume Claude sessionc808c4be-e50e-4bd4-a981-49472928f918, exact Opus5.5 High.
Both read-only phases are terminal exit0 with readOnlyViolation false. The human
approved the remaining-work source boundary; no new source/progression question
is needed. Implement the revised design now, subject to the safeguards below.
Claude writes all code, tests, runner and feature docs. Codex guides/reviews only.

## Accepted design

- Optional nonce-negotiated fresh response clock headers on the existing fixed
  authenticated telemetry GET. The legacy JSON body and native sample timestamps
  remain unchanged. Current in-repo older agents ignore this added request header;
  old Consoles send no nonce and receive their ordinary response unchanged.
- One fresh32-lowercase-hex request nonce, validated/bound exactly, never projected,
  persisted or logged. No fallback to an unbound cached checked_at or HTTP Date.
- Exact integer microsecond difference bounds from the reported response point and
  full-body Console UTC bracket. No midpoint, padding or clock-step repair.
-50ms maximum UTC/monotonic disagreement,60s bracket/elapsed cap and60s post-receipt
  carrier-read cap are accepted as explicit admission policies only. They establish
  neither clock resolution/accuracy nor stability; concealed/compensating/small
  steps, gradual slew and remote honesty remain unverified. No raw monotonic origin.
- Separate native consistency/freshness admission. Native freshness-only failure
  remains INVALID_RESPONSE with native telemetry/sampled_at withheld; strictly
  validated clock evidence may survive only that narrow failure. Other invalid,
  error, oversized or unvalidated responses cannot yield recovered values.
- Current/final authority, fixed origin/TLS/no-cookie/no-redirect policy, bounds,
  deadline/read gate, source identity and private retention stay unchanged.
- Per-host live/saved/hour projection, no new route, dependency, worker, scheduler
  or migration. Cross-agent arithmetic and threshold evaluation are later already-
  authorized roadmap work, not new human approval gates.

## Required implementation refinements

1. Per-request nonce context must be initialized before the earliest reject path,
   local to each ASGI call, never a middleware instance field shared by requests.
   Preserve authentication/origin/cookie/method/query/body rejection order and
   bounds. Reject duplicate, malformed, uppercase, comma-joined and oversized
   nonce inputs after authority and before reader work. Test concurrent reads and
   the busy response without cross-request nonce/stamp leakage.
2. Strip BOTH reserved response names (x-agent-clock-nonce AND
   x-agent-response-time), case-insensitively; stripping only x-agent-clock-*
   misses the timestamp name. Stamp only an authenticated eligible200 response.
   No stamp on rejects/busy/response-limit paths; preserve no-store headers.
3. Clock callback failures or invalid/naive agent times must leave the valid
   telemetry response usable, omitting the clock pair safely. Local nonce/timing
   capture failures must likewise produce a fixed unknown clock state without
   discarding otherwise valid metrics or inventing an agent capability verdict.
   Extend the closed reason set if necessary; explain the exact meanings. Never
   fall back to a constant/weak nonce or echo raw errors/headers.
4. HostMetricResult is currently mutable and populated after construction. A new
   model validator alone will NOT validate later assignments/model_copy. Ensure
   final carrier validation really runs on live return, save, retention and
   reopen, with nested-instance revalidation where needed. Freshness, output
   failure/state and receive/read timestamps must agree. Revalidate after waits
   and retain final session/source confirmation before exposure.
5. Retention must clear a clock when it actively omits the formerly present whole
   telemetry, without blindly deleting a legitimate freshness-only clock whose
   native telemetry was already absent. The narrower capture DTO lacks the full
   telemetry and failure fields: validate the complete stored carrier BEFORE
   projection; enforce the invariants that the projection actually represents.
   Do not claim exact failure-code validation on a projection without that field.
   If a minimal typed carrier marker is necessary, justify it and keep raw native
   data private. Database rows cannot contain host-clock observations.
6. Browser checks must validate both exact bound positions against the canonical
   timestamps, policy, safe-integer limits and represented carrier invariants.
   No width-only check or arbitrary tolerance. Guard invalid UTC/calendar formats,
   shifted/narrowed/swapped bounds, fabricated elapsed values and contradictory
   snapshots. Legacy absent clock stays None/null and is never backfilled.
7. Display tiny positive/negative values without turning them into zero or showing
   a rounded interval that visibly includes zero beside an unexplained "excludes
   zero" label. Choose consistent exact/conservative formatting and zero inclusion
   wording; test both signs, true zero and boundary rounding. Reported numeric
   precision is not clock accuracy. Avoid health/drift/token/root-cause claims.

## Source and organization

Use the original minimal manifest plus the revised Phase A paths. The following
relevant additions are approved within the existing human boundary: read-only
log_center.py, source/test callers needed for its IIS regression, test_agent_app.py
and relevant synthetic agent-boundary tests. A small dedicated agent clock-protocol
module/test is allowed if it keeps header policy and arithmetic responsibilities
cohesive. No unrelated refactor or cleanup. Keep typed domain transformations
separate from transport and small React components; no catch-all helper/framework.

Append the actual scoped execution proof/pending acceptance to Security-Checks.md,
update DESIGN.md for the actual small UI, and the feature/setup/capture docs named
in your design. Do NOT edit controller records: completion-goal, continuation,
roadmap, implementation-status, controller briefs or review records. Preserve all
older staged work. Do not stage or commit.

## Verification and closing report

All native peers, clocks, randomness, transports and storage must be synthetic/
isolated in tests. Exercise the actual ASGI agent -> Console route, legacy/no-nonce
flow, cached reader with fresh stamp, clock-fault isolation, reserved-header spoofing,
duplicates/binding, nonfinite/backward/incoherent clocks, narrow freshness-only
survival and all unrelated failure paths, current/final sign-out/grant checks,
strict derived/carrier rules, saved expiry/omission and selected-hour projections.
Keep waits bounded with cleanup and don't weaken or skip previous assertions.

Add one bounded host-clock slice with all affected source formatting and relevant
existing host/agent/handle/history/collector/IIS regressions. Use the exact command
`python scripts/backend.py check --slice host-clock`; run scoped format if needed.
Then frontend npm test, npm run lint, npm run format:check, npm run build.
Route commands through lean-ctx even without MCP, for example:

```powershell
& 'C:/Users/RTX/AppData/Roaming/npm/node_modules/lean-ctx-bin/bin/lean-ctx.exe' -c 'python scripts/backend.py check --slice host-clock'
```

No direct .venv/test/Ruff or inline-Node workaround, full backend run, installation,
real env/credential/profile/runtime/browser/protected-file reads, host/Portal/SQL
connections, deployment, security/settings/service changes, server/browser start,
external notifications, nested agents/CLIs or API/reset/credit/model fallback.
Never read test_config.py; approved fixed runner execution is distinct from source
inspection. Real native and mounted acceptance stay pending.

Return exact changed paths, every existing-test edit/reason, actual gates and
durations/warnings, limits and direct answers to the refinements. Explain any
disagreement. Codex will inspect every diff and independently verify stable source;
your passing gates are author proof, not independent acceptance.
