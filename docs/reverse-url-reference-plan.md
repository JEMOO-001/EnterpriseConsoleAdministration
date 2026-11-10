# Bounded service/layer URL reference check — Codex fallback

Implementer CODEX during ACTUAL Claude limit until22:10UTC2026-10-23 /
01:10Cairo2026-10-24. Full remaining-work authorization/no progression gates
continues. No live/native/browser/server/fixture execution, provider/credit/account
changes or runtime artifacts. Prior staged269content/162directory/387reverse/
311frontend proof remains; new feature needs new proof and independent review.

Chosen useful first slice: explicit pages of10 SOURCE IDs from the operator's
existing private app/map index, re-reading current metadata+configuration for
each (<=20fixed PortalGETs/20s cooperative budget). Stable source-ID ordering and
exact owner/run/revision binding; final current-run verification. The target URL
is NEVER contacted. No new Portal search, index advance, URL/hash persistence,
schema or config. This is a bounded fresh URL check of known sources, not a durable
URL index or organization-wide scan. A durable URL-edge table needs separate
schema/privacy/cap design; unbounded per-target scans are excluded.

Matching: bounded4096 scalar absolute HTTP(S), no credentials/query/fragment/
control or surrounding whitespace/invalid port. FeatureServer/MapServer roots or
numeric layer paths, ImageServer/SceneServer/VectorTileServer roots. Compare
scheme/host case and default port; preserve exact path/case/encoding/trailing
slash. HTTP and HTTPS remain distinct. Source extractor already strips queries.
No alias/root-layer/relative/WMS/registered/transitive equivalence or endpoint
health/effective-access/deletion claims. Echo exact validated submitted address
for response binding; never put it in request URL, trace, index or durable body.

Backend:
- New reverse_url.py comparison/scanner and reverse_url_models.py strict contracts.
  Reuse ReverseMatch for current positive matches only, max3fresh paths. Report
  target_url/index/run/start/next fixed10/withheld/partial/fixed limitations/scope/
  checked_at. Empty means none observed on this page. Hidden/unreadable/unsupported/
  limited evidence sets withheld; recognized positive paths from a limited source
  may still be observed. Timeout after catalog read may give partial; before it
  yields504. Guard actual deadline.expired(), never relabel unrelated TimeoutError.
  Native session rejection propagates401/cancels siblings. Verify owner/current
  run after native reads even after partial timeout; stale409 withholds response.
- ReverseIndexOwner.source_page(run,revision,start): select11saved source IDs and
  observed_at under exact owner/current revision, stable ID order; blocked/finished
  catalog may be read. Public verify_run witness for final check; no writes.
- POST /api/references/url-lookup: strict {run_id,revision,url,start}, no query,
  signed-in/origin/CSRF protected READ with activity=False, feature-specific
  admission based on existing changer before traced services. Register static
  references.url_lookup in READ/REFERENCE operations; trace only fixed source GETs.
- Optional scanner in ReadServices/ConnectionFactory, same verified owner and
  traversal/request gates. Anonymous has no scanner. Final trace/lease checks hold.

Frontend:
- Extend existing reverse API/types/parser/controller/hook with separate urlReport
  and explicit lookupUrl; share busy/needsStatus gates with index actions.
  Clear/abort URL evidence on input/index/account/item/status/disposal changes;
  no query cache, mount lookup, retry/poll/replay. Aborted late replies never reach
  session handling. Protected POST gets fresh same-context CSRF but consoleResult
  activity:false. Validate selection/page before requests, bind echo URL/run/rev/
  page and coherent unique confirmed source/path/UTC fields; mismatch/stale409
  requires explicit saved status. No inferred mutation outcome for a read failure.
- Small URL form/results inside lazy ReverseReferences, existing DESIGN/control
  classes, local item-ID links and bdi text. Explicit first10/next10; no match is
  not unused. Disable input/actions while busy, clear old URL report on edits.
  Keep main<500kB; no dependencies/framework/browser launch.

Minimal manifest: relevant AGENTS/Development/Security/DESIGN/spec; dependencies/
reverse_url.py and reverse_url_models.py new; reverse_store.py/lookup.py/models.py/
index.py/refresh.py; content/service.py/extractor.py, clients/sharing.py;
api/reverse_references.py/dependencies.py/operations.py; auth/connections.py/store.py/
browser.py/errors.py; operations/catalog.py; storage/schema.py read only. Tests:
new test_reverse_url.py plus existing reverse API/domain helpers, operations_support
and synthetic conftest; scripts/backend.py reverse targets/tests. Frontend:
api/reverse-references.ts/reverse-reference-types.ts/session-read.ts/auth.ts;
features/dependencies/reverse-references-controller.ts/useReverseIndex.ts/
ReverseReferences.tsx and a small new URL form/result component; corresponding Node
API/controller tests; shared controls/styles only as needed. Exclude test_config.py,
real env/secrets/credentials/runtime/customer/DB/log/browser/session/profile/auth/
ignored/outside-workspace source and unrelated checkpoint content.

Acceptance: actual API/session/isolated SQLite+synthetic Portal verifies fresh
matching without mtime advance, target never requested/persisted, page/owner/rev/
CSRF/anonymous/malformed input, hidden/limited/unsupported/deadline/final revocation,
unchanged index and native cap/gates. Node real API/controller tests for exact
POST/body/no activity/echo rejection/no auto request/explicit status/selection/
disposal/late-account replies. Full old-test diff review, fixed backend/frontend
gates and honest staged docs. Mounted/native11.4 and independent new-delta review
pending. Complete the working bounded slice, then continue remaining roadmap;
no human progression approval.

2026-10-24 follow-up (Claude-authored, tests added and not run):
- **Selected-address contract:** the raw text is refused, not repaired, when it
  contains `?`, `#`, a backslash, an empty or repaired authority, an `@`, an
  empty port or port 0. An explicit default port (:443 for HTTPS, :80 for HTTP)
  equals no port. A non-default port, scheme, path case, encoding and trailing
  slash stay distinct.
- **Request body:** the browser preflights the exact serialized body against the
  8,192-byte cap before any session request.
- **Source addresses:** described as normalized by the URL parser (N1, wording
  only).
- **UI:** URL errors appear beside the form, with `<bdi>` titles and separate
  saved and checked times.
- **Still open:** N6, N7 and N8.
- **Proof update2026-10-24 00:24UTC:** Codex verified431reverse/74.91s/Ruff23 and323frontend/
  2381.1272ms plus lint/format/types/build, main496.64kB/reverse27.77kB/no warning.
  Claude authored the source/rework; its actual limit at owned33348 leaves
  SAME08 closure pending until07:10CairoOct24/04:10UTC. No early retry/artifact
  recovery; mounted/native/consolidated/product acceptance is not claimed.
