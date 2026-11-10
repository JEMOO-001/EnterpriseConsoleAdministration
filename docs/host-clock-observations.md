# Reported host clock observations

The full specification's infrastructure layer asks for machine clocks to be compared.
This increment adds one read-only observation per host read. It compares a configured
agent's **reported response stamp** with the Console's own UTC clock over one request.

It is **not** NTP and does not verify synchronization. It provides no drift rate,
stability or continuous monitoring, and it gives no health verdict, threshold,
token-error diagnosis or cause. It never sets a clock. Threshold evaluation belongs
to the later alerts/rules work.

## Why the existing `checked_at` was not used

`AgentReader` is a protocol, so a reader may return a cached or older result. The
Console cannot prove that `AgentTelemetry.checked_at` was read for this request. The
120-second freshness window even admits such staleness.

The design therefore binds a separate stamp to the request:
- The Console sends a fresh nonce.
- The agent echoes it with a clock reading taken after the reader returned.
- An unpredictable nonce cannot be answered before it was sent.
- Headers arrive before the complete body.

So the stamp was produced inside the Console's send/receive bracket, whatever the
reader cached. Only the agent's honesty in reading its own clock remains trusted, and
that is not verified. HTTP `Date` is never used.

## Protocol (optional, header-only)

| Step | Rule |
|---|---|
| Console request | One `X-Agent-Clock-Nonce`: `secrets.token_hex(16)`, 32 lowercase hex characters, new for every request. It is not a credential and is never stored, logged, projected or returned. If generation fails or returns anything else, **no** nonce is sent. There is no constant or weak fallback. |
| Agent check | Runs after the credential, browser-header, method and query checks, and before body handling and reader work. If present, the nonce must appear exactly once and match `^[0-9a-f]{32}$`. Otherwise the fixed 400 `invalid_request` is returned. If absent, behaviour is unchanged. |
| Agent stamp | Only on an eligible authenticated 200 response, when the response starts (after `reader.read()` returned). Adds `X-Agent-Clock-Nonce` (echo) and `X-Agent-Response-Time` in the fixed form `YYYY-MM-DDTHH:MM:SS.ffffffZ`. The nonce is held in a request-local variable of each ASGI call. Both reserved names are stripped case-insensitively from anything the inner application sets. A clock fault (exception, naive or non-time value) omits the pair; the telemetry response stays usable. |
| Console accept | Both headers absent: `not_reported_by_agent`. Otherwise each must appear exactly once (comma-joined values fail the fixed pattern), and the nonce must equal the sent one (constant-time comparison). The time must have the exact fixed form with a real calendar date and time. Anything else gives `clock_response_invalid`. Header faults never change native evidence. |

The JSON body and every native timestamp are unchanged.
- **Older agents** ignore the added request header, which gives `not_reported_by_agent`.
- **Older Consoles** send no nonce and receive the ordinary response.
- **Configuration:** none required; the stamp is negotiated by the presence of the nonce.

## Time axis and arithmetic

The Console takes readings at two points:

| Reading | When |
|---|---|
| `s` | Console UTC from the runtime clock, immediately before `http.send` |
| `r` | Console UTC immediately after the last body chunk, before parsing |
| monotonic readings | At the same two points |

Only the monotonic difference `e` is used; the monotonic origin is never stored. `A`
is the agent stamp.

```
lower_us = A − r        upper_us = A − s        (exact integer microseconds)
```

Width equals the wall bracket `r − s`. The arithmetic has no midpoint (delay symmetry
is unknown), no padding and no clock-step repair.

**Assumptions** (stated in the result, not proven):
1. Both clocks were stable during the exchange.
2. Reported times are taken at face value.
3. The agent stamped this response honestly.

Clock accuracy and resolution, gradual slew, small, hidden or compensating steps, steps
outside the bracket and agent steps during its processing are not detected. One
exchange shows nothing about drift or stability.

**Admission policy.** These checks decide whether a value is reported. They are not
evidence of timer resolution, accuracy or synchronization. Incoherence produces
`unknown`, never a widened interval.

