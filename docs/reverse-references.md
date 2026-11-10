# Private item-ID reverse references ("Where is this item used?")

Status 2026-10-22: implemented locally by Claude, with Codex retention and
documentation corrections after Claude reached its ordinary session limit.
Review rounds 1 and 2 passed local gates. Independent source review confirmed
the architecture and found two misleading UI messages; Claude corrected these
and the initial status retry before reaching its limit. Final correction gates
pass locally; independent delta closure is pending. This is a bounded first capability
and does not complete the step-8 content work.

Codex ordinary-usage fallback also adds explicit refresh of one already-indexed
app or map. This new delta is locally checked as recorded below and awaits the
same post-reset independent review; it is not an automatic whole-index rescan.

## What it does

The Dependencies page gets a lazy **Where is this item used?** section for the
selected item. Each signed-in operator builds a private, durable, reusable index
of the item IDs that common app and map configurations reference. It is not a
per-target scan. A lookup then re-reads each historical candidate through the
operator's live session before reporting anything as current.

1. **Start my index** creates an empty run. This is a storage-only action with
   no Portal request.
2. **Index next page** runs one explicit batch:
   - one fixed Portal search page, sorted by creation time ascending, of at most
     50 configuration items;
   - for each candidate not already stored in this run, a read of its current
     metadata and configuration;
   - re-extraction with the unchanged `ReferenceExtractor`.

   Only item IDs, closed type and state codes, Portal created/modified integers,
   times and counts are saved.
3. **Find where this item is used** first reads the selected item's current
   metadata. It then re-reads up to 10 indexed candidate sources, including
   their metadata and configuration, and classifies each one as:

   | State | Meaning |
   |---|---|
   | `confirmed_now` | The current configuration contains a recognized item-ID reference to the item. Up to 3 freshly extracted paths are shown. |
   | `not_observed_now` | Fully parsed, and no reference is found now. This is a past candidate. It does not prove the item is unused or safe to delete. |
   | `unknown_now` | The configuration is unreadable or unsupported, or the extractor hit a limit. |

   Sources that are not visible now, or that were not read within the time
   budget, are withheld entirely. The page shows only a fixed **withheld**
   indicator and, after a timeout, a **partial** indicator. Hidden IDs, titles,
   paths and organization totals are never disclosed. The fixed page size and
   availability of another page can reveal how many candidates from the
   operator's own historical index page were withheld.

Mounting the section reads saved status only: `GET /api/references/index` is
storage-only, makes no Portal request and does not count as session activity.
Every batch and every lookup needs an explicit click. Nothing continues
automatically, and nothing is resent.

### Refresh an edited app or map

Use **Refresh this app or map in my index** when inspecting a parsed app/map,
or the refresh button on a shown reverse-lookup candidate. The item must already
belong to this operator's current index. This explicit action reads its current
metadata and configuration again, even if its reported modified time is unchanged.
It replaces that one source's saved item-ID references only after the recognized
configuration is fully parsed without extraction limits. It never changes Portal
content, sharing or the index's search cursor.

Unreadable, hidden, unsupported, limited or timed-out configurations leave the
saved references unchanged. A replacement that would exceed the edge cap is also
refused without changing progress.

Refusals made before any write, so the browser shows them as a known refusal
rather than **Outcome unknown**:

| Code | Cause |
|---|---|
| 409 `REFERENCE_SOURCE_NOT_INDEXED` | The source is not in the current index. |
| 409 `REFERENCE_SOURCE_NOT_VISIBLE` | The source's current metadata is not visible now. |
| 409 `REFERENCE_SOURCE_INCOMPLETE` | The current configuration is unreadable, unsupported or limited. |

Other failures still show as an unknown outcome: a 504 timeout, a session end,
other Portal failures, and storage or lost responses. Either way, controls stay
locked until a saved-status read succeeds, and nothing is repeated
automatically. A finished search walk stays finished; refresh
does not discover unseen items. Browse/index those separately. Old lookup results
are withdrawn immediately, and another lookup needs an explicit click.

## Routes

| Route | Protection | Notes |
|---|---|---|
| `GET /api/references/index` | Signed in; not activity | Saved status only. |
| `POST /api/references/index/start` | CSRF/origin; body exactly `{}` | Storage only. |
| `POST /api/references/index/batch` | CSRF/origin; `{run_id, revision}`, strict | Traced as `references.index_batch`. |
| `POST /api/references/index/refresh` | CSRF/origin; `{run_id, revision, source_id}`, strict | Traced as `references.refresh`; an already-indexed source only. |
| `POST /api/references/index/rebuild` | CSRF/origin; `{run_id, revision, confirm: true}` | |
| `POST /api/references/index/delete` | CSRF/origin; `{run_id, revision, confirm: true}` | |
| `GET /api/references/{item_id}?start=` | Signed in | Traced as `references.lookup`; `start` must be a multiple of 10. |

