# Known reverse-index state refusals in traces — Codex fallback

Implementer CODEX2026-10-23 while Claude is actually limited until22:10UTC/01:10Cairo.
Independent B3 source closure identified a nonblocking older defect: stale/foreign,
already-existing/full, blocked, clock-rewind and refresh-cap refusals fell through
to CONSOLE_INTERNAL and told the operator to inspect a server fault. These are
known saved-index admission refusals, not evidence of a Console failure.

Bounded change: explicitly map REFERENCE_INDEX_CHANGED, REFERENCE_INDEX_EXISTS,
REFERENCE_INDEX_CAPACITY, REFERENCE_INDEX_BLOCKED, REFERENCE_INDEX_CLOCK_CHANGED
and REFERENCE_REFRESH_LIMIT to existing SOURCE_UNVERIFIED. This class asserts no
zero-native-request fact (VALIDATION would be false for a late clock/cap refusal).
Specific safe API refusal reason remains unchanged; shared trace recovery text is
generic. Storage/count-drift and unexpected exceptions retain internal/storage
failure behavior. No prefix catch-all, new enum, status change, write/replay or UI.

Minimal manifest: backend/app/operations/catalog.py; dependency reverse store/index/
refresh code read only to confirm each failure phase; tests/test_reverse_references_
api.py existing actual stale/foreign/unindexed route case; fixed reverse slice;
docs/reverse-references.md and controller proof records. Preserve all prior status,
zero-native-read and privacy assertions. Strengthen actual SQLite trace assertions:
all three no-read refusals are SOURCE_UNVERIFIED, no CONSOLE_INTERNAL refresh row.
Complete source/test/doc diff manually reviewed. Fixed reverse owned7334 TERMINAL0:
387passed/67.51s,Ruff/20-file format clear. The real route proves stale/foreign/
unindexed refusals all SOURCE_UNVERIFIED, all with zero native steps/reads and no
CONSOLE_INTERNAL refresh rows; original409/403/422/CSRF/privacy assertions remain.
Content269/44.77s, directory162/47.16s and frontend311/build source are unchanged;
settled gates were not repeated. This mapping delta is local-green, not yet
independently accepted. Earlier B3 review remains scoped to its original tree. No settled frontend/content repeat
without a new concern. Independent closure of this new fallback delta remains owed.
