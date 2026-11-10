# Codex challenge: strengthen the clock design before Phase B

Resume sessionc808c4be-e50e-4bd4-a981-49472928f918, exact Opus5.5 High, READ-ONLY.
Phase A owned13391 is terminal exit0 with readOnlyViolation false. The human's
remaining-work source authorization remains in force. No implementation yet;
respond with the revised concrete design and evidence, not the entire earlier plan.
No shell, edits, live sampling, nested agents or runtime-artifact reads.

The existing permission, full-body receive point, outward interval rather than
midpoint, separate native freshness, private retention and one-host scope are good
directions. Keep them. These assumptions need correction or a supported alternative.

## 1. Fresh point versus a cached telemetry timestamp

The AgentReader protocol can return an older/cached result. The in-repo default
LocalAgentReader is fresh per call, but the wire contract doesn't prove that to
the Console. A conditional old-checked_at interval is not enough to establish a
fresh clock observation when investigating clock mismatch.

Your statement that an explicit contract adds nothing overlooks response binding.
Compare a minimal optional fresh-response contract, for example a bounded nonce
echo plus an agent response UTC stamp generated after the reader returns, carried
in fixed response headers so the legacy body remains unchanged. This is a proposed
alternative, not mandated implementation code. Explain the smallest viable option
and any stronger evidence for your original choice. Do not use HTTP Date as if it
were necessarily the agent's own fresh clock.

Requirements if a fresh-response contract is chosen:
- Bind it to this authenticated fixed GET, validate exactly one bounded nonce and
  exactly one timestamp, refuse duplicates/mismatch, and never fall back silently
  to an unbound old telemetry timestamp. No credential or browser/session nonce.
- Do not retain or project the transient request nonce or raw headers. The new
  point timestamp must remain distinct from AgentTelemetry.checked_at/native times.
- Preserve old-agent/default-read behavior. Choose and justify explicit opt-in
  versus additive negotiation; avoid breaking ordinary existing host reads or old
  Consoles. An absent capability is unreported/unknown, never a fabricated value.
- A clock-specific fault must not turn otherwise valid native values into false
  source faults. Existing authentication and native freshness must remain strict.
- The original source manifest's agent app/http_boundary/models/reader context is
  approved for a narrowly justified protocol change at Phase B. Name new paths.

## 2. No unsupported granularity guarantee or clock-step repair

Reject a fixed16ms padding presented as a bound on clock precision/accuracy. The
actual runtime/clock source and its accuracy are unverified. Monotonic and wall
time disagreement does not prove a single step of known shape, and padding by
their endpoint difference cannot establish bounds on hidden or compensating steps.

Design conservative arithmetic on the **reported times**, with explicit stable-
clock/current-response assumptions. Unknown clock accuracy must stay unverified.
Observed timing incoherence should be unknown rather than a supposedly repaired
bounded observation. If a small consistency tolerance is needed, justify it as
an admission policy, not evidence of actual timer granularity or synchronization.
Keep monotonic origin private; only elapsed duration has meaning.

Primary references checked by Codex (no need for new external browsing in Phase A):
- https://docs.python.org/3/library/time.html#time.monotonic : monotonic differences
  only; unaffected by system-clock updates; absolute reference origin undefined.
- https://www.rfc-editor.org/rfc/rfc5905 section8: its offset/delay protocol uses
  four timestamps. This feature is not NTP and cannot certify synchronization.

## 3. Close every derived and carrier invariant

The frontend proposal checks interval width within2ms only. Equal width does not
refuse both bounds shifted by an arbitrary amount. Check both bound positions
against the recorded timestamp contract, not just width. Choose an exact or
clearly conservative timestamp/rounding representation browsers can validate.
Do not add a loose tolerance that admits a falsely narrowed interval.

Backend retained validation must also constrain/recompute any allowance according
to actual encoded inputs and policy; it cannot be an arbitrary trusted field.
Address the clock's relationship to HostMetricResult (read time, native freshness,
failure/availability, source/sample identity), and selected-hour projection. An
internally coherent clock object in a contradictory carrier must be withheld.
Legacy missing data remains readable and unbackfilled.

## 4. Scope decisions and commands

- Keep native freshness-only failure as INVALID_RESPONSE and withhold native
  telemetry/sampled_at. A narrow separately labeled clock observation may survive
  only after its own strict response contract, valid body/internal measurements,
  current/final authority and precisely identified native-time failure. It must
  not recover evidence from arbitrary invalid/error/oversized bodies.
- Keep receipt after full body and keep the existing fixed destinations, TLS,
  no-cookie/redirect policy, byte/read/deadline bounds. A deadline limits waiting,
  not forced remote/native execution time.
- Single-host observations now; no cross-agent arithmetic or simultaneous/stable
  history assertion. Threshold evaluation belongs to the later ALREADY AUTHORIZED
  alerts/rules checkpoint, not a new human approval gate.
- Read of backend/app/monitoring/log_center.py is APPROVED. Codex inspected its
  read caller at163 and narrow IIS projection. Preserve its behavior; no edit is
  expected. Relevant synthetic regression source inside the approved tree may be
  named if needed; protected test_config.py remains excluded.
- Correct gate command is `python scripts/backend.py check --slice host-clock`.
  The installed lean-ctx CLI is available when MCP is not exposed, but Phase A
  still has no shell. Code/test/runner/feature docs remain Claude's responsibility.

Return the chosen protocol, closed states, exact arithmetic/precision policy,
compatibility and UI/capture flow, touched paths and meaningful synthetic tests.
Answer each challenge and explain any evidence-based disagreement. Codex will
review before Phase B. No per-step/source-transfer question is needed inside the
human-approved boundary. Never access excluded credentials/environment/runtime/
browser/profile data or bypass recorded tool denials.