The browser never supplies identity, cursor or counts.

## Bounds

| Bound | Limit |
|---|---|
| Batch | 1 search plus at most 50 source reads, each an item GET and a data GET (at most 101 native GETs); one 20-second budget; no retry |
| Lookup | 1 target GET plus at most 10 source reads (at most 21 native GETs); 20 seconds |
| Known-source refresh | At most 1 metadata and 1 configuration GET; one 20-second observation budget including traversal-slot wait and source-provenance read; initial admission and drained commit are separate |
| Retained indexes | 16 across all operators |
| Per index | 20,000 sources; 100,000 unique ID edges; 200 edges per source (the extractor cap) |
| Retention | An index with no saved write (start, batch, refresh or rebuild) for longer than the operation-record retention window is pruned with its rows, across retained Portals |

When a cap is reached, nothing from that batch is stored, the run becomes
`blocked`, and the next action is Rebuild or Delete. A source is never marked
parsed after its edges were dropped.

Batches and lookups share the factory-owned, process-wide traversal gate and
request gate. Multiple backend processes keep the existing per-process gate
limitation.

- **Batch deadline.** One 20-second budget covers waiting for the traversal
  slot, the search, the private stored-source read and every source read. If the
  budget ends before a verified page is read, the batch returns 504 and the index
  is unchanged.
- **Lookup deadline.** One 20-second budget covers waiting for the traversal
  slot, the target read, the private candidate read and every source re-read. It
  returns 504 if the item and its candidates were not both read.
- **While waiting for admission,** no native request starts.
- **Commit is outside the budget.** The atomic commit or rollback drains
  separately and can take longer than 20 seconds.

## Cursor and coverage semantics

The search query uses only fixed syntax: exact quoted `CONFIG_TYPES` and
`created:[C TO 4102444800000]`, sorted by `created` ascending.

- **Cursor.** The run keeps `(C, O)`: a created millisecond and the number of
  same-millisecond results already passed. The cursor advances only after a
  whole page is processed.
- **Partial pages.** If the time budget ends inside a page, the completed sources
  are committed while the cursor is held. The next batch skips sources already
  stored in the run, so progress is not lost. `page_partial` can also result from
  transient source timeouts or connection failures before the overall budget
  expires; it does not assert that any nonzero number of sources was saved.
- **Transient failures.** A Portal client `TIMEOUT` or `CONNECTION` failure on
  either the metadata read or the configuration read leaves that source
  unstored, so the held page retries it on the next explicit batch.
  - Other failures are stored as `unreadable`: ArcGIS error bodies, HTTP or
    response-limit failures, and metadata that is no longer visible.
  - A source whose Portal reads keep timing out keeps the page held; there is no
    automatic retry or skip.
- **Type mismatches.**
  - A search result whose reported type is not an exact configuration type is
    skipped and not counted.
  - If search reported a configuration type but the current metadata reports
    another type, the source is stored as `unsupported` (type code `other`) and
    counted.
- **Extractor bound.** The extractor never returns more than 200 references,
  including from a single wide object. Withheld references set typed `limited`
  evidence. Such a source is stored as `limited`, and at lookup it is
  `unknown_now` unless the target is found.
- **Invalid pages.** Each raw candidate's created value is validated privately.
  The batch is refused with HTTP 502 and no cursor change if any of these
  occur:
  - a missing, non-integer, out-of-range or decreasing created value;
  - a created value before C;
  - a duplicate ID within the page;
  - an unexpected page shape;
  - a `nextStart` that does not move forward.
- **Native totals.** The native total, which can cap at 10,000 and changes per
  range, is ignored. No eligible, remaining or omitted count is shown.
- **Tie limit.** A same-millisecond bucket that would need `start` beyond the
  native 10,000-result window blocks the run as `tie_limit`.
- **Equal-time ordering.** Whenever a page relied on a same-millisecond offset,
  `tie_uncertain` is recorded and shown.
- **States.** A run is `walking`, `walk_finished` or `blocked`. It is never shown
  as a complete organization index. **Continue** after a finished walk checks
  only for newly created items.
