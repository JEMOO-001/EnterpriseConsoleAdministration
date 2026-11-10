# Reverse-reference lookup design — not dispatched, no implementation yet

Use a NEW exact Opus5.5 High first-party signed-in Claude Code READ-ONLY session
after the queued gateway/catalogue, metadata and dependency-sharing reviews are
settled. Inspect current continuation/owned work; no duplicate writer or edits
during a relay read-only fingerprint. Return a complete design stdout report,
not a plan artifact. Codex will challenge the design before implementation.

Goal: a real usable answer to "where is this item/layer used?" in the Console,
covering common app/map JSON references plus truthful coverage and freshness.
Current forward inspection is25nodes/80edges/depth3/20s and is not a reverse index.
Do not disguise another forward traversal or the newest20candidate scan as a
complete organization index. Current metadata-presence and broad-sharing checks
are narrow slices, not complete step8. Preserve them.

Approved remaining-work source boundary; minimal design manifest:
- AGENTS.md, relevant docs/ai-guidance/Development-Instructions.md and Security-Checks.md,
  DESIGN.md, full-spec sections7/10/12/13/14/18 and roadmap step8
- backend/app/content/{service,extractor,models,metadata}.py
- backend/app/dependencies/{service,sharing}.py; api/content.py
- backend/app/clients/{sharing,endpoints,observer}.py
- backend/app/auth/{connections,store}.py and api/dependencies.py for identity lifetime
- backend/app/operations/{records,runtime,jobs,job_store,worker,catalog,traces}.py
  only task-relevant lifecycle/ownership/retention pieces
- backend/app/storage/{schema,database}.py and needed existing inventory snapshots/
  collector patterns; existing Alembic revisions for migration naming/contract only
- backend/tests/test_content.py, test_access.py, test_dependency_sharing.py,
  operations_support.py, test_jobs.py, test_storage.py and targeted trace/session
  cancellation helpers only where a proposed boundary actually needs them
- frontend/src/features/content/{ItemDetailPage,ItemPicker,ContentPage}.tsx where
  present; features/dependencies/{DependenciesPage,DependencyList,DependencySharing}.tsx
- frontend/src/api/{content,content-types,session-read}.ts, auth session-context,
  existing cache purge helper and tests/session-cache.test.ts
- scripts/backend.py current fixed slices, frontend/package.json

Do not read protected backend/tests/test_config.py, real environment/credentials,
runtime/customer/databases/logs/browser/session/profile/auth/ignored trees,
outside-workspace source or runtime artifacts. No edits, gates, live/native/host/
SQL connection or mutation, browser/server/fixture startup, commits, nested agent/
external transfer, paid/reset/API/account/model fallback. Use public primary docs
only for actual technical uncertainties; no source or private data in searches.

Load-bearing architecture constraints:
- OOP cohesive domain/client/repository services, thin FastAPI routes, small React
  components; existing exact Portal origin, GET/body/timeout/concurrency and current/
  final lease/trace checks remain. Never fetch an extracted URL, external Portal,
  resources/custom code or arbitrary endpoint. Persist no tokens, credentials,
  private raw bodies, search text or service URLs merely to build an index.
- Existing ReadServices are recreated per request. Storing state there cannot
  resume across requests. A shared global identity-unscoped cache is unacceptable.
- If scanning is long-running, durable progress must not imply a saved token or
  user impersonation. Consider operator-resumed bounded batches with durable
  provenance versus a real existing collector credential, and explain authority
  revalidation, session revocation/restart/clock/storage/cancellation behavior.
- Key retained data and jobs to canonical Portal and verified backend actor,
  never browser-supplied identity. A prior observation is not current visibility:
  decide how return paths recheck visibility/authority or strictly describe saved
  historical evidence without exposing private item titles/bodies from old access.
- Enumerating visible indexed candidates can miss hidden/unindexed/unsupported
  items and be unstable during changes. Report pages, eligible/inspected/failed/
  unknown/omitted counts and a concrete scope/time basis; empty matches never
  proves unused or safe to delete. Bound total storage/candidates/edges/requests/
  duration/parallelism/retries and show the next operator action when capped.
- Reuse ReferenceExtractor exactly or justify a narrowly compatible enhancement;
  record provenance (config path versus registered relationship) and supported
  direction. IDs alone do not establish service URL equivalence or live app use.
- API/UI must match selected item/context and reject malformed/partial/impossible
  evidence. Reuse existing cache purge families or explicitly extend purge tests.
  Clear loading/partial/error/unknown states and simple browsing/inspection controls.
  Main499.79kB is near the existing warning limit: use a logical lazy boundary,
  never raise the threshold or claim a UI mount that was not performed.

Public primary research already checked by Codex:
- https://developers.arcgis.com/rest/users-groups-and-items/related-items/
  documents GET, direction and registered relationship results, with owner/default-
  admin visibility limits. Current docs have newer paging/multiple-type forms;
  do not assume their exact11.4 wire without evidence.
- https://developers.arcgis.com/rest/users-groups-and-items/relationship-types/
  lists Map2Service, Map2App, Data2Map etc with distinct native origin/destination
  semantics; do not treat native relationship direction as dependency direction.
- https://developers.arcgis.com/python/latest/api-reference/arcgis.gis.toc.html
  documents Enterprise-only dependent_to/dependent_upon, but the public REST item/
  hierarchy pages do not document their exact wire. Do not invent a native path
  or conflate SDK availability with a verified11.4 REST contract.
- https://developers.arcgis.com/rest/users-groups-and-items/search-reference/
  is the existing candidate-search contract; native indexing and visibility limits
  still apply. No live endpoints were contacted in this research.

Report two realistic alternatives and choose the smallest that provides useful
incremental reverse lookup with safe authority, recoverable progress and honest
coverage. Give exact proposed file/API/model/storage/UI seams, request/retention
bounds, failure/counterexample cases and focused fixed-runner proof plan. Clearly
separate the immediately implementable capability from still-unfinished global
index/relatedItems/URL-impact/validation goals. Avoid speculative generic systems.
Return COMPLETE concise stdout report before the turn cap; no implementation yet.
