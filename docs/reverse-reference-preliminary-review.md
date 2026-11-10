# Reverse-reference preliminary source review — not acceptance

Codex inspected the arriving backend delta while Claude author owned34427 was
active. These notes are provisional: re-read final source/report before requesting
same-session rework; the author may correct them during tests. No Codex product
edits, competing writer or acceptance claim.

1. Existing ReferenceExtractor cap needs a near-boundary multi-key counterexample. In the
   current extract/inspect walk, len(references)>=200 is checked only when popping
   the next stack node. Correction: a single flat dictionary cannot contain201
   distinct recognized ITEM_KEYS (the set is fixed/small). Instead, when earlier
   objects leave the list near200, one more object's multiple recognized keys can
   overrun it by a small amount inside the same for-loop. A reference set shared by the new
   index must respect its advertised bound even for wide objects. Test the public
   extractor seam with multiple recognized keys near200 and typed limited evidence,
   and correct at the responsible parser layer without weakening normal behavior.
   This predates the new typed extraction seam but is now directly relevant.
2. Current ReverseIndexer._observe and ReverseLookup.lookup acquire the shared
   traversal gate before their20s timeout. A stalled/occupied gate is therefore
   outside that bound. Lookup also reads candidates outside its timeout context.
   Confirm/document exact admission/storage/observation timing; preferably bound
   cancellable traversal admission and native observation together, preserving
   non-replay/atomic storage drain. Test no native request while admission stalls.
3. lock_references currently selects the gate row without checking it exists.
   SQLite BEGIN IMMEDIATE still serializes, but on the optional PostgreSQL path
   a missing gate row would silently remove the claimed shared lock. Fail closed
   before writes when the required admission row is absent; test that state using
   isolated storage, not a live database. Do not make PostgreSQL a prerequisite.

Other review follow-ups for the final report: new-source type-mismatch coverage,
transient metadata versus data-read handling, current run/revision binding during
lookup/rebuild, scope wording in the existing forward-report footer beside the
new reverse panel, unchanged test expectations, and honest unknown/clock/privacy
outcomes. Do not turn these follow-ups into speculative defects or scope expansion.

Arriving frontend observations (again re-read final source, not a frozen finding):
- ReverseReferences currently warns when lookup.run_id differs from status.run_id
  but still renders ReverseMatchList. A mismatch should withhold the list and need
  a new explicit lookup; selection/context/run drift must not show stale evidence.
- useReverseIndex.check clears the unknown latch before status.refetch succeeds,
  while busy omits status.isFetching. Continue could use the old revision during
  reconciliation. Keep uncertainty until fresh verified status, disable unsafe
  controls meanwhile, and never automatically replay a lost-response batch.
- Removing an active lookup query while its enabled condition is still start!==null
  may recreate/refetch it after an index change. Explicit lookup intent should bind
  target/context/run/revision and be cleared on index/context/selection changes.
  Prove this at the actual QueryClient/controller boundary, not a string assertion.
- The new time() guard uses Date.parse alone, accepting normalized impossible dates
  and naive timestamps. Reuse a suitable strict existing calendar/aware UTC helper
  or a small explicit parser, and enforce fixed declared caps in status projection
  rather than accepting arbitrary zero/different limits. Check temporal coherence.
