# Reverse-reference review round3 — file-only final corrections

Resume SAME author sessionc3f9a879-22c2-4638-9a7a-bb151c37e4b3, exact Opus5.5 High,
ordinary signed-in first-party account. All source/privacy/credit/tool denials
persist. FILE TOOLS ONLY (Read/Glob/Grep/Edit/Write): NO commands, shell, tests,
formatters, builds, browser/server/fixture/native/live work, artifacts, nested
delegation or commits. Codex runs approved project gates after your full report.

NEW independent read-only reviewf19beefa-4f62-416e-ab3a-ca88269d109e/owned53360
TERMINAL0 returned a complete68-turn report, no edits/commands or tripwire warning.
It confirmed the ownership/privacy/bounds/cursor/CAS/current-session/browser
architecture and found two blocking copy issues plus three actionable minor
issues below. Codex independently agrees. Existing local proof:363backend/64.38s
and299frontend/1050.4738ms, quality clear/main495.15kB/reverse17.16kB. Do not call
that proof of your next edits or full native/mounted/product acceptance.

Minimal change manifest: frontend/src/features/dependencies/ReverseIndexProgress.tsx,
ReverseMatchList.tsx, ReverseReferences.tsx; backend/app/dependencies/reverse_store.py;
backend/tests/test_reverse_references.py; docs/reverse-references.md. Read current
source only where needed. No unrelated refactor, existing-test weakening, protected
backend/tests/test_config.py, secrets/env/runtime/ignored/outside-workspace reads.

1. page_partial means the page could not finish because of the whole observation
   budget OR transient native TIMEOUT/CONNECTION source failures. Do not assert
   that only the budget ended, or that a nonzero number was saved. Use honest
   wording covering both causes and already completed items, then update docs.
2. matches=[] plus withheld/partial does NOT establish zero current references.
   In that case say no candidate can be shown now, preserving unused/delete-safe
   uncertainty. Reserve the unqualified no-reference-on-this-page sentence for
   neither flag. Keep source unknown/not-observed findings distinct.
3. Initial storage-only status failure currently has no retry button (needsStatus
   is false). Offer explicit Check status on statusError without auto polling or
   native request, respecting busy controls. Use local loading/error wording here
   instead of shared RequestState's inaccurate Portal-request wording, without
   changing the shared component or unrelated screens.
4. Retention is based on the last index write/advance/rebuild, not lookup/status
   use: correct idle wording. Global16index capacity plus per-current-Portal prune
   can permanently strand capacity after Portal reconfiguration. Keep the global
   capacity bound and serialized gate, but prune age-expired reverse indexes
   across retained Portals. This is local retention only, no native authority or
   connections. Keep the retention-hook interface compatible; explain intentionally
   global deletion and preserve fresh indexes. Missing gate still deletes nothing.
   Add one meaningful isolated-SQLite regression with old indexes on another
   Portal plus a fresh current-Portal index: expired old rows are removed, fresh
   one remains, and capacity is reclaimed. Preserve owner/API visibility scope.
5. Qualify privacy wording: raw hidden IDs/titles/paths and organization totals are
   not disclosed, but fixed page size/next-page availability may reveal how many
   candidates in the operator's OWN historical index page were withheld.

Do NOT extract a pure copy module merely to assert duplicated strings; inline
copy/branch review is enough for these reversible UI edits. Existing controller
recovery tests cover load failure/unlock semantics. Add only the meaningful new
retention behavior test; do not create tests that mirror static wording or read
TSX source. No mounted proof is available.

Feature docs should record round2 Codex proof299frontend/1050.4738ms/main495.15kB/
reverse17.16kB and the independent review result with pending correction gates,
then clearly mark round3 verification pending. No controller-record edits.
Return COMPLETE concise stdout report with exact changed files, semantics and
NO COMMANDS RUN. Final independent closure will inspect only this delta.
