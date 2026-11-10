# Item-ID lookup deadline classification — Codex fallback

Implementer CODEX ordinary fallback during the actual Claude session limit until
22:10UTC2026-10-23. Bounded correction to the existing ReverseLookup only; the
saved URL-check checkpoint and all earlier staged work remain preserved.

Actual red owned64558 TERMINAL1: two target/source counterexamples failed while
407existing tests passed/74.71s. Bare TimeoutError entered the observation-deadline
branch without its own deadline expiring: target phase returned a misleading504
reason; source phase returned a misleading partial200 report. The narrow guard
now retains the asyncio.Timeout object and checks deadline.expired() before
handling deadline cancellation. Unrelated failures propagate through existing
safe failure/trace handling. Handled httpx timeouts through SharingError and
genuine cooperative deadline behavior remain separate.

Minimal source manifest: backend/app/dependencies/reverse_lookup.py; existing
test_reverse_references_api.py and its synthetic operations_support/IndexPortal/
isolatedSQLite fixtures; scripts/backend.py approved reverse-references slice.
Read-only integration as needed: clients/sharing.py, content/service.py,
reverse_models.py, reverse_store.py, operations/catalog.py/traces.py. No UI/native
API/schema/retention/index-write change planned. Exclude protected test_config.py
source, real env/secrets/runtime/customer/DB/log/browser/session/profile/auth data,
ignored/outside-workspace and unrelated source.

Two actual ASGI/mock-native cases inject unrelated TimeoutError in target and
source phases after building a real private index. They require that unexpected
exception to propagate without a partial lookup report or a false budget reason;
saved index must remain unchanged and raw failure text must not be persisted.
Existing real deadline partial/withheld-source test stays unchanged. A genuine
pre-selection deadline must retain the existing504 response.

Counterexample insertion initially matched three anchors and did not edit source;
an unnecessary unchanged baseline run owned83210 TERMINAL0 passed407/72.26s.
The unique insertion then established the actual red proof above. Fixed approved
runner only; no direct pytest, protected source read or runtime-artifact recovery.

Final owned84098 TERMINAL0:410passed/71.49s plus Ruff/23-file format. Three added
actual-route cases cover both unrelated phases, unchanged index/raw-error privacy,
and genuine pre-selection504. The existing true post-selection partial/withheld
test and all old assertions are unchanged. Complete exact source/test delta was
manually reviewed. No API/URL/UI/schema/index/retention/native-action changes.
Unchanged frontend318/1744.8339ms and quality/build/main496.64kB are retained
without repeating settled gates. The URL feature's407proof is historical where
superseded by this combined410slice; no counts are summed.

SAMEf19 independent closure after actual reset must include this new guard/test
delta as well as the explicit state-refusal trace mappings. Prior accepted B3/
section source closures remain for their original trees. No new independent,
mounted/native/full-product/consolidated acceptance is claimed.
