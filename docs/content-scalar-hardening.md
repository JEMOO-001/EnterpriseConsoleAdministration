# Content native text projection hardening — Codex fallback, 2026-10-23

Implementer CODEX under the human fallback while Claude is ACTUALLY limited until
1:10am Cairo2026-10-24/22:10UTC2026-10-23. No early Claude dispatch, paid/provider/
account changes or artifact recovery. Directory fix is saved/staged with162/
259 local proof; this is a separate new delta and needs its own proof/review.

Concrete source issue: ContentService._item allows non-scalar title/type/owner/
tags, safe_url may keep a non-scalar URL path, and metadata presence may call a
malformed non-scalar value provided. These fields can cause JSON response encoding
failure or overstate usable presence. Required title/type/owner should retain safe
INVALID_RESPONSE refusal. Invalid optional tag entries should be omitted by the
existing projection filter; their presence check stays unknown rather than missing
or provided. Invalid optional URL stays None under existing safe_url semantics.
Non-scalar unexported metadata presence stays unknown. Valid Unicode scalar pairs,
existing blank/length/cap/URL stripping and native session/trace contracts persist.
No arbitrary body rewrite, new endpoint, fetch, write, UI or invented authority.

Now three real projection seams need the exact scalar predicate: directory,
item-sharing evidence and content. Consolidate the tiny predicate at existing
clients/sharing.py alongside safe_url, then import it at these concrete boundaries;
no new generic framework/class/module or change to raw JSON parsing. Keep native
malformed optional facts distinct from access denial/empty membership.

Minimal manifest: backend/app/clients/sharing.py, content/service.py/metadata.py,
directory/mapping.py, access/evidence.py; relevant current API/session boundaries
read only. backend/tests/test_content_metadata.py, test_content.py and existing
synthetic helpers/conftest (NEVER test_config.py); existing item-sharing/access/
directory regressions; scripts/backend.py content/reverse/directory targets only
where changed source is missing. docs/content-scalar-hardening.md and controller
records. Actual native ASCII-escaped JSON through real HTTP client/projection/API,
no httpx json= lone surrogate. Show required refusal, optional unknown, valid pairs
and no outside native fetch. Focused checks after source settles; unchanged UI
311/lint/format/types/build proof retained without repeat. Complete source/test/runner diffs are manually reviewed. Red proof before the fix:
fixed content slice3expected serialization failures/53passed/5.61s. Final fixed
checks on the consolidated source: content owned35715 TERMINAL0,264passed/49.72s,
Ruff/22-file format; directory owned95069 TERMINAL0,162passed/47.16s,Ruff/7-file
format; reverse owned33146 TERMINAL0,378passed/71.69s,Ruff/20-file format. These
slices overlap and are not a distinct-test total. All new metadata cases use actual
HTTP decoding and ASGI projection, assert one fixed native GET/no outside fetch,
and preserve every existing assertion. Frontend unchanged, so settled311/build
proof was not repeated. Independent acceptance remains pending actual Claude reset.
Resume SAME69ee31da under claude-item-group-scalar-resume-review.md for original
item-group corrections plus these directory/content deltas, on a frozen tree.

Subsequent reference-scalar-evidence-hardening.md adds typed incomplete coverage
for malformed configuration paths/IDs/URLs/Portal bases and preserves prior reverse
edges; its newer local proof is269content/44.77s and387reverse/68.19s. Directory
162/47.16s and frontend311/build are unchanged. All scalar deltas are included in
the prepared same-reviewer resume manifest, not independently accepted yet.

Broader auth/other projections and full content validation remain a separate audit
boundary; no claim that every possible native JSON string or reference is fixed.
Full roadmap/native/mounted/security/consolidated final acceptance remains owed.
