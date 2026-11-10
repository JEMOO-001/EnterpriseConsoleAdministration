# Malformed configuration reference text — Codex fallback, 2026-10-23

Current implementer CODEX during actual Claude limit until22:10UTC Oct23/
01:10Cairo Oct24. Independent original item-group and subsequent scalar deltas
remain pending; no early retry/artifact recovery. All prior green/staged snapshots
are preserved; current264content/162directory/378reverse proof predates this delta.

Source counterexamples: a lone-surrogate JSON key can enter a Reference.path or
note and fail response encoding; a malformed potential item ID/URL/Portal base
may be skipped while Extraction.limited remains false. In a known-source refresh,
uninspectable text must not be treated as a fully parsed empty edge set that may
replace prior evidence. Fix at ReferenceExtractor: never export malformed path/
reference text, mark typed limited, keep independently recognized valid references,
and add one fixed privacy-safe incomplete note. Existing reverse refresh then
refuses409 before replacing edges; access/dependency warnings keep incompleteness.
No direct mutation of index/storage logic, native URL fetch, new API/UI, permission
inference or safe-delete claim. Preserve existing item/URL extraction, sensitive-
key exclusions, reference/node/depth bounds and valid Unicode scalar paths.

Minimal source manifest: backend/app/content/extractor.py; content/service.py,
dependencies/reverse_index.py/reverse_refresh.py/service.py and access/service.py
read-only for propagation; tests/test_content.py and test_reverse_references_api.py
plus existing synthetic helpers/conftest (NEVER test_config.py); scripts/backend.py
content/reverse targets only; feature/controller docs. Native escaped JSON through
actual refresh route proves safe refusal, exact native trace and prior run retained;
responsible-layer extraction tests prove typed limitation and safe partial output.
Full source/test/runner diff reviewed, including unchanged old assertions. Red
fixed content proof reproduced false limited=false for malformed paths/IDs/URLs:
3expected failures/32passed/1.34s. Final frozen fixed content owned1449 TERMINAL0,
269passed/44.77s,Ruff/23-file format; reverse owned34955 TERMINAL0,387passed/68.19s,
Ruff/20-file format. Native ASCII-escaped configuration tests prove409, exact two
ok native steps, SOURCE_UNVERIFIED and the entire prior run unchanged for four
malformed-text cases. Valid Unicode paths and sensitive-field exclusions survive.
No directory/frontend source changed, so their settled162/311 proofs were not
repeated. Independent combined scalar review remains pending actual Claude reset;
updated same-reviewer brief is claude-item-group-scalar-resume-review.md. Broader validation/custom resources,
URL reverse lookup/full matrix and native/mounted/product acceptance remain owed.

## B1 follow-up — Claude author, 2026-10-24 (tests ADDED, NOT RUN)

Independent review 69ee31da found B1: every dict rescanned its inherited
portalUrl with scalar_text, so a long valid declared base inherited by thousands
of small descendants caused quadratic synchronous character work that cooperative
asyncio budgets cannot interrupt. The same inherited string was also compared
(rstrip/lower) and passed to safe_url again for every item key. Correction in
extractor.py: a declared portalUrl is scalar-checked once at its own dict and
resolved once into a scope (configured Portal, another Portal's safe base, or
unusable); descendants inherit that resolved scope, never the raw text.
Comparison and safe_url rules are unchanged. A malformed declared base still sets
typed limited plus the one fixed malformed note and an unusable scope, and the
references observed elsewhere, sensitive exclusions, depth/node/reference caps,
external-Portal notes and valid Unicode behave as before.

Added test_content.py regression against the real ReferenceExtractor: a ~1.9M
valid declared root base (unusable-length external, or the configured Portal with
trailing slashes) inherited by 9,000 child dicts within the body/node caps. The
module scalar_text and safe_url names are wrapped only to count characters and
then call the real validators; the test fails at once when inspected characters
exceed 3x the body plus slack, without timing or call-sequence assertions, and
checks the actual references, limitation and notes. Written by Claude with file
tools only; no command, test, formatter or runner was executed. Codex owns fixed
checks; independent B1 closure is pending. The 269 content / 410 reverse / 318
frontend proofs above describe the preceding tree only. Remaining (not part of
this patch): malformed service metadata URL ambiguity in forward dependencies,
overcautious malformed-base refusal, metadata-deadline/session-end
classification, native body-401 contract, cancelled/interrupted summary asymmetry.
