# Batch and refresh own-deadline guards

Claude authored this bounded correction on 2026-10-24, in the same author session
(Opus 5.5 High, signed-in first-party Claude Code). It applies the deadline guard
already used and independently closed in `reverse_lookup.py` to the two older
reverse-reference observation paths.

Claude used file tools only and ran nothing: no tests, formatter, build or check.

## Problem

Both observation paths treated any bare `TimeoutError` as their own 20-second
budget expiring, even when that budget had not expired.

- **`ReverseIndexer._observe`** in `backend/app/dependencies/reverse_index.py`:
  - Before a verified search page, it invented a 504 time-budget refusal.
  - After page selection, it returned `BatchProgress` with the sources observed so
    far. `advance` could then commit them as a successful `page_partial` with the
    cursor held.
- **`ReverseSourceRefresher.refresh`** in
  `backend/app/dependencies/reverse_refresh.py`: it turned an unrelated
  `TimeoutError` into a false "refresh time budget ended" 504. Nothing was
  written, but the reason was untrue.

## Correction

Each path now keeps its `asyncio.timeout(...)` object as `deadline` and checks
`deadline.expired()` before treating a bare `TimeoutError` as its own budget.
This is the same pattern as `ReverseLookup.lookup`.

- **When the path's own deadline has expired,** behavior is unchanged:
  - Batch before page selection: the safe 504 `TIMEOUT`, with the index unchanged.
  - Batch after page selection: a committed `page_partial` with the cursor held.
  - Refresh: the safe 504, and nothing is replaced.
- **Any other `TimeoutError`** is re-raised. It goes through the existing safe
  handling for unexpected failures (a fixed-text trace and the generic 500
  handler). No progress is committed and no source is replaced.

Unchanged:
- `httpx` timeouts. These are already converted to a `SharingError` `TIMEOUT`, so
  transient sources stay unstored and the page is held for retry.
- Owner, run, revision and lease checks, including the in-transaction and
  final-response checks.
- The atomic batch commit and the atomic `replace_source`.
- Retention and the gate-row checks.
- No automatic replay.
- Native destinations and methods, schema and UI.

**Status codes.** The genuine-budget responses and the defined route contracts
stay the same. The one deliberate change is for an unrelated `TimeoutError`:
- **Before:** it was reported as a false own-budget 504 or a committed
  `page_partial` 200.
- **Now:** it takes the existing unexpected-error path, which returns the generic
  500.

That distinction is the purpose of this correction. No new API error code or
enumeration was introduced.

Classifying a budget timeout separately from a network timeout in traces is a
separately recorded follow-up. It is not part of this patch.

## Tests first, then production

The tests in `backend/tests/test_reverse_references_api.py` were written before
the production change. They use the real ASGI app, `SessionStore`, migrated
isolated SQLite and the synthetic `IndexPortal`. No real native exploit was
executed.

- **`test_batch_and_refresh_do_not_relabel_an_unrelated_timeout_as_their_deadline`**,
  with cases `batch-search`, `refresh-metadata` and `refresh-data`:
  - a synthetic bare `TimeoutError` must propagate;
  - the saved run must be unchanged;
  - the sentinel text must not be stored.
- **`test_batch_never_commits_observed_sources_after_an_unrelated_timeout`**:
  - an `asyncio.Event` wrapper around the real `ContentService.source` signals
    once `MAPS[0]` has been fully observed, and the failing data read then raises;
  - no run, cursor, source or edge change may be committed.
- **`test_genuine_batch_and_refresh_deadlines_keep_their_timeout_response`**,
  with cases `batch-before-page-selection` and `refresh-metadata`:
  - each case must return 504 `TIMEOUT`;
  - only the one blocked native read may be made;
  - the saved run must be unchanged.

**Fixture correction.** Codex's review found that the first version of the
genuine-deadline test shortened `BATCH_SECONDS` before building its initial full
index. That setup could itself time out and leave `MAPS[0]` unindexed. The
corrected test now:
1. builds and asserts the complete index under normal budgets: finished,
   `walk_finished`, 4 parsed sources, 4 edges, revision 1;
2. only then shortens the deadline of the operation under test.

**Actual red run** (Codex, approved fixed reverse runner, owned5600, TERMINAL1):
- 3 failed and 53 passed in 11.21 s, with the code as it was before this
  correction.
- The three failures were `batch-search`, `refresh-metadata` and `refresh-data`.
  Each failed with "DID NOT RAISE `TimeoutError`", because the unexpected failure
  was swallowed.
- The runner stopped at its existing `maxfail=3`. The post-observation no-commit
  case and the genuine-deadline cases were not executed in that run, so they have
  no red proof on the old code.
- Codex's fixed format changed no file.

## Verification status

Claude ran nothing for this correction. The results below are Codex's.

- **Review:** Codex reviewed the complete production, test and doc deltas, and
  every old assertion. The approved fixed format changed no file.
- **Final reverse check** (approved fixed runner, owned17883, TERMINAL0):
  - 418 passed in 72.56 s; Ruff and 23-file formatting clear.
  - All six new cases pass, including:
    - the post-observation case: no commit, an unchanged run, and zero source and
      edge rows;
    - the genuine-504 cases with no follow-on read.
  - The existing real-partial, transient `httpx` timeout and lookup tests pass.
- **Red-run history:** the actual red run (owned5600) and its `maxfail=3` limit
  stand as recorded above. The later cases have no red proof on the old code.
- **Not repeated, unchanged:**
  - The frontend source did not change. Its earlier results are retained: 318
    tests in 1744.8339 ms, quality and build clear, main bundle 496.64 kB and
    reverse chunk 25.63 kB.
  - The 271 content and 162 directory results are also unchanged and were not
    repeated.
- **Pending:** the same-reviewer (f19) independent closure of this new delta.
- **Not claimed:** no native, mounted, full-product or consolidated acceptance.
