# Directory Unicode scalar hardening — Codex fallback, 2026-10-23

Implementer: Codex using ordinary available usage after Claude actually reported
its session limit in owned65162 TERMINAL1. Reset1:10am Africa/Cairo2026-10-24,
22:10UTC2026-10-23; no Claude dispatch before it. Incomplete independent item-group
review session69ee31da-c4c7-4aa7-8ff5-127b6b1eb614 returned no findings report;
never infer acceptance from its39turns. Resume that same reviewer after reset on
an updated frozen manifest. Reverse B3 and section source reviews are accepted
locally; this is a new bounded correction, not full product completion.

Problem confirmed from source: directory mapping accepts a lone surrogate in
required group/user/member/role text or optional display/identifier fields. ASCII
escaped native JSON can carry that value, but the Console response cannot encode
it as UTF-8. Fix at the existing native directory projection boundary: required
text/privilege rows retain strict INVALID_RESPONSE refusal; optional identifier/
display facts retain None/unknown. Preserve valid Unicode astrals, existing blank/
length/truncation semantics, exact identity/membership and native session gates.
Do not repair a malformed username into another one or infer absence/denial.

Minimal local source manifest: backend/app/directory/mapping.py/models.py/service.py,
clients/directory.py/sharing.py for response path; backend/tests/test_directory.py
and necessary existing synthetic helpers/conftest (NEVER test_config.py); scripts/
backend.py directory-browse targets only. No new native endpoint/mutation/UI/cache/
dependency. Initial tests use actual app/session and native ASCII-escaped JSON to
prove encoding-safe behavior across required/optional paths and valid pairs.
Fixed runners only. No live/native/browser/server/fixture launch or artifact read.

Saved local proof: new actual-route tests first reproduced PydanticSerializationError
in group search/detail and user search (owned45434 TERMINAL1:3expected failures,
127passed/33.65s, stopped by existing maxfail3). Production guards now give safe
INVALID_RESPONSE for required text/privileges and None for optional facts. One
new valid-pair byte-literal typo was corrected without a product change; final
owned55663 TERMINAL0 directory slice162passed/38.80s, Ruff/7-file format clear.
Content/access shared-consumer rerun owned18951 TERMINAL0:259passed/43.62s,
Ruff/20-file format clear. Complete source/test/runner diff manually reviewed;
old assertions unchanged, ten meaningful native escaped-JSON cases added. Valid
1024-scalar astral group title and128-scalar profile display survive unchanged.
Frontend remains at311 regression/quality/build proof; no UI code changed or
settled frontend gate repeated. Independent directory/final group closure pending
actual Claude reset, not claimed from Codex self-review.

Subsequent content-scalar-hardening.md consolidates the exact predicate at
clients/sharing.py, shared by real directory/access/content consumers. Its new
source tree has directory162/47.16s, content264/49.72s and reverse378/71.69s local
proof. Earlier162/38.80s and259/43.62s figures above remain historical snapshots.

Separate broader raw-configuration/reference-path and other JSON projection checks remain
a known audit follow-up, not silently included or claimed fixed by directory work.
No new sharing-control feature is implemented here. After source settles run the
changed directory slice; existing311frontend build/tests need no repeat if UI
unchanged. Record honest proof and stage without a commit. All prior checkpoints,
source/tool/privacy/credit denials and native/mounted limits persist.

## Follow-up — Claude author, 2026-10-24 (tests ADDED, NOT RUN)

The existing optional-profile test now also covers the actual MAX_DISPLAY=256
Unicode scalar boundary through native ASCII-escaped JSON (escaped surrogate pairs
are asserted in the raw bytes): 256 astral characters survive unchanged, and 257
are cut to 255 plus a horizontal ellipsis. The malformed case and the 128-pair case
above are kept with every old assertion. The directory-browse quality targets now
include app/clients/sharing.py, because directory mapping consumes its
scalar_text directly; test selection and other slices are unchanged. Written by
Claude with file tools only; no command, test, formatter or runner was executed.
The 162 directory proof above describes the preceding tree; Codex owns the fixed
checks, and independent closure is pending.
