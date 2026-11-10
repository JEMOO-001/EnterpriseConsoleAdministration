# IIS application pool state and recycle counts

Optional, disabled-by-default agent evidence for specification 3.3 layer 2 (Gateway,
"IIS App Pool: Status / Recycles"). It reports two fixed native counters for explicitly
configured local pool names. It is **not** natively accepted on a target host yet; every
native call in the repository's tests goes to a synthetic PDH peer.

Primary sources and caveats: [IIS pool design notes](iis-pool-design-notes.md).

## Composition and configuration

```python
from app.agent import IisPoolReader, IisPoolSource, LocalAgentReader

reader = LocalAgentReader(
    windows=...,  # optional, unchanged
    iis=...,      # optional W3C file reader, unchanged and independent
    iis_pools=IisPoolReader((
        IisPoolSource("resource-0a000001", "Portal gateway", "ArcGISWebAdaptorAppPool"),
    )),
)
```

`IisPoolSource(resource_id, label, pool)`:

| Field | Bound | Exported |
|---|---|---|
| `resource_id` | `resource-[0-9a-f]{8,32}`, unique per reader; never a Windows disk/network/latency or IIS file alias (enforced by `AgentTelemetry` itself) | yes |
| `label` | 1–64 characters, printable (Python `str.isprintable`), no leading/trailing whitespace, **exactly** distinct per reader | yes, as written |
| `pool` | 1–64 ASCII characters from `A–Z a–z 0–9 space . _ -`, no leading/trailing space, not `_Total` (any case), **casefold** distinct per reader | never |

At most eight pools. Errors are fixed messages that never echo configured text. The pool
name stays agent-local (`repr=False`); no pool name, counter path, native status or
exception text is exported.

Labels are operator-chosen display text. They are captured with saved evidence and shown
as written; they are not a privacy control, and operators must not put secrets in them. A
label equal to the pool name is allowed. Labels are compared exactly, so case variants
such as `Gateway` and `GATEWAY` are distinct labels. Labels never take part in native
selection, authorization or identity: the driver receives only the configured selectors,
in order. Selectors are casefold-distinct so that two configured entries cannot name the
same instance.

Without `iis_pools`, nothing new is read and the `iis_pools` key is omitted, so the wire
keeps its earlier shape and key order (`checked_at`, `windows`, `iis`). Upgrade the Console
before enabling the reader. A pool-only agent (no Windows or IIS reader) is supported.

## Native read contract

`NativeIisPoolDriver` loads `pdh.dll` lazily from System32 on Windows x64 only, after the
shared `PDH_RAW_COUNTER` x64 layout check (`app.agent.native_pdh`, shared with disk
latency). Constructing a reader does not sample. Each read opens one local query
(NULL data source), adds fixed English paths with `PdhAddEnglishCounterW`, collects once,
reads raw values and closes the query in `finally` whenever a query was opened:

```text
\APP_POOL_WAS(<pool>)\Current Application Pool State
\APP_POOL_WAS(<pool>#1)\Current Application Pool State
\APP_POOL_WAS(<pool>)\Total Application Pool Recycles
\APP_POOL_WAS(<pool>#1)\Total Application Pool Recycles
```

That is at most 32 counters. There is no enumeration, wildcard, remote machine, generic
counter, operator-supplied index, shell, WMI, AppCmd, registry or pool action.

The `#1` paths are bounded duplicate probes built by the backend. A literal name without
`#` selects the first same-named instance, which by itself does not prove uniqueness.

Rules for each counter:

- **Admitted value:** the function returns `ERROR_SUCCESS`, the raw `CStatus` is
  `PDH_CSTATUS_VALID_DATA` or `PDH_CSTATUS_NEW_DATA`, the counter type is exactly
  `PERF_COUNTER_RAWCOUNT` (`0x00010000`), the value is a strict unsigned 32-bit
  `FirstValue`, **and** that counter's `#1` probe returned `ERROR_SUCCESS` with raw
  `CStatus` `PDH_CSTATUS_NO_INSTANCE` (`0x800007D1`) in the same collection.
- **Duplicate:** a probe with a usable `CStatus` on **either** counter means a second
  instance was reported. Both facts are withheld (`iis_pool_instance_ambiguous`).
- **Unverified:** any other probe result (function error, add failure, other status,
  `PDH_NO_DATA`) never proves absence. That counter only is withheld
  (`iis_pool_ambiguity_unverified`).
