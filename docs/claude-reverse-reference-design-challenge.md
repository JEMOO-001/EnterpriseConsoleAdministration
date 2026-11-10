# Reverse-reference design challenge — report only, no edits

Resume SAME design sessionc3f9a879-22c2-4638-9a7a-bb151c37e4b3 exact Opus5.5 High
READ-ONLY. Owned35142 TERMINAL0 returned the complete63-turn design report.
Codex accepts alternativeA (private operator-resumed durable batches) over a
collector index, but challenges these concrete assumptions before implementation.
No new exploration unless needed to resolve one point. Return a corrected concise
implementation contract NOW, no artifacts/edits/gates/live calls. Original minimal
manifest/exclusions/native/tool/ordinary-usage boundaries persist.

1. Search order is not an atomic stable snapshot. Public primary docs checked by
   Codex: search/ lists created as a supported sort field, num<=100, and only top
   10,000 retrievable; total saturates at10,000. search-reference/ documents quoted
   exact-case types, Boolean/range syntax, index lag and potentially varying order.
   Sources:
   https://developers.arcgis.com/rest/users-groups-and-items/search/
   https://developers.arcgis.com/rest/users-groups-and-items/search-reference/
   Treat created sort/type OR as documented, native11.4 acceptance still pending.
   Equal-ms ties can reorder; a tie bucket reaching10,000 cannot be bypassed by
   asserting keyset paging. Missing created values, regressions, duplicate IDs,
   malformed nextStart and a saturated total need explicit outcomes. Do not invent
   exact omitted/remaining/whole-index eligible counts from per-range capped totals.
   Use nullable unknown counts and a walk-finished state qualified by non-atomic,
   visibility/index/parser coverage. No "complete organization index" status.
   Prefer a smaller honest first implementation over a speculative partition engine.
2. Indexing creates historical candidate edges. A metadata GET and equality of
   modified_ms do NOT establish that its configuration still references the target.
   Modified may decrease/disappear, search metadata may lag and edits race reads.
   Lookup should re-read current source configuration through ContentService.detail
   and re-extract before saying "reference observed now". A missing/changed/unreadable
   reference remains a labelled past candidate/unknown, not current use or safe-to-
   delete proof. Adjust lookup budget (<=20 sources means <=40 native source GETs
   plus target metadata), current/final lease checks and timeout partial semantics.
3. Persisting raw JSON paths retains arbitrary config dictionary keys that may
   contain private/user-defined content. Prefer persisted IDs/target digests/fixed
   provenance codes only; regenerate paths from current confirmed configuration
   when appropriate under the existing projection, or show only fixed provenance.
   Do not persist titles, usernames except verified ownership, body data or URLs.
4. Collapsing FeatureServer/0 and /1 to the same root cannot prove layer use.
   Choose exact sanitized URL equality or clearly separate root candidates from
   confirmed item references, with no alias/service/layer equivalence claim. If
   URL matching complicates this first contract, defer root equivalence explicitly;
   do not let a candidate be consumed later as a verified delete/impact dependency.
5. Hidden-source IDs/titles/paths must be withheld, including unverified timeout
   rows. Per-owner historical counts are not current visibility counts. Avoid exact
   invisible-source totals/paging fields that disclose currently hidden identities
   or claim known missing coverage. Show a fixed withheld/partial indicator instead.
6. Durable write authority must be checked inside the atomic commit, not only
   before/after a committed storage unit. Exact Actor keys are case-sensitive in
   records.py. Browser cancellation/lost response after commit must not auto-replay
   a batch: read current run/revision status and require explicit reconciliation
   when uncertain. No persisted token/session reference. A restart needs fresh login.
7. UI auto-continue must not stretch15minute idle activity via40 scripted Changer
   requests from one click. Explicit Start/Continue is activity; automatic batches
   should not renew user activity forever. Single request-batch plus manual Continue
   is acceptable if safe/simple; justify the smallest user-friendly choice. No
   automatic Portal request merely from mounting a saved-index status view.
8. Do not name migration0013 without inspecting the current revision chain; source
   model says database metadata drift checks matter. Global capacity/CAS/rebuild/
   delete/prune races must be bounded and tested, no broad schema framework. Shared
   caller/traversal gates must be injected process-wide, not recreated per request.

Give the revised scope, exact limits/cursor semantics/model states and proof cases,
explain which objections you accept or rebut with source evidence, and identify
any decision still needed from Codex. No human progression approval is needed.