| Check | Result |
|---|---|
| `e` negative, or `\|(r − s) − e\|` > 50 ms | `console_timing_incoherent` |
| `r − s` negative or > 60 s, or `e` > 60 s | `console_timing_incoherent` |
| Read time before `r`, or more than 60 s after it | `console_timing_incoherent` |
| A bound outside ±(2⁵³ − 1) µs | `reported_time_out_of_range` |
| Clock exception, non-UTC/naive wall time, non-finite or non-numeric monotonic value, missing bracket point | `console_capture_failed` |

## Closed contract (`HostMetricResult.clock`)

| Field | Values |
|---|---|
| `outcome` | `bounded`, `unknown` |
| `reason` | Unknown only: `no_validated_response`, `console_capture_failed`, `not_reported_by_agent`, `clock_response_invalid`, `console_timing_incoherent`, `reported_time_out_of_range` |
| `native_sample` | `accepted`, `outside_freshness_bounds`; absent only with `no_validated_response` |
| `agent_responded_at`, `console_sent_at`, `console_received_at` | Bounded only; fixed six-digit UTC text |
| `console_elapsed_us`, `difference_lower_us`, `difference_upper_us` | Bounded only; strict integers |
| `unit`, `reference`, `difference_semantics`, `interpretation` | Fixed: `microseconds`, `console_utc_clock`, `agent_response_stamp_minus_console_request_bracket`, and one fixed note |

**Unknown states.** They serialize only `outcome`, `reason` and `native_sample`, because
they carry no values. This keeps failure responses within their existing size bound.

**Validator.** Nothing is trusted. A bounded record must recompute **both** bound
positions exactly from its stored times, and its elapsed value must satisfy the policy.

**Reason meanings:**

| Reason | Meaning |
|---|---|
| `no_validated_response` | No strictly validated, internally consistent 200 telemetry response. Transport, auth, HTTP, size, encoding, schema, measurement, nested-time, setup and timeout failures never yield a recovered clock. |
| `console_capture_failed` | The Console could not create its nonce or read its own clocks for this exchange. No agent capability verdict is implied. |
| `not_reported_by_agent` | Valid response without either header. Older agents land here; the cause is not established. |
| `clock_response_invalid` | Partial, duplicate, malformed or unbound headers. |
| `console_timing_incoherent` | Admission policy refused the Console bracket. |
| `reported_time_out_of_range` | The bounds cannot be represented exactly. |

## Carrier invariants

`HostMetricResult` (`backend/app/monitoring/host_models.py`) is populated by assignment
and revalidates instances. Its carrier check runs at several points:
- When the runtime returns. The final `model_validate`, then the session/grant
  confirmation, then exposure. A contradiction becomes an internal error after
  authority, never an input error.
- When saving and when retention edits a record.
- When a stored record is reopened.

| Clock state | Required carrier |
|---|---|
| `no_validated_response` | No telemetry or `sampled_at`; `failure` set and not `SOURCES_DISABLED`; `setup_required`/`unavailable`; not complete |
| `accepted` | Telemetry present; `sampled_at` = telemetry `checked_at`; no failure (not `setup_required`), or `SOURCES_DISABLED` + `setup_required` |
| `outside_freshness_bounds` | No telemetry or `sampled_at`; `INVALID_RESPONSE`; `unavailable`; not complete |
| Every clock-bearing result | `complete` exactly when `availability` is `available` (the pairing the runtime produces); `available` + incomplete and `partial`/`unavailable` + complete are refused |
| `bounded` (additionally) | `console_received_at ≤ checked_at ≤ console_received_at + 60 s` |
| `null` | Earlier results and snapshots: not recorded and never backfilled |

**Native freshness.** It is checked after internal consistency and measurements. A
freshness-only failure keeps `INVALID_RESPONSE`, withholds native telemetry and
`sampled_at`, and sets `checked_at` to the read-completion time. A bound clock may
survive beside it. Authentication and native freshness remain as strict as before.

**Retention.** When retention omits a formerly present whole telemetry, it also clears
the clock to `null`. That clock's accepted-sample state described the omitted data. A
freshness-only clock never had telemetry and is kept. `oldest()` is unchanged: the
agent stamp is a measured value, not a retention axis.

**Selected hour.** Host captures project `clock` after the complete stored carrier has
been validated. The capture validator enforces only what it represents: sample state,
`sampled_at`, Windows presence, availability, the same availability/`source_complete`
pairing, and read time. It has no failure code, so it claims no failure-code check and
does not recompute completeness. Accepted captures without a Windows projection (IIS-only
or retention-trimmed) stay valid.