- **Not reported:** a primary `NO_INSTANCE` gives `iis_pool_not_reported`. Existence or
  state is not inferred from it.
- **Other primary failures:** other `CStatus` values, including access denied, function
  errors and add failures, give the generic `source_unavailable`.
- **Wrong type:** a different counter type (including `PERF_COUNTER_LARGE_RAWCOUNT`) is
  `iis_pool_counter_unsupported` and is never converted.

A successful multi-counter collection can still contain missing instances, so every raw
`CStatus` is inspected. The two counters fail independently. No automatic fallback to an
assumed first-instance association exists.

Native `TimeStamp` (local `FILETIME`) is never read into the output. No rate, delta,
lifetime, reset time, uptime, health, HTTP availability or cause is derived.

### State mapping (Console policy, target acceptance pending)

| Code | State |
|---:|---|
| 1 | `uninitialized` |
| 2 | `initialized` |
| 3 | `running` |
| 4 | `disabling` |
| 5 | `disabled` |
| 6 | `shutdown_pending` |
| 7 | `delete_pending` |

The mapping is corroborated by IBM's IIS agent reference and the current `windows_exporter`
source, not by a Microsoft normative table. Any other code is `unknown` with
`iis_pool_state_unrecognized`. The separate WMI `GetState` 0–4 mapping is never used.

## Evidence model

`AgentTelemetry.iis_pools: IisPoolTelemetry | None` (root key, separate from W3C `iis`):

- **`IisPoolTelemetry`:**
  - `checked_at` labels the containing agent read. It is not an exact or atomic native time.
  - `pools` holds 1–8 entries with unique aliases and exactly distinct labels.
  - `scope="agent_host_local_app_pool_was_counters"`.
- **`IisPoolMeasurement`:**
  - `resource_id`, `label`, plus two closed observations: `state` and `recycles`.
  - Fixed method metadata: `count_semantics="native_point_observation"` and
    `selection_semantics="configured_named_counters_with_duplicate_probe"`. The metadata
    names the method only; each observation and its single fixed issue record what was
    established.
  - Completeness is derived (complete/partial/unavailable).
  - The measurement has no issues of its own.
  - An ambiguous reason appears on both observations or on neither.
- **Each observation:** either complete with a value and no issue, or unavailable with
  exactly one allowed reason. The recycle observation never carries
  `iis_pool_state_unrecognized`.
- **Recycle values:** strict integers 0..2³²−1, with no bool, float or string accepted.
  Zero is an observed zero.

Absence or null is unreported. It never means a stopped pool, zero recycles or a disabled
reader.

When pools are present, `AgentTelemetry` requires their aliases to be disjoint from every
reported alias:

- Windows disk aliases;
- network aliases;
- disk-latency aliases;
- IIS file aliases.

The check uses a small shared predicate, `pool_aliases_disjoint`, and runs at the model
boundary. Agent output, the live Console parse and every retained JSON reopen are therefore
protected alike, before any projection can drop the contradicting carrier. A configured
collision makes the agent return its fixed `telemetry_unavailable` 503. Pre-pool payloads
are unaffected.

Selected-hour captures enforce what they still represent: pool aliases must differ from the
projected network and disk-latency aliases. Withheld disk and file identities are never
exposed just to check this.

## Console handling

`HostMetricRuntime` keeps its current/final grant, session and configuration checks, the
ten-second deadline and the 1 MiB body limit unchanged.

Body handling:

- `_parse` verifies fixed issue messages on the report, on every pool and on both
  observations.
- The pool report time joins the existing freshness check (120 s age, 30 s ahead) and
  the 30 s nested-skew check.
- Alias collisions fail strict parsing at the shared model boundary, so the runtime has no
  duplicate rule.
- One fixed interpretation note is added only beside reported pools.

Availability:

- Each pool is one evidence state.
- A pool-only result is usable and stays `partial` under the existing rule. If every
  pool is unavailable, the result is `unavailable`.
- Other completeness rules are unchanged.

`HostMetricResult` (live and retained) requires that pool evidence:

- appears only when `sampled_at == telemetry.checked_at`;
- stays within 30 s of that sample.

Retention and history:

- Retention omits an expired pool report on its own.
- Pool report time counts toward a row's oldest evidence.
- Pre-feature rows reopen with no pools and are not backfilled.
- Selected-hour captures project `iis_pools` as captured, including the labels. It is
  never recomputed from configuration. The field is omitted when unreported.
