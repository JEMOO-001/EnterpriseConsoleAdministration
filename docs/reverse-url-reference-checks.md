# Service/layer URL reference checks

CURRENT2026-10-24 05:09UTC: SAME08 new URL nit delta source-closed with
qualifications owned73609 TERMINAL0/18turns; see current independent review record.
Latest frontend336/1852.0103ms/quality/build, main497.04kB/reverse28.12kB/no warning.
Subsequent N6 backend local-green467reverse/82.52s/Ruff23: own budget refusal code
REFERENCE_OBSERVATION_TIMEOUT maps to TIMEOUT, nativeTIMEOUT stays NETWORK.
HTTP504/fixed messages/partial/current-final authority/index semantics preserved.
Claude authored N6 source/tests, Codex fallback verified/aligned one older reason
assertion/docs after actual Claude limit until09:10UTC. SAMEf19/SAME08 N6 closure
pending; earlier URL acceptance does not cover N6. Frontend unchanged/no rerun.
N7/N8 and mounted/native/consolidated/product acceptance remain unfinished.
Dated earlier open/pending records below describe their earlier trees.

Implemented by CODEX ordinary fallback on2026-10-23 during the actual Claude
session limit until22:10UTC. This extends the private item-ID index with an
explicit current-configuration check of its saved source catalog. It does not
persist URL edges or turn the catalog into an organization-wide URL index.

Open an item's reverse-reference section, read/build your private index, then
enter an absolute service/layer address. Each click checks at most ten saved
apps/maps, in stable source-ID order, with fresh metadata and configuration.
Next-page checks are explicit. Editing the address withdraws prior results;
account/item/status/index changes withdraw or abort them. No mount, polling,
focus/reconnect retry, background scan, action replay or native mutation occurs.
The selected address is plain text: the Console never fetches it.

Supported comparison text: an HTTP(S) FeatureServer or MapServer root or numeric
layer, or an ImageServer, SceneServer or VectorTileServer root.

Selected address (the text you enter):
- **Must already be in canonical raw form.** The Console refuses it rather than
  correcting it. Both browser and server refuse:
  - credentials, including an empty `@` authority;
  - a `?` or `#` anywhere, including a bare trailing one;
  - backslashes;
  - an empty or repaired authority (`https:///host`, `https:/host`, `https:host`);
  - an empty port (`host:`) and port 0 or other invalid ports;
  - control characters or whitespace;
  - non-scalar text, or more than 4,096 scalars;
  - a raw path that lacks the service shape after the authority, including
    trailing dot segments (`/0/..`, `/.`, `%2e%2e`). The browser now checks the
    original path text as well as the parsed one, and still sends the original
    text.
- **Preserved distinctions:**
  - scheme and host case are normalized, and an explicit default port equals no
    port;
  - a non-default port, HTTP versus HTTPS, path case, percent encoding and
    trailing slash stay distinct.
- **Parser scope:** these rules align the cases listed; they do not claim that
  every Python and WHATWG parser edge case is identical.

Source addresses (found in apps and maps):
- **Parser normalization:** text under `url` keys is first read by the existing
  URL parser (`safe_url`/`urlsplit`), unchanged in this increment. That parser
  removes ASCII tab, CR and LF characters, strips leading control characters and
  spaces, and drops query/fragment text.
- **Exact comparison:** after that parsing, the path, encoding and trailing
  slash are compared exactly, so exactness applies to the parsed address, not
  the raw literal text.
- **Rejected values:** a non-null, non-empty `url` value that this parser
  rejects (wrong JSON type, credentials, relative or overlong text) marks the
  source limited. Positive matches from that source are still returned, with
  `withheld` set.
- **Exception:** the accepted narrow exception is a simple relative image name
  under an exact esriPMS/esriPFS picture symbol (see
  reference-address-evidence-hardening.md).
- **Unchanged:** null or empty values and safe non-service assets keep their
  earlier treatment. No safe-deletion inference is made.

Not inferred: aliases, redirects, root-to-layer relationships,
relative/WMS/registered/transitive references, and effective access or
availability.

Request size:
- The browser measures the UTF-8 size of the exact serialized request body
  `{run_id, revision, url, start}` before any session or lookup request.
- A body over the Console's existing 8,192-byte JSON limit is refused locally
  with a clear message, and nothing is sent. The limit is not raised.
