# Reverse batch/refresh unrelated timeout regression — tests only

Resume SAME AUTHORc3f9a879-22c2-4638-9a7a-bb151c37e4b3 exact Opus5.5 High through authorized signed-in first-party Claude Code. FILE READ/SEARCH/EDIT TOOLS ONLY: NO commands/pytest/build/formatter/commits/native/browser/server/fixture launch, artifact recovery or nested/external transfer. No competing writer/check at dispatch. Preserve all saved/staged checkpoints. Complete owned stdout report.

PHASE1 TESTS ONLY. Do NOT change production source yet. SAME independentf19/owned3923 terminal0 closed known-state mappings and old item-ID deadline guard, but found older batch/refresh paths missing the same own-deadline guard. Codex inspected current source and agrees. Codex will run the approved reverse slice to establish counterexamples, then resume you with a production-fix delta. No per-section human gate.

Minimal approved manifest: backend/tests/test_reverse_references_api.py (only edit this file now); dependencies/reverse_index.py/reverse_refresh.py/reverse_lookup.py/reverse_store.py/reverse_models.py and content/service.py read-only for exact paths; existing synthetic tests/operations_support.py and necessary isolated conftest helper declarations only; operations/catalog.py/traces.py, API reverse_references.py/dependencies.py and auth/connections.py/store.py only for concrete transaction/trace/session questions. scripts/backend.py approved reverse slice declaration read-only. Guidance AGENTS/Development/applicable Security; docs/reverse-state-deadline-independent-review-2026-10-24.md/reverse-lookup-deadline-hardening.md. NEVER protected backend/tests/test_config.py SOURCE, real env/secrets/credentials/runtime/customer/DB/log/browser/session/profile/auth data, ignored/outside-workspace or unrelated source.

Bug:
- ReverseIndexer._observe catches every bare TimeoutError. Before search selection it invents own-budget504; after verified page it returns BatchProgress and advance can commit fully observed sources/held cursor as successful page_partial although its own20s deadline never fired.
- ReverseSourceRefresher.refresh likewise changes unrelated TimeoutError into own-budget504; nothing is written but reason is false.
Use real existing ASGI app, SessionStore, migrated isolatedSQLite, IndexPortal/MockTransport. Do not mock repository/owner/clock/trace results or catch expected failure in a way that lets wrong200/504 pass.

Add bounded meaningful cases:
1. Unrelated bare TimeoutError from batch search phase must propagate through existing safe unexpected-error handling, unchanged entire saved run and raw sentinel never persisted.
2. Same from batch source/data phase AFTER at least one source fully observed must propagate and leave entire run/cursor/edges/retention/revision unchanged (no accidental partial commit). Coordinate deterministically with asyncio.Event, not sleep timing: an observing wrapper may await the real ContentService.source and signal completion, while the synthetic failing native source waits for it. Keep real content/native/trace/store behavior. If a simpler deterministic real boundary proves the same invariant, explain it.
3. Refresh raw TimeoutError during current metadata AND data phases must propagate, prior full run unchanged, raw sentinel absent from storage. Existing indexed-source setup and fixed trace authority remain.
4. Genuine own deadline before batch verified-page selection and during refresh still return safe504 TIMEOUT and preserve saved index. Use event-blocked native reads under shortened existing class deadlines; no wall-time assertions. Assert no follow-on/replay and retain genuine partial-batch/transient httpx timeout/lookup cases unchanged.

If redundant cases can be represented with parameterization, do so; no large helper/framework. Preserve every old assertion/fixture shape, including real partial commit+cursor-hold and transient httpx.ReadTimeout handling. New sentinel must not appear in response/persisted tables/trace summaries. Expose exact old behavior rather than changing expected classes to make a red pass. No privacy-unsafe error/target logging.

Report only added tests, exact intended counterexamples, preserved old assertions and tests NOT RUN; no green/red/count/independent acceptance claims. Codex owns red execution, full diff review, later fixed checks and SAMEf19 independent closure.