- Database captures are refused at the outer kind (even with no metadata or clock).
- Pool evidence is refused on no-validated-response or freshness-rejected clock
  carriers, and on captures without a sample or outside 30 s of it.

A configured label or mapping is not a verified Web Adaptor or application dependency.
Synchronous PDH calls cannot be interrupted. The agent's single read gate bounds worker
count, not native call duration.

## Frontend

`api/host-iis-pools.ts` parses all three host flows (live `hostApi.metrics`, saved latest
`readSavedMetrics`, selected-hour `metricCaptureHistory`) before rendering:

- **Allowlist:** only allowlisted fields are copied; issue messages are checked against
  their fixed codes.
- **Closed states:** completeness is recomputed, the two-sided ambiguity rule is applied,
  and recycles must be strict integers.
- **Labels:** the label bounds mirror Python `isprintable`, and labels must be exactly
  distinct.
- **Timing:** times use the shared strict `isoMicros` calendar parser. Pool/sample skew
  and the live `sampled_at` equality are compared in exact microseconds, and
  offset-equivalent instants are equal.
- **Alias carriers:** carriers are shape-guarded, so malformed arrays get the fixed
  refusal, never a `TypeError`.

Selected-hour database captures carrying pools are refused.

Selected-hour captures also refuse pool aliases equal to projected network or disk-latency
aliases.

`IisPoolResults` is a semantic table, lazily loaded beside any host result, and renders with
or without Windows evidence. Each row shows:

- the configured label inside `<bdi>`, so mixed-direction text stays isolated;
- the reported state;
- the recycle total;
- a plain evidence label: *Both values reported*, *Some values unknown* or *Values not
  verified*.

Unknown cells show short fixed reasons, such as *pool not reported by the host* or *more
than one pool matched this name*. Neither raw enum words, native text nor method metadata
is shown.

A short visible sentence says that pool state does not prove the web application works
and that unknown values were not verified. A keyboard-accessible "How to read application
pool values" `<details>` disclosure explains:

- that state is not a responding application;
- that totals can reset;
- that unknown means not verified.

`IisPoolCaptureList` (also with `<bdi>`) and the same guide serve selected-hour captures. A
pool-only capture is not shown as empty.

On HostPage, the complete fixed interpretation list now sits under a "Scope and limits"
disclosure; every note is preserved. Evidence, failures, messages and per-cell reasons
remain visible. The detailed native contract and acceptance list live in this document,
not in product text.

## Verification

Author gates (synthetic peers only, no native or live call):

```text
python scripts/backend.py check --slice host-iis-pools
cd frontend && npm test && npm run lint && npm run format:check && npm run build
```

Review round 1 author gates:

- **Before the fix:** the new namespace regressions failed as expected (3 failed under
  `--maxfail=3`).
- **After the fix:** the backend slice passed 1034; frontend tests passed 273 with
  lint, `format:check` and types/build clean.
- **Bundle:** the main chunk is 499.23 kB, with no chunk warning.

Independent local acceptance (Codex, frozen final source/test tree, after its review of
the changed production, test, runner and documentation files, including the literal
counter-name test correction):

- **Backend:** the `host-iis-pools` slice passed 1034 in 98.47 s, with Ruff and 15-file
  formatting clear. One existing Starlette TestClient/httpx deprecation warning remains,
  and no dependency change was requested.
- **Frontend:** 273 tests passed in 827.415 ms; `oxlint` reported 0 issues, and
  `format:check`, types and the Vite build were clear.
- **Bundle:** the main chunk is 499.23 kB, with lazy chunks `IisPoolResults` at 1.65 kB
  and `IisPoolCaptures` at 1.18 kB, and no chunk warning.

This acceptance covers synthetic native peers and local checks only. It is not native,
deployment, whole-monitoring or roadmap completion.

## Remaining acceptance

Native target acceptance is pending:

- counter types on the target IIS;
- `#1` probe behaviour for a known-unique pool, which must return `ERROR_SUCCESS` with
  `NO_INSTANCE` and must not fail when added or alias instance #0;
- observed state codes for running and stopped pools;
- instance-name fidelity (case, spaces, dots, truncation);
- the non-admin agent account's access;
- recycle-count behaviour across WAS restarts;
- PDH call duration with WAS stopped.

The positive-duplicate path is synthetic only, because IIS configuration prevents
duplicate names. Mounted keyboard, responsive and Back/Forward acceptance is also
pending, as is full-product acceptance.
