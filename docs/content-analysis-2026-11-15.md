# Content analysis — Item 3 (2026-11-15)

Read-only expansion of step 8 (content validation and best practices) on the `muse`
branch. No Portal write, no schema change, no new dependency, no frontend change.
Backend logic + API only; the UI redesign is the maintainer's job later.

## What already existed (audit)

- Item metadata presence review: 7 fixed fields (`title`, `tags`, `summary`,
  `description`, `thumbnail`, `credits`, `terms`) as provided/missing/unknown in
  `ItemDetail.metadata_checks` (`backend/app/content/metadata.py`).
- Dependency graph inspection: bounded (depth 3, 25 nodes, 80 edges, 20 s) with
  per-node states observed/unavailable/unverified
  (`backend/app/dependencies/service.py`).
- Dependency broad-sharing comparison per link (`backend/app/dependencies/sharing.py`).
- Per-item visible group sharing, signed in (`backend/app/content/sharing.py`).

## What was missing and is now added

### 1. Content validation — `GET /api/content/{item_id}/validation` (anonymous)

`backend/app/content/validation.py`, `ContentValidationService.validate()`.

- Reuses the item detail: the 7 metadata checks plus one configuration check
  (parsed / not applicable / unsupported / unavailable).
- Resolves each distinct referenced item with one metadata read (max 10 per
  validation; further item references are reported unverified, not dropped).
  A reference that cannot be read is `broken`; external URL references are never
  contacted and are always `unknown` (unverified), per the existing rule.
- Every check detail is a fixed sentence; no raw Portal text is returned.
- Verdict: `ok` (every check passed), `needs_attention` (a broken reference or
  missing metadata), `incomplete` (something could not be determined and nothing
  was worse). Response also carries `references_total/resolved/broken/unverified`.

### 2. Reference coverage — `DependencyReport.coverage`

`backend/app/content/models.py` (`ReferenceCoverage`) and
`backend/app/dependencies/service.py` (`_coverage`).

- Counts distinct non-root references by outcome: `references`, `inspected`
  (observed), `unavailable`, `unverified`, plus `complete` (true only when the
  inspection was not bounded and every reference was inspected).
- URL nodes are never contacted, so they count as `unverified`, never as missing.
- The field has a default, so older `DependencyReport` constructions still validate.

### 3. Sharing matrix — `GET /api/content/sharing-matrix?item_id=…&item_id=…` (signed in)

`backend/app/content/sharing_matrix.py`, `SharingMatrixService.inspect()`.

- 1–20 item IDs (duplicates removed). Columns: Public, Organization, Private,
  plus one column per group Portal reports as sharing any listed item, sorted by
  group title. Rows carry item title, sharing level, item/group evidence, and one
  cell per column: `observed` / `not_observed` / `unavailable`.
- A cell is `not_observed` only when the evidence was read; hidden groups are not
  ruled out, and an unreadable item becomes a full `unavailable` row instead of
  being dropped. Whole-matrix budget 60 s; items past the budget are reported
  unavailable, never dropped.
- Limitations are stated on every response: visible groups only, highest observed
  access level, no effective-access test, separate observations may change
  between reads.

## API summary

| Endpoint | Auth | Operation |
| --- | --- | --- |
| `GET /api/content/{item_id}/validation` | anonymous | `content.validation` |
| `GET /api/content/sharing-matrix?item_id=…` | signed in | `content.sharing_matrix` |
| `GET /api/dependencies/{item_id}` | anonymous | unchanged; response gains `coverage` |

## Limits

- Validation resolves at most 10 distinct item references; it does not test
  service, query, edit, or export access, and does not fetch URLs.
- The matrix reads at most 20 items (up to 2 item reads + 1 group read each) and
  shows only groups visible to the signed-in operator; it is not a complete ACL.
- Coverage counts graph nodes, not raw reference occurrences: duplicate paths to
  the same target are one node.
- No best-practices recommendations engine was built: there is no basis for
  prescriptive advice in the existing code/docs beyond the checks above, and
  inventing scoring rules was out of scope.

## Tests

New: `backend/tests/test_content_validation.py` (6 tests),
`backend/tests/test_dependency_coverage.py` (4 tests),
`backend/tests/test_content_sharing_matrix.py` (3 tests). All use synthetic
Portal fixtures only.

## What still needs a live run (the maintainer, localhost)

- `GET /api/content/{item_id}/validation` on a real Web Map with layers, and on
  the Sample Web Map (`85229f7977b4400cac0e5092e2966df8`) — confirm the verdict and
  the resolved-reference counts against Portal.
- `GET /api/content/sharing-matrix` signed in as portal.admin with the Sample Web Map
  and RasterUtilities, before and after the unshare fix lands — confirm the
  `group:ffb2221e20354674a9b96c41362d9dc9` column appears/disappears as expected.
- No live Portal was reachable from this environment, so none of the above has
  been verified against Portal 11.4.