- **Items that can be missed.** Hidden, unindexed, late, migrated, edited or
  equal-time items can be missed. Edited sources are not re-indexed automatically;
  explicit refresh updates one known source only.

## Authority, privacy and recovery

- **Ownership.** Rows are keyed by canonical Portal and the exact verified
  `Actor` key, which is case-sensitive: `Alice` and `alice` have separate
  indexes. Another operator's run ID behaves exactly like a stale one (409).
- **What is never persisted:** tokens, session references, titles, owners,
  configuration paths or keys, bodies, URLs, URL digests or search text. The
  synthetic privacy test scans every stored row plus the raw database and WAL
  bytes.
- **Write ordering.** Every write takes the `references` admission gate first.
  This uses `FOR UPDATE` on PostgreSQL; on SQLite, `BEGIN IMMEDIATE` already
  serializes writes. Capacity, compare-and-swap, rebuild, delete and retention
  therefore cannot interleave across requests or processes.
- **Missing gate row.** If the migrated gate row is absent, every write is
  refused with 503 `REFERENCE_INDEX_STORAGE` before any change. Retention skips
  its deletion and the worker's other retention hooks continue. PostgreSQL is
  optional; SQLite serializes writes regardless.
- **Retention scope.** Capacity is global, so expiration also removes old indexes
  from previously configured Portals under the same admission gate. This prevents
  old configuration from permanently occupying the 16 slots. The age is measured
  from the last saved write: start, batch, a successful refresh or rebuild. Status
  and lookup reads do not extend retention, and fresh indexes are preserved. This only
  deletes local saved observations; it makes no Portal request.
- **Session checks.** The session lease is confirmed after the gate lock, before
  any write, and again as the last statement before commit. A failure rolls the
  whole unit back. A final response confirmation follows trace and storage
  waits.
- **Lost responses.** Cancellation or sign-out can still race the commit itself.
  In that case the progress belongs to the same verified operator and the
  response is withheld. The UI then shows **Outcome unknown** and **Check
  status**, and never resends. A stale revision returns 409
  `REFERENCE_INDEX_CHANGED`.
- **Clock rewind.** Progress is refused with 409 `REFERENCE_INDEX_CLOCK_CHANGED`.
- **Restart.** No credential is persisted. After a restart the operator must sign
  in again before the index can continue.
- **Visibility.** A target that is not visible now returns the safe 404 with no
  index counts.
- **Browser scope.** A plain controller holds the browser state, with no query
  cache. It is scoped to one verified account context and one item, following
  the Data Store validation controller pattern.
  - Account change, sign-out, expiry and item change dispose the controller
    before paint. Disposal aborts pending work and withholds its evidence.
  - An aborted request never reaches session handling, so a late 401 or success
    for the old account is never dispatched to a replacement account.
  - An initial saved-status failure offers an explicit **Check status** retry,
    with storage-only loading and error wording. There is no automatic polling.
- **Change failures.** After any change failure:
  - an HTTP 403, 409 or 422 is shown as a known refusal;
  - anything else is shown as **Outcome unknown**, because the server may have
    committed the change.

  In both cases every control stays locked until a fresh status read succeeds.
  A failed status read keeps the controls locked, and nothing is resent.
- **Lookup evidence.** Lookup results are bound to the run and revision current
  when the lookup was requested. Any status change withdraws them, and a pending
  lookup is aborted. A new lookup or page always needs an explicit click.
  - **Lookup withheld.** If the report names another run, or another revision of
    the same run, it is withheld and shown as **Lookup withheld**. Controls stay
    locked until **Check status** returns a fresh storage-only status. Nothing is
    read again automatically.
- **Start and rebuild answers.** These must describe an actual fresh run:
  - revision 0 and walking;
  - no blocked, finished or tie state;
  - zero pages, sources and references;
  - an update time equal to its start time;
  - for a rebuild, a new run ID.

  A nonempty or older index is refused.
- **Refresh answers.** The result must echo the selected source and return the
  same run at exactly the next revision, with unchanged search state, cursor-page
  count, tie flag, start/finish times and source-count total. Per-state counts and
  the reference count may change. A known refusal keeps its reason and requires
  explicit **Check status** before another change. An unverified or lost response
  uses **Outcome unknown / Check status** recovery and never repeats automatically.
- **Response parsing.** The browser parser accepts only exact aware UTC
  timestamps, a coherent run timeline and the fixed server limits (50, 20,000
  and 100,000).

## Proof (2026-10-22, author run, before review round 1)