- A valid non-ASCII address under 4,096 scalars can still exceed it.

POST /api/references/url-lookup accepts exactly run_id, revision, url and optional
start (zero-based multiples of10 up to20000). It requires current sign-in,
configured origin and current CSRF. POST keeps the address out of request URLs;
this read does not extend session activity. Existing body/TLS/redirect/request
caps apply. At most20 fixed source metadata/configuration GETs execute under the
shared traversal/request gates and a20s cooperative observation budget. Waiting
for admission uses that budget. A deadline before source-page admission returns
504; after admission it can return partial evidence. Unrelated TimeoutError is
not relabeled as a partial budget outcome. Cancellation/trace/storage draining
can extend elapsed wall time; this is not a hard20s response-time guarantee.

The source selection belongs to the exact operator/Portal/run/revision. A final
saved-run check withholds a deleted/changed catalog; final lease/trace checks
withhold ended authority. Native authentication rejection cancels siblings and
withholds the entire report. Reads do not advance the index cursor, refresh its
retention, or change any saved edge. Only positive currently recognized matches
are returned, at most three current paths/source. Historical source observed_at
is separate from checked_at. Source title/owner are bounded; tags/native URLs are
not included as display facts.

Hidden/unreadable/unsupported/limited source evidence sets withheld. A limited
configuration may still supply an observed positive path. Partial/withheld
reports never prove no other references. Empty means no matching address was
observed on this page; it never proves unused content, safe deletion, healthy
service, denied access or organization-wide completeness. The UI displays
catalog end separately from those claims.

Privacy: the exact submitted address is echoed only for request/response binding
and transient display. It is not stored in the private index, durable trace,
request URL, query cache or browser local storage. Durable traces use the static
references.url_lookup operation and existing fixed source-GET endpoint templates.
The existing private trace/source-ID policies remain. Local source links use
validated item IDs; the selected address is not an external link.

Final approved isolated reverse-reference proof: owned82323 TERMINAL0,
407 tests/72.55s plus Ruff/23-file format. This includes anonymous admission,
unrelated-timeout negative control and the final narrow URL-only activity branch;
ordinary anonymous read resolution keeps its previous path. Frontend final
318 tests/1744.8339ms, lint/format/types/build pass; main496.64kB, lazy
ReverseReferences25.63kB, no warning or budget increase. The first backend run
caught session activity in the shared read dependency; a narrow URL operation
branch corrected it. A wrong new TraceDetail status path and a missing frontend
selection-error import were corrected after checks caught them. Existing old
test assertions remain; the old fake gains only the new explicit URL method.

Follow-up correction (2026-10-24, authored by Claude, file edits only, NO commands
run). It addresses independent URL review items N1–N5 and the URL fixtures:
- **N1:** wording only. Source addresses are described as normalized by the URL
  parser; extractor and `safe_url` behavior are unchanged.
- **N2/N3:**
  - raw selected-address structure checks on server (`target_url_key`) and
    client (`validReferenceUrl`);
  - the exact request-body byte preflight before any session request.
- **N4:** the URL result list now uses `<bdi>` titles and the shared list classes,
  shows saved versus checked times separately, and has a DESIGN entry.
- **N5:** a URL-specific error beside the form, bound to its address and cleared
  on edit and on every index/status/action/lifecycle transition. The shared
  stale/uncertain status lock is untouched.
- **Fixtures:** frontend URL-report fixtures now use the actual server root
  shape. A separate test keeps the projection of extra reply keys.

At the Claude handoff, tests were added but not run. The 418 reverse and318
frontend results described preceding trees. Subsequent Codex verification is
recorded below. Still open from that review:
- **N6:** observation-budget trace classification.
- **N7:** only `url` keys are read. Metadata service URLs and non-`url` or custom
  keys (such as serviceUrl or layerUrl) are not compared. Source text that the
  parser accepts but that has no service shape cannot be compared. (Rejected
  credential or overlong `url` text is now marked limited by the address
  hardening, so that part of the earlier note is resolved.)
- **N8:** path truncation flag, JavaScript safe-range `modified_ms`.