Database captures can never carry a clock. A snapshot refuses database metadata beside a
clock. An otherwise empty database snapshot has no such metadata, so the outer
`MetricCaptureHistory` rejects any non-null clock unless its kind is `host`. Legacy
database captures keep `clock = null`.

## Browser

`frontend/src/api/host-clock.ts` verifies the clock in three places: live results, the
latest saved result and selected-hour captures.
- It copies only allowlisted fields.
- It parses the fixed UTC text into exact `BigInt` microseconds, guarding calendar,
  leap-second, hour-24, year-0 and precision variants.
- It requires `lower === A − r` and `upper === A − s` exactly, with no width-only check
  and no tolerance.
- It applies the same policy limits, safe-integer limits and the represented carrier
  invariants, including the availability/completeness pairing. Database-kind captures
  carrying a clock are refused.

`HostClockResults` follows the host summary and renders even when native metrics are
withheld.
- **Values:** exact millisecond values (three decimals, so 1 µs reads `0.001 ms`, never
  zero).
- **Wording:** ahead, behind, or "includes zero", driven by the exact bounds.
- **Times:** the agent stamp (agent clock) and the two Console bracket times, each
  labelled separately.
- **Also shown:** monotonic elapsed time, the native sample state, a fixed sentence per
  unknown reason, and fixed notes on assumptions and limits.

Retained captures show one clock line per host capture. Nothing is computed across
captures or agents.

## Verification

All synthetic; no agent, host, Portal or SQL Server was contacted.

Author proof (Claude):
- Initial implementation: `python scripts/backend.py check --slice host-clock` 802
  passed; frontend 226.
- Codex review round 1 regressions. Each was added first and failed against the
  unchanged code ("DID NOT RAISE" / "Missing expected exception"):
  - The full carrier accepted `available` + incomplete and `partial`/`unavailable` +
    complete (3 cases).
  - The capture projection accepted the same three pairings.
  - An outer database history accepted a clock-bearing empty-metadata snapshot (2
    cases: no validated response and freshness-withheld).
  - The browser carrier and capture checks accepted the same pairings.
- After the fixes, `python scripts/backend.py check --slice host-clock` via the lean-ctx
  CLI: Ruff lint and 12-file formatting clear; **811 passed** in 84.44 s, with the one
  existing Starlette TestClient/httpx deprecation warning. The slice runs the new tests
  with the agent, host, handle, network, latency, collector, metric-history, IIS-log,
  log-center and monitoring API regressions.
- Frontend: 227 tests (10 new), oxlint, Prettier check and production build pass.
- The held-read sign-out/grant test now releases the stream and cancels/awaits the
  pending request (bounded) in `finally` on every exit.

Independent proof (Codex), on the frozen round 1 source and tests:
- Backend `host-clock` fixed synthetic runner through the lean-ctx CLI (owned 71349):
  terminal exit 0. Result: 811 passed in 86.03 s, with the one existing Starlette
  TestClient/httpx deprecation warning. Ruff lint and 12-file formatting are clear. No
  live host, Portal or SQL Server connection occurred.
- Frontend: 227 tests passed in 664.686 ms. Lint shows zero warnings, and Prettier,
  TypeScript and the production build pass (main 486.57 kB, history 95.86 kB).
- All source and tests stayed frozen during and after both independent gates, and no
  existing test file changed.
- Codex reviewed the complete Phase B and round 1 source, tests and docs and accepted
  the source/test corrections.

Full consolidated backend/product verification has **not** run for this increment. It
remains a final full-product handoff task; this bounded checkpoint does not complete the
roadmap.

Pending:
- Real agent and deployment-host acceptance. This covers actual agent and Console clock
  behaviour on the deployment OS and clock sources, and the header path through any
  proxy; no physical clock, OS clock source or proxy was verified.
- Mounted browser, keyboard and responsive proof. The UI fixture supplies no clock
  headers, so fixture views show the comparison as not reported.
- The stated assumptions remain unverified: stable clocks during the exchange, reported
  times taken at face value, and an honest agent stamp. The 50 ms / 60 s / 60 s limits
  are admission policies, not accuracy evidence.
