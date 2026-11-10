# Reference display bounds

CODEX direct implementation, 2026-10-24. English communication and NO CLAUDE remain
the latest human instructions. This is local implementation and self-review.

## Behavior

Each current item-ID or URL match still exposes at most three distinct paths.
A new strict boolean paths_truncated is true when additional distinct matching
paths were actually observed. Its true value requires a confirmed match and a
full three-path display sample. Both existing lists show “Only the first three
observed paths are shown.” The flag does not count hidden references, expand the
walker budget or imply that all organization content has been checked.

The client projects an absent flag as false for older responses/adapters. It
refuses null, strings, numbers, true on an unknown match, or true with fewer than
three paths. No new request, retry, action or page progression is triggered.

Shared ContentService item projection keeps modified_ms only for native integers
in0..9007199254740991 inclusive. Invalid, negative, boolean, fractional, string,
or larger values remain unknown/null rather than being rounded or removing an
otherwise valid visible item. This applies to metadata reads, search results and
reference display using that service. The client already refuses unsafe numeric
wire values; that guard stays intact.

There is no storage/schema/index/cursor/retention change and no native mutation,
extra GET, external send, gate/budget increase or automatic replay. The selected
URL is still never contacted or persisted. N7 metadata/custom/noncomparison
address coverage and relatedItems transport remain separate unfinished work.

## Minimal source manifest

Production:
- backend/app/content/service.py
- backend/app/dependencies/reverse_models.py
- backend/app/dependencies/reverse_lookup.py
- backend/app/dependencies/reverse_url.py
- frontend/src/api/reverse-reference-types.ts
- frontend/src/api/reverse-references.ts
- frontend/src/features/dependencies/ReverseMatchList.tsx
- frontend/src/features/dependencies/ReverseUrlReferences.tsx

Synthetic tests: backend/tests/test_content.py, backend/tests/test_reverse_url.py,
frontend/tests/reverse-references.test.ts.
Read-only support: approved IndexPortal synthetic peer, extractor/models,
existing fixed runner/source guidance and qualified N8 review notes.
Protected test_config.py source, real data and runtime artifacts were not read.

## Proof

Backend RED owned67100/71d1b3 TERMINAL1:3failed/103passed/23.08s. Actual URL
responses omitted the flag for4/10 observed paths and retained9007199254740992.
The fixed runner stops after3 failures, before the shared timestamp matrix.
The item-ID assertions follow the first URL assertions, so they did not execute
as old-tree red cases. Their final green is not relabelled earlier red proof.

Client RED562125 TERMINAL1:381tests/380pass/1fail/1805.0789ms, missing projected
flag at the first item-ID assertion. That stops the test loop; later malformed
flags and URL variants are final-green only.

FINAL owned71399/6123f0 TERMINAL0:480backend/85.18s/Ruff23. Route cases check
both item-ID and URL3/4/10-path outputs, distinct bounded paths, positive matching
with unsafe metadata, unchanged saved index, fixed8GET URL reads, configured
synthetic host only and no target URL persistence. The native metadata matrix
covers zero, exact maximum, overflow/huge integer, negative, bool, float, string
and null without suppressing item identity/title.
Format991c31/reverse and bc4f4b/content exited0; the latter formats the changed
content test included in the existing reverse slice.

Frontend319960 TERMINAL0:381/1933.7264ms. Both report parsers cover true/false/
absent/malformed flags and exact safe-range metadata. Lintd42d36,
format9f2774 and types/build2487ff exited0: main497.04kB, lazyAlerts63.21kB,
reverse28.50kB, no warning.

Full changed production and synthetic test diffs were self-reviewed. No old
assertions changed. Older467reverse/82.52s and379frontend are historical for the
prior trees and overlap these slices; do not sum counts. Unchanged alert backend
195/104.58s is retained without rerunning settled gates.

Node does not mount React or prove layout/focus/keyboard/responsive behavior.
Independent review, mounted/native checks, consolidated verification and full
product/deployment acceptance remain pending. N8 is closed locally only.
