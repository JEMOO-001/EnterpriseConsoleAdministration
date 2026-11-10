# Unusable reference addresses — Codex fallback increment

Implementer CODEX ordinary fallback while Claude is ACTUALLY limited until07:10Cairo2026-10-24/04:10UTC (owned33348 TERMINAL1). Existing431reverse/323frontend URL checkpoint and all earlier saved/staged work are preserved. No Claude retry/model/provider/account/credit change, native calls or artifact recovery.

Bounded source goal: recognized item IDs whose declared/inherited Portal base cannot be resolved, and non-null/non-empty declared url values rejected by the existing safe_url boundary (including wrong JSON types), are incomplete evidence. They must set typed Extraction.limited, retain independently recognized references and fixed privacy-safe notes. Existing refresh then refuses409 before replacing historical edges. Do not infer absence/unused/safe deletion from dropped address text. Preserve O(body-size) inherited-scope resolution, all bounds, valid/external/reference extraction, sensitive subtree exclusions and existing source URL normalization. Do not modify global safe_url.

Concrete minimal EDIT manifest: backend/app/content/extractor.py; backend/tests/test_content.py and test_reverse_references_api.py; this feature/proof record and controller/independent-review briefs. READ as necessary: content/service.py/models.py, dependencies/reverse_index.py/reverse_refresh.py/reverse_store.py/reverse_url.py for typed limitation/atomic write/positive URL interaction; clients/sharing.py safe_url/scalar contract; access/service.py/dependencies/service.py for warning propagation; synthetic operations_support.py and existing isolated conftest declarations only; scripts/backend.py fixed content/reverse targets. Applicable AGENTS/Development/Security and specification content/dependency scope. NEVER protected test_config.py SOURCE, real env/secrets/credentials/runtime/customer/DB/log/browser/session/profile/auth data, ignored/outside-workspace/unrelated source. No UI/API/schema/index/retention/native action expansion.

Tests first through actual extractor and actual ASGI+SessionStore+IndexPortal+isolatedSQLite refresh. Add direct cases for unusable scalar bases and credential-bearing/relative/overlong URL strings, preserving good partial references/no raw-address notes. Add real refresh cases asserting ENTIRE old run unchanged,409 SOURCE_INCOMPLETE and fixed successful metadata/data steps, plus no private raw address persisted. Capture actual old edge-loss/false complete behavior rather than claiming source-only inference as runtime proof.

The existing B1 work-bound unusable-base case currently expects limitedfalse. Changing it to limitedtrue is an intentional stronger evidence contract; keep its exact real-extractor work counter/reference/note assertions otherwise. No other old assertion is removed or weakened. Metadata service URL versus absence, custom serviceUrl/layerUrl/resources, N6 budget trace classification and other broader N7/N8 gaps remain separate, OPEN. This is not complete validation or a full dependency graph.

ACTUAL red before production: content terminal chunk eed1d3,3failed/39passed/2.33s,
limitedfalse for null/credential/overlong Portal bases. Reverse owned41137 TERMINAL1:
3failed/67passed/18.71s, whole-run comparison showed edges4=>3, revision1=>2 and
retention updated_at changed for credential/overlong Portal bases and credential URL.
Both runs stopped at existing maxfail3; do not claim old-tree execution for later
cases. Two minimal extractor branches now mark typed limited; B1 unusable-base
expectation intentionally strengthened false=>true, all other work/reference/note
assertions retained. No storage/recovery code change. Interim content278/43.90s and reverse442/79.05s
passed before the following explicit type-category extension; they are not final
proof of the new tree. Additional responsible-layer red chunk d575cd reproduced
3failed/45passed/1.62s for numeric/boolean/list url declarations still falsely
complete. Unsupported non-string JSON url values now also set limited; explicit
null and empty strings retain prior no-reference treatment. Added object case
and actual numeric/list refresh cases; no claim of old-tree runtime execution
for those later cases. Source change remains at the existing URL-key boundary,
with no new framework or re-scan. Final verification is recorded below.

FINAL fixed proof2026-10-24 00:47UTC: content owned68692 TERMINAL0:282passed/45.29s,
reverse owned64266 TERMINAL0:448passed/79.96s, both Ruff23-file format clear. Full
exact production/test/doc diff reviewed, including old-test changes. The existing
B1 work-bound expectation alone intentionally strengthens limitedfalse=>true; its
work counter, exact reference/note assertions remain. The old full-run equality
assertion moves before status to expose actual red edge loss, without removing
any old409/trace/privacy assertion. Real refresh includes six new address/type
cases, all preserving the entire run and SOURCE_UNVERIFIED/two successful native
steps; no raw credential/host text persisted. Direct tests preserve positive
references; null/empty URL, safe nonservice assets and sensitive subtrees retain
prior treatment. No global safe_url normalization or storage changes.

## Picture-symbol resource narrowing (2026-10-24, Claude-authored)

The same independent reviewer (69ee31da, owned29270) gave a qualified closure
of the safety/evidence correction. It then recommended removing one false
incomplete signal: documented relative image-resource names of picture symbols.

