# Host-clock observations: controller review

Status2026-10-21: **accepted locally with independent bounded verification**.
This is not acceptance of the whole Console or real agent deployment.

## Authorship and scope

The human approved the remaining-work source boundary. Claude Opus5.5 High is
the sole implementation/test/runner/feature-doc author. Codex scoped the task,
challenged the design, reviewed complete production and test changes, requested
corrections in the same session and owns independent verification/controller records.

Claude sessionc808c4be-e50e-4bd4-a981-49472928f918:
- Read-only13391 and42162 terminal exit0, readOnlyViolation false.
- Phase B16261 terminal exit0. Artifacts
  `.runtime/claude-host-clock-implementation-20261021-c/`.
- Round1 owned2121 terminal exit0. Artifacts
  `.runtime/claude-host-clock-rework-20261021-d/`.

Both design and implementation used actual claude-opus-5-5 through the signed-in
first-party profile, requested high, apiKeySource none. Native Windows tool
restrictions are not OS isolation. No protected/config/runtime/customer/browser
source was included in the manifest. No live host, Portal or SQL Server was contacted.

## Design review

Codex rejected an unbound cached AgentTelemetry.checked_at as a request-fresh clock
point, unsupported16ms padding, clock-step repair and width-only browser checks.
The accepted method uses a fresh nonce-bound response header, a complete-body
Console UTC request bracket and exact integer microsecond interval positions.
50ms UTC/monotonic disagreement and60s bracket/post-receipt caps are admission
policies only. Stable clocks, reported precision/accuracy, hidden steps/slew and
agent honesty remain unverified. No NTP, drift, health or causal conclusion.

Reviewed responsibilities: request-local ASGI nonce/order/reserved-header stripping;
fault isolation; final authority; exact derived and carrier contracts; mutable
instance revalidation; native freshness-only withholding; retention and selected-
hour projection; precise tiny-value display and neutral unknown copy.

## Test and diff review

Codex read both new backend test files and the complete new frontend test file,
all production deltas/new modules, runner and feature documentation. No existing
test files changed in Phase B. The compact unknown serializer preserves the
existing failure-response size assertion; no previous assertion was weakened.

Round1 author proof reproduced8 backend cases and one browser test failing before
fixes. Codex accepted the minimal availability/completeness pair guards, outer
database-history kind guard and bounded held-request finally release/cancel/wait.
See `claude-host-clock-review-round-1.md`. No existing test files changed.
Legitimate partial/unavailable accepted native evidence, IIS-only captures,
SOURCES_DISABLED setup and legacy clock=None must remain supported.

## Verification and pending acceptance

Phase B author proof:802 focused backend tests/85.79s, Ruff/12-file format;
226 frontend tests, lint/format/types/build. One existing Starlette TestClient/httpx
deprecation warning. Rework author proof:811 backend/84.44s,227 frontend plus gates.
Codex independent frontend PASSED:227 tests/664.686ms, zero-warning lint,
Prettier and TypeScript/build; main486.57kB, history95.86kB.
Independent fixed backend slice71349 TERMINALexit0:811 passed in86.03s, one
existing warning, Ruff/12-file format clear. All affected source/tests stayed
frozen during/after both independent gates. Feature-doc-only closeout65236 is
TERMINALexit0 in the same Claude session. Codex reviewed its two-doc proof/pending-
acceptance delta and accepted it; no source/test/runner change or gate rerun.
All37 reviewed clock/controller paths are saved/staged, preserving prior staged
work. Post-stage cached whitespace, tracked-unstaged and untracked checks are clear.
Git commit remains restricted; no commit was attempted.
No consolidated full-product verification was run for this increment.

Real native/agent clock behavior, proxy header path, mounted browser/keyboard/
responsive acceptance and full final-product verification remain pending. A missing
nonce/header or source configuration is unknown evidence, not product completion.
The broader roadmap6/7 remains partial and8–13 unfinished.