Codex ordinary fallback verification2026-10-24 00:24UTC: Claude authored the N1–N5
implementation in owned44979 TERMINAL0/61turns. Rework owned33348 TERMINAL1/15turns
returned only the ACTUAL session limit (reset07:10CairoOct24/04:10UTC); no final
rework report. Full saved-file inspection confirmed the independent test-local
8192-byte oracle, strongly typed late-reply fixture and doc corrections landed.
No artifact recovery or early Claude retry. Codex reviewed complete11-file diffs,
including all old assertions and actual fixtures; scoped formats changed only
formatting in one frontend test. No production behavior was changed by Codex in
this follow-up; implementation authorship remains Claude, verification Codex.

Final fixed reverse owned24628 TERMINAL0:431passed/74.91s,Ruff23files. Frontend323/
2381.1272ms; lint/format/types/build pass, main496.64kB/lazyreverse27.77kB/no warning.
Real API spy checks independent8192/8193-byte bounds before auth/fetch; controller
cases preserve stale locks and late-reply disposal. These are synthetic/source
checks, not TSX mounting. Slices overlap and are not a unique-test sum. New-delta
SAME08 independent closure remains pending after ACTUAL04:10UTC reset; no old
source review is reused as acceptance of changed behavior. Native/mounted/
consolidated/product acceptance remains pending.

Independent review status:
- **Completed:** the original URL feature's independent exact Opus5.5 High
  source review (reviewer 08a7e9a8, owned90427). It was a qualified acceptance
  with N1–N8 open; see reverse-url-independent-review-2026-10-24.md.
- **Completed:** the same reviewer's qualified source closure of N1–N5 plus the
  current extractor interactions (owned70411, TERMINAL0). It found no blocker
  and left nits; see reverse-url-followups-independent-review-2026-10-24.md. This
  was a source-only acceptance of that earlier tree.

Review-nit correction (2026-10-24, Claude-authored, file edits only, NO commands
run by the author; Codex-verified, independent new-delta review pending). Changes:
- **Typed refusal:** a local `UrlInputRefused` refusal is used for raw-structure
  and request-size refusals.
- **Error classification:** a `urlError.inputInvalid` flag is set only for those
  refusals and a server 422. Only it sets `aria-invalid`.
- **Page position:** an invalid page position is now a separate non-address
  error.
- **Raw path check:** the original path text is checked for the service shape, so
  trailing dot segments are refused before any request.
- **Wording:** "page check completed" replaces the per-source time wording.
- **Docs:** the source-address facts above are corrected.

Red before production (Codex, approved npm test, chunk 3e8638, TERMINAL1):
- 335 tests: 332 passed, 3 failed, in 2377.675 ms.
- The failures were missing `inputInvalid` for the local byte-limit and server-422
  cases, and the `/0/..` validator returning true.
- Later loop cases had no old-tree red run.

Final verification (Codex):
- **Diff review:** Codex reviewed the complete diffs: three production files, two
  test files, `DESIGN.md` and this feature doc. That included every old-test
  change.
  - No old assertion was removed or weakened. The only added old-test assertion
    is a stronger typed local-refusal check.
  - The formatter changed formatting only, in the two touched test files.
- **Node tests**, chunk 2f4e6b, TERMINAL0: 336 passed in 1852.0103 ms.
- **Lint** eae75c0, **format check** 48c08b0, and **types and build** ac287f0: all
  clear. Main bundle 497.04 kB, lazy reverse chunk 28.12 kB, Alerts chunk
  11.35 kB, no warning.
- **Backend:** unchanged and not rerun. The retained results are 465 reverse tests
  in 78.86 s and 298 content tests in 44.91 s, with Ruff clear on 23 files. These
  slices overlap and are not summed.
- **Not covered:** no mounted aria, focus, live-region or `<bdi>` proof.

Pending:
- The same reviewer's (08) source closure of this new delta. The earlier closure
  (owned70411) covered only the preceding tree, with its own limits.
- Mounted aria, focus and live-region proof.
- N6, N7 and N8 remain open as described above.

Source normalization follows Python's documented `urlsplit` behavior: leading C0
control and space characters are removed, and tab, CR and LF are removed
anywhere ([Python3.14 urlsplit documentation](https://docs.python.org/3.14/library/urllib.parse.html#urllib.parse.urlsplit)).

No browser, server/fixture launch, mounted/focus/in-flight UI execution or
native11.4 check was run. These checks are local synthetic/source proof, not full step8, product,
deployment or real-environment acceptance. Remaining durable/global/registered/
transitive URL indexing, sharing matrices, governed actions and broader6–13
remain open. See reverse-url-reference-plan.md and CURRENT continuation.