Public primary evidence (browsed by Codex; no native target was contacted):
- https://developers.arcgis.com/web-map-specification/objects/esriPMS_symbol/
- https://developers.arcgis.com/web-map-specification/objects/esriPFS_symbol/
- https://developers.arcgis.com/documentation/common-data-types/symbol-objects.htm

These pages document a relative image `url` such as esriPMS `471E7E31` or esriPFS
`866880A0` for static layers. That establishes a documented shape, not how often
it occurs, and it is not native 11.4 or mounted proof.

**Narrower discriminator chosen.** The reviewer suggested a shape-based
exception for bare or templated rejected `url` text. That exception would still
flag:
- wrong JSON types;
- overlong text;
- `//`;
- service path segments;
- `id=<32 hex>` item links.

The reviewer did not propose ignoring every such `url` unconditionally. We chose
a closed typed context instead (the exact symbol types below), because it is
narrower still: no bare name outside those symbols is exempt.

**Minimal change** in `extractor.py`, at the existing `url`-key boundary:
- New `PICTURE_SYMBOL_TYPES = {"esriPMS", "esriPFS"}` (exact match), the bounded
  pattern `PICTURE_RESOURCE` (`[A-Za-z0-9][A-Za-z0-9._-]{0,254}`, matched in full)
  and a private `_picture_resource(node, value)` check.
- A string `url` is not treated as unknown only when all of these hold:
  - `safe_url` rejected it;
  - its own dict has exactly one of those types;
  - the value is that simple name.
- Everything else stays `limited` exactly as before: other or inexact types,
  non-strings, paths, queries, schemes, credentials, templates, control or
  whitespace characters and overlong text.
- The symbol subtree is still walked, so independent item IDs, safe service
  addresses and nested values are still extracted.
- Unchanged: global `safe_url`, inherited Portal resolution, the work and
  reference bounds, and notes.
- This does not claim to cover every image URL. It adds no Experience Builder
  template or resource exception.

**Red runs before the production change** (Codex, approved fixed runners):
- **Content**, chunk 63d4a0, TERMINAL1: 3 failed / 50 passed in 1.71 s. The three
  documented and simple image cases were `limited` true.
- **Reverse**, owned23341, TERMINAL1: 3 failed / 158 passed in 24.88 s. The real
  refresh returned 409 `SOURCE_INCOMPLETE` instead of 200, and the first two
  direct picture cases failed.
- Both runs stopped at maxfail=3, so later cases were not executed on the old
  tree. That includes the subtree case and the guard categories in the content
  slice.

Tests added and kept, with all earlier assertions unchanged:
- direct picture marker/fill and filename cases;
- a subtree case keeping an independent item and service reference;
- ten guard cases that stay limited, including a structured object or list `url`
  whose nested item is still extracted, a relative service path, a relative item
  link, a credential address, a template, an overlong name, other or inexact
  types and no symbol type;
- a real ASGI, SessionStore, IndexPortal and temporary-SQLite refresh that now
  replaces edges correctly.

**Authorship.** The original unusable-address hardening above was authored by
Codex during the Claude limit. This picture-symbol correction and its tests were
authored by Claude, file-only; the author ran no commands.

**Scope of the original goal.** It still marks unusable or wrong-type `url`
evidence as limited. Its only exception is this narrow picture-symbol case; no
other bare, relative or templated `url` is exempt.

**Final verification of this correction** (Codex; results are not summed because
the slices overlap):
- Codex reviewed the complete exact production, test and doc delta. The
  private-check, closed-type and 255-character simple-name branch is
  appropriately narrow, and no old assertion changed. Global parser, scope and
  limits are untouched.
- Fixed format: 23 files, unchanged.
- Content, owned63091, TERMINAL0: 298 passed in 44.91 s; Ruff 23 files clear.
- Reverse, owned85138, TERMINAL0: 465 passed in 78.86 s; Ruff 23 files clear.
- The frontend source is unchanged. The latest frontend proof is retained without
  a rerun: 332 tests in 1773.2954 ms, quality, types and build clear, main bundle
  497.04 kB, lazy Alerts chunk 11.35 kB and reverse chunk 27.77 kB.
- **Superseded figures:** the earlier 448 reverse and 323 frontend results are
  historical where these supersede them.

**Independent review:**
- **Done:** reviewer 69ee31da completed a qualified source closure (owned70920,
  TERMINAL0). It closed R1 and the structured-`url` proof gap with
  qualifications, found no new blocker, and ran no commands or tests.
- **Pending:** reviewer 08's combined-interaction closure.
- **Not claimed:** no native, mounted, consolidated or product acceptance.

**Historical proof of the original Codex hardening**, before this correction:
- Frontend: 323 tests in 2381.1272 ms; quality and build clear; main bundle
  496.64 kB, reverse chunk 27.77 kB.
- Directory: 162, unchanged.
- These were overlapping slices, not a unique-test sum.
- That increment was implemented by Codex during the Claude limit.
- Where the final verification above supersedes these figures, they are
  historical only.
