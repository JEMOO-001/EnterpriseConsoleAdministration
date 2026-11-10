# Gateway evidence: bounded design review

NEW read-only task, exact Opus5.5 High through signed-in first-party Claude Code.
Do not edit any Git-visible file or run gates/native/browser/server processes. The
controller will keep the whole visible tree frozen until your terminal report.
No paid/reset/API/extra credits, model/account fallback, runtime artifact reads or
nested source transfers. The broad remaining-work boundary is approved; no new
human permission is needed inside this task manifest.

## Minimal read manifest

Read only task-necessary portions of:

- AGENTS.md, DESIGN.md
- docs/ai-guidance/Development-Instructions.md and Security-Checks.md
- docs/Data About Idea/portal-console-full-spec.md sections3.1–3.3
- docs/gateway-observation-gap-review.md (controller findings)
- backend/app/inventory/{gateways,models,credentials,registry,projection,storage,collector,client}.py
- backend/app/clients/observer.py, backend/app/operations/catalog.py
- backend/tests/test_inventory_gateways.py and test_inventory_client.py
- backend/tests/test_inventory_api.py and test_inventory_collector.py if present
- frontend/src/api/inventory.ts
- frontend/src/features/inventory/{InventoryResources,InventoryObservation,InventoryPage}.tsx
- frontend/src/features/monitoring/SourceEvidence.tsx
- frontend/src/api/host-clock.ts (reuse exact time parsing only if needed)
- frontend/package.json, scripts/backend.py; existing frontend/tests/inventory* files

Task-necessary imported project source/guidance may be read, but no protected
backend/tests/test_config.py, .env/real secrets/credentials/runtime/customer/DB/log/
browser/profile/session/auth/ignored/outside-workspace source. No environment
network calls or process inventory. Public primary documentation only if necessary.
Missing named files are not an invitation to broad ignored-tree searches.

## Findings and outcome

IIS checkpoint is accepted/staged, no author/check active. Do not rework it. Gateway
inspector already has configured-host DNS, verified TLS and private inventory
retention. Existing Portal public health/sharing and performance phase probes must
be reused, not duplicated. This task targets honest DNS/TLS evidence and certificate
expiry for the ONE actually verified peer, not all environment certificate coverage.

Codex found:

1. DNS/connection OSError/TimeoutError currently sets Down although collection
 could not establish reachability. Correct semantic direction: Unknown/unavailable,
 retain fixed failure classification. A certificate-verification failure is concrete
 degraded TLS evidence, not proof IIS/application is down.
2. Frontend InventoryResources picks any healthy observation before an unknown one.
 A healthy DNS plus unknown TLS must not turn the gateway row green. Design a small
 gateway-scoped summary grounded in required evidence without changing unrelated
 service/catalog behavior. Retained old gateway rows need an honest policy too.
3. Certificate dates are loose string facts. Need reliable UTC expiry, observed-at
 semantics, exact <30day warning/<7day critical boundaries, unknown for invalid or
 missing dates, historical reads preserving check-time conclusions. Do not claim
 all certificates, import/rotation, revocation or chain coverage. No locale changes,
 verification weakening or retry to get unverified certificate dates. A successful
 stream without a verified SSL object must never be called healthy TLS evidence.
4. Timings start before shared admission and include queue wait; DNS rows count
 getaddrinfo rows, not distinct addresses. Fixed wording must be truthful. TLS may
 resolve again; do not associate it with an earlier DNS answer or fake atomic phases.
 Preserve4s/8s/1s bounds, admission, observer ordering, current/final session and
 resource cleanup. Review confirm/retain sequencing for late authority failures.

Compare two minimal designs: reuse facts plus an explicit certificate observation
versus a bounded typed optional gateway-evidence extension. Recommend one with
specific reasons (stored validation, UI ease, old-row compatibility, testability and
bundle weight); no speculative framework. Challenge the controller's assumptions
where source evidence differs. Give actual files/edit manifest, meaningful synthetic
test plan and existing approved gate runner/slices. No product edits or execution.

Current main bundle499.23kB: preserve logical lazy boundaries; do not raise warning
limits to hide growth. No dependencies or Vitest additions. Mounted verification
is denied, so mark it pending. Existing tests expecting Down must be intentionally
updated with reason and preserve observer/privacy/TLS/admission/close assertions.

Return a COMPLETE concise design/alternatives/evidence report through stdout,
including uncertainties and exact next implementation scope; do not write a report
artifact or claim implementation. Read-only session caps are not provider limits.
