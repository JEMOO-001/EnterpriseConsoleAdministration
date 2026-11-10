# Item-group sharing review corrections — same Claude session

Resume a9702b6f-8fee-4c39-9655-fd0e29619471, exact Opus5.5 High through the
authorized signed-in first-party account. Your owned90545 TERMINAL0/54-turn file-
only review found no blocker but identified real bounded correctness/proof gaps.
Codex agrees with offline paused reads and semantic timeout/Unicode concerns.
Claude authors production/tests/runner/feature docs; Codex reviews every diff and
runs fixed checks. File tools ONLY, no commands/tests/build/formatter, commits,
live/native/browser/server/fixture work, artifact recovery or nested transfer.
Preserve older staged work; do not edit controller/continuation/status records.

Implement the smallest coherent correction:
1. Query networkMode always, retries/focus/reconnect refresh off, report visible
   only at fetchStatus idle with a verified signed-in session and no error.
   Paused/in-flight state must never display old group evidence or enable duplicate
   refresh. No polling/action replay. Use meaningful existing Node + QueryObserver/
   onlineManager tests through the actual API/query contract, no new test framework
   or source-text/mirror tests. If a tiny .ts query-options factory actually shared
   by the panel and tests is needed for this proof, that is allowed; avoid generic
   query infrastructure. Official semantics checked by Codex:
   https://tanstack.com/query/latest/docs/framework/react/guides/network-mode
   Online can resume a paused fetch regardless of refetchOnReconnect. Always
   avoids pause; retry false still required. Do not claim these mount the panel.
2. A dedicated ITEM_SHARING_TIMEOUT code for this service's own observation
   deadline should classify as ErrorClass.TIMEOUT, not generic network. Keep the
   timeout context and recognize its expiry; do not swallow unrelated TimeoutError.
   Preserve native transport and ended-session distinctions. Document a cooperative
   cancellation budget including request-slot/native/trace waits, with shielded
   trace drains/finalization potentially beyond it, not a hard15s wall response.
3. Align group-title validation across Python/backend and JS/client for Unicode
   scalar length and blank semantics. Prefer a narrow compatible rule without
   changing shared membership evidence behavior unnecessarily. Show the chosen
   rule and tests for astral titles at the1024-codepoint boundary, FEFF and Python
   whitespace/control cases. Preserve bidi/plain-text/local-ID safety and caps.
4. Strengthen actual-route tests: anonymous exactly403/SIGN_IN_REQUIRED/no native
   read; native groups401/498 produces whole-response401, never unavailable;
   metadata deadline504 causes no groups GET. Assert content.sharing trace operation,
   two fixed steps on success, interrupted deadline step and durable completion/
   session withholding as appropriate. Reuse synthetic helpers and real existing
   tracing/session boundaries; don't fake away behavior under test.
5. Add existing test_traces.py and test_trace_cancellation.py to content-browse
   fixed check slice, retaining every existing test/target. Scoped new trace/error
   source targets belong in that slice. Add content.sharing human label to the
   existing frontend operations formatter and move ItemDetailPage React import to
   the normal import area if a tiny scoped cleanup suffices.

Manifest: backend/app/content/sharing.py, models.py; access/evidence.py and
directory/mapping.py only for concrete title-rule questions; clients/access.py,
clients/sharing.py, api/content.py, api/dependencies.py, auth/connections.py;
operations/catalog.py, trace modules only when a concrete test question needs
them; backend/tests/test_content_sharing.py, test_traces.py,
test_trace_cancellation.py, tests/operations_support.py and necessary existing
synthetic helpers/conftest; scripts/backend.py content-browse slice only.
Frontend api/item-sharing.ts, session-read.ts, content-types.ts;
features/content/ItemSharingPanel.tsx, ItemDetailPage.tsx, optional new bounded
item-sharing-query.ts; features/auth/session-cache.ts and AuthProvider.tsx only
to trace actual purge wiring; features/operations/format.ts; frontend/tests/
item-sharing.test.ts, session-cache.test.ts and a focused new query test if needed;
docs/item-group-sharing.md only for feature docs. Read relevant AGENTS/Development/
Security/DESIGN and package declarations; no dependency changes/install.

Exclude protected backend/tests/test_config.py, real env/secrets/credentials,
runtime/customer/DB/log/browser/session/profile/auth data, ignored trees and
outside-workspace source. All is inside the approved remaining-work source scope.
Challenge unsupported suggestions with evidence before broadening. Keep unknown
access/ACL claims, signed-in private cache cancellation, exact selected ID and
false sharing_complete/effective_access_tested fields. No sharing writer.

Return COMPLETE owned stdout: design alternatives/chosen rationale, every changed
file, existing-test assertion changes and why, meaningful new proof, remaining
mounted/native limits, NO COMMANDS RUN. Do not update controller review records or
claim green checks; Codex owns them.