- **Backend.** Command: `python scripts/backend.py format --slice reverse-references`,
  then `check --slice reverse-references`. Result: Ruff clean, 19 files
  formatted, 357 tests passed in about 62 s. The slice covers new domain,
  storage and API tests, plus existing content, access, auth, storage,
  shielding, trace, job and UI-fixture tests.
- **Existing-test changes.** The only edits to existing tests are the two
  head-revision gate-list assertions, which now include `references`.
- **Frontend.** `npm test` passed 287 tests. `npm run lint` (exit 0),
  `format:check` and `build` passed. The Dependencies route now uses the
  incumbent lazy route pattern: the main bundle is 495.20 kB with no size
  warning, `DependenciesPage` is 5.84 kB and `ReverseReferences` is 13.64 kB.
- **Not run.** No mounted, browser, native 11.4 or PostgreSQL execution proof.

**Review round 1** corrections were file-only edits. Codex then formatted them
and ran the approved gates on that frozen tree. As reported by Codex: 363 backend
tests and 298 frontend tests passed; lint, format, types and build were clear;
the main bundle was 495.15 kB and the lazy reverse chunk 16.88 kB. The figures
above predate round 1.

**Review round 2:** Codex independently passed 299 frontend tests in
1050.4738 ms plus lint, formatting, types and build. The main bundle was
495.15 kB and the lazy reverse chunk 17.16 kB, with no warning. These file-only
edits add same-run revision binding and fresh-run response coherence; the
unchanged backend keeps round-1 proof.

**Independent source review:** a new Opus 5.5 High session read the full scoped
source/tests/docs without commands or edits. Ownership, privacy, bounds,
session/CAS/cursor and browser recovery architecture held up. Its two blocking
findings were misleading partial-page and empty-withheld copy. Initial-status
retry and retention semantics/capacity were also selected for correction.

**Final correction local proof:** Claude corrected the UI messages and retry
before its ordinary limit; authorized Codex fallback corrected global retention,
added an isolated regression and updated this documentation. Final gates and
independent delta closure are not claimed by the earlier figures. Codex ran the
approved reverse-reference slice: **364 backend tests in 65.10 s**, Ruff and
19-file formatting clear; **299 frontend tests in 1125.8752 ms**, lint, formatting,
types and build clear. Main495.15 kB, lazy reverse18.24 kB, no bundle warning.
The final source delta awaits independent review after Claude's reported
2026-10-22 11:10 Africa/Cairo reset (08:10 UTC). No native or mounted proof.

**Known-source refresh (Codex ordinary fallback):** the subsequent frozen tree
passes **370 backend tests in 63.06 s** through the fixed reverse-reference
runner (Ruff and 20-file formatting clear), and **303 frontend tests in
946.4647 ms**, lint, formatting, types and build. Main495.15 kB,
DependenciesPage5.92 kB, lazy reverse20.03 kB, no bundle warning. These figures
supersede the earlier local totals; independent review of this additional delta
is also queued. Proof includes changed references with an unchanged native
modified time, incomplete extraction preservation, exact owner/stale/CSRF/input
refusals before native reads, edge-count/CAS/lease rollback, shared-slot deadline,
strict source/run response matching and explicit browser recovery without replay.
- **Session-cache edits reverted.** The round-1 rework removes the two
  session-cache families and reverts their test-list additions, so
  `session-cache.ts` and its test match the original.
- **New and changed tests in round 1** (covered by Codex's gates above):
  - Backend: the extractor wide-object bound and its exact boundary; an
    occupied traversal gate under small deadlines (no native or private read,
    no commit); lookup deadline partial results; the missing gate row; transient
    configuration-read retry.
  - Frontend: a new `tests/reverse-references-controller.test.ts`, and a
    rewritten `tests/reverse-references.test.ts` covering strict times, the
    fixed limits, fresh and deleted answers, and a late 401 or success after
    abort.

## Not implemented (roadmap)

- URL, service, hash, root or layer matching and impact. Layers added by URL
  without an item ID are not found.
- `relatedItems` and registered relationships; `dependent_to`/`dependent_upon`.
- A collector or organization-wide index.
- Transitive reverse lookup.
- Automatic or whole-index re-indexing of edited sources. Only explicit refresh
  of one already-indexed app/map is implemented.
- Delete-safety checks.
- Full step-8 validation and the sharing matrix.
- Native 11.4 acceptance of `sortField=created`, the type `OR` query and ranges.
- Mounted UI acceptance.
