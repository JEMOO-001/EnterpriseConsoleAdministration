# Explicit refresh of a known configuration source

Current2026-10-22: implemented and locally verified by human-authorized Codex
ordinary fallback while Claude was actually limited until11:10Africa/Cairo
(08:10UTC). Independent final-delta closure is queued, not accepted. Core
reverse-reference architecture had a separate independent review before this
increment. No alternative model/account, paid credits or competing writer.

## Bounded behavior and review

The explicit refresh replaces the saved references of one already-indexed app/map
after rereading its current metadata and configuration. It does not depend on a
changed modified timestamp, discover unseen sources, move the search cursor or
mutate Portal content/sharing. The source must already belong to this exact
verified actor's current run/revision. A missing/stale/foreign source is refused
before native reads.

ReverseSourceRefresher owns one20s observation budget including the shared
traversal-slot wait and private creation-provenance read. ContentService.source
then makes at most one metadata and one configuration GET through the existing
current-session/fixed-origin/body/TLS/observer/request gate. Its typed extraction
must be fully parsed and untruncated; otherwise no saved references are replaced.
Initial run admission and the drained local commit are separate from that budget.

ReverseIndexOwner.replace_source serializes with the existing admission gate,
rechecks owner/run/revision and stored creation provenance, enforces distinct
<=200source targets and the100kedge bound, then atomically replaces edges and
updates source-state/reference counts. Source-count total, creation cursor,
completed pages, tie flag, walk state and finish time remain unchanged. Session
checks bracket the write and immediately precede commit; existing transaction
draining handles cancellation. Caps, stale revisions, missing gate and failed
checks preserve saved progress. No raw metadata/configuration/path/URL is stored.

The POST is CSRF/origin-protected and traced as references.refresh. It accepts
only run_id/revision/source_id, returns the selected source ID plus the new run,
and receives final lease confirmation after trace/storage waits. The browser
verifies exact source, same run at revision+1, unchanged walk/timing/source-total
basis and fixed bounds. It withdraws old lookup evidence, serializes changes,
aborts disposed account/item scope, and requires storage-only status after an
unverified response. Nothing is resent or looked up automatically.

UI uses existing controls in the lazy reverse section: a refresh button for a
selected root whose recognized configuration was parsed, and buttons on shown
reverse candidates. The backend independently verifies eligibility; no frontend
type list pretends to grant authority. Unknown/hidden and delete-safety warnings
remain. No new packages, settings, CSS tokens or cache family.

## B3 correction (2026-10-23, author file-only, verification pending)

The independent reviewer found that deterministic refusals were reported as
**Outcome unknown**: the not-indexed 404 and the incomplete 502. The browser
treats only 403, 409 and 422 as known refusals.

These refusals are now `OperationsError` 409, each with its existing safe reason:
- `REFERENCE_SOURCE_NOT_INDEXED` from `indexed_created`;
- `REFERENCE_SOURCE_INCOMPLETE` after projection;
- a new `REFERENCE_SOURCE_NOT_VISIBLE` for a `NOT_VISIBLE` metadata read inside
  the observation phase, before `replace_source` can run.

These stay conservative, so the browser still shows an unknown outcome:
- 504 timeout;
- other Portal errors, including invalid responses;
- session end (401);
- failures from later storage or commit.

The frontend list of known refusals is unchanged.

Test changes:
- **Changed expectations:** the incomplete-refresh test now expects 409, and the
  stale/unknown/foreign test now expects 409 (with its code) for the unindexed
  source. Their unchanged-index and zero-Portal-read assertions are kept.
- **Added:**
  - a hidden-source refresh test: 409, a single metadata GET, index unchanged;
  - `replace_source` in the missing-gate refusals;
  - a controller test for a refresh `ConsoleReadError` 409: known refusal with
    its reason, one call, controls locked until an explicit saved-status read.

Trace classification follow-up: `classify_operation` now records the existing,
fixed-text classes below instead of `CONSOLE_INTERNAL`.

| Refusal | Trace class |
|---|---|
| `REFERENCE_SOURCE_NOT_INDEXED` | `SOURCE_UNVERIFIED` |
| `REFERENCE_SOURCE_INCOMPLETE` | `SOURCE_UNVERIFIED` |
| `REFERENCE_SOURCE_NOT_VISIBLE` | `NOT_VISIBLE` |

- `VALIDATION` is not used: its fixed summary says no Portal request was sent,
  which is false for the incomplete and hidden cases.
- Native step classification, the generic `SharingError` timeout, 401 and
  late-storage uncertainty, and the frontend contract are unchanged.
- The real refresh route tests now also read the recorded trace rows:
  - an incomplete refresh is `SOURCE_UNVERIFIED` with its fixed summary, 2
    Portal steps and 0 failed;
  - a hidden source is `NOT_VISIBLE` with 1 failed metadata step and no source ID
    in the summary;
  - an unindexed source is `SOURCE_UNVERIFIED` with 0 steps.

These checks are pending; no command was run for this correction. The figures
below predate it.

## Local verification

Final fixed reverse-references runner owned50888 TERMINAL0:
**370backend/63.06s**, Ruff/20-file formatting clear. Frontend:
**303tests/946.4647ms**, lint/format/types/build clear; main495.15kB,
DependenciesPage5.92kB/reverse20.03kB, no bundle warning. Prior owned30587
370/66.73s preceded the final shared-slot regression extension.

Meaningful tests exercise actual ASGI/SessionStore/HTTPMock/isolated SQLite:
edited references with unchanged native modified time; unknown and limited
configurations preserve the original run; stale/foreign/not-indexed/invalid/CSRF
refusals make no native request; counter transitions, replaced candidate edges,
CAS replay, cap refusal and revoked-commit rollback; occupied traversal admission
times out without a native read. Client tests bind source/run/revision and exact
request/CSRF shape, reject invalid sources before fetch, withdraw old lookup
evidence and keep uncertain outcomes locked until explicit status reconciliation.

Existing substantive assertions were retained; the shared-slot test now also
checks the new refresher. No source-reading/static-copy tests or added test
framework. Existing core boundary/fixture regressions are included in the slice.

Full source/diff and tests were manually reviewed by Codex; this is not independent
review of Codex's own increment. Queued post-reset Claude review uses
claude-reverse-reference-final-delta-review.md. No native11.4, mounted browser,
optional PostgreSQL concurrency or consolidated full-product acceptance claimed.
Whole-index automatic rescan, URL/layer/registered/transitive/global coverage,
full validation/matrix and later roadmap capabilities remain unfinished.
