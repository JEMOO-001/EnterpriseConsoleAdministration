# Implementation status

## Foundation increment

Acceptance: documented architecture guidance; a runnable Windows development
setup; separate FastAPI and React apps; navigation covering the agreed product;
real read-only Portal health and Sharing API probes with bounded concurrency,
timeouts, TLS verification, ArcGIS error-body handling, and explicit Unknown states;
an API-backed overview and Health page; focused backend tests and frontend checks.

The foundation increment did not implement authenticated administration, inventory,
dependency extraction, user-access testing, database persistence, workers, alerts,
or full Enterprise diagnosis. Those remain part of the product roadmap.

Verified on 2026-10-07: 31 backend tests, backend lint/formatting, frontend
lint/type checking/production build, and both dependency audits passed. Real
read-only Portal Health and Sharing API probes returned expected HTTP 200 JSON
responses from the Windows Console host. These are endpoint observations only.

Manual refresh bypasses the normal 30-second cache after a five-second minimum
interval. Concurrent retries share one probe cycle. Malformed Sharing API field
values remain Unknown. Mobile table scrolling is contained within the results
region; its hidden column label is positioned relative to that scroller.

The independent finish review resolved the manual-refresh, Sharing-response,
and mobile-overflow findings. The corrected desktop and mobile captures match
the implemented direction. This is approval of the bounded foundation only;
the remaining product capabilities stay Planned.

## Content, dependencies, and access increment

Acceptance: working Content & Apps search with query, owner, type, sharing filters,
pagination, and safe item details; bounded common item-data dependency extraction;
public sharing restriction and named-user prerequisite reports; explicit visibility,
unknown states, and recovery; organized OOP backend services and small React
components; regression tests, desktop/mobile verification, updated design and
security documentation, and a local checkpoint.

Implemented read-only endpoints: `/api/content`, `/api/content/{item_id}`,
`/api/dependencies/{item_id}`, and `/api/access/{item_id}`. All item IDs, search
parameters, and depth inputs are validated. ArcGIS HTTP-200 error bodies are
errors, malformed search responses are not presented as empty successes, and
pagination must advance. The UI uses 20-item pages and asks for narrower filters
at the 10,000-start limit.

Content reads use a fixed HTTPS Portal origin, verified TLS, no redirects, a
four-request semaphore, and a 2 MB response limit. An optional `SecretStr` token
is sent through the Esri authorization header only. Raw configuration, descriptions,
credentials, URL query strings, and external error details are not returned to
the frontend. Public health probes remain independent of that token.

Dependencies preserve cycles, duplicate relationships, JSON reference paths,
missing metadata, and unverified URLs. Limits: depth 3, 25 nodes, 80 edges, and
20 seconds including queue time, with explicit partial-result warnings. External
services, custom code, resources, relatedItems, reverse dependencies, and a full
organization graph remain outside scope. Access traces show one shortest path
per node; the dependency report retains every extracted edge within its bounds.

Public access restrictions follow observed sharing metadata. Named-user reports
show prerequisites only; username entry is not a user session. Group membership,
account state, service permissions, and effective access are not tested. Every
report retains `effective_access_tested=false`. Request access logging is disabled
by the startup helper so investigation usernames are not stored in server logs.

Verification on 2026-10-07: 64 backend tests passed, backend lint/formatting and
frontend lint/format/type-check/production build passed. Live anonymous search
returned zero visible indexed items. This is not proof of an empty Portal.
An isolated synthetic UI fixture verified mixed application references, a cycle,
unavailable metadata, external URLs, and public/named-user findings without
contacting the target Portal. Desktop and mobile navigation/report layouts were
inspected. Dependencies did not change; the foundation's clean dependency audits
remain the latest dependency audit evidence.

The independent finish verdict is Ship for this bounded localhost-only increment
(17/20 quality matrix), with no material finding left open. The review corrected
desktop form help wrapping, mobile evidence headings,
the unavailable-state label, path wording, and request-log privacy. The current
three sections are marked Read only; administration, sign-in, membership-aware
user checks, performance, server/data-store probes, and durable operations stay
Planned.

## Ownership

| Boundary | Location | Responsibility |
|---|---|---|
| External communication | backend/app/clients | Read-only ArcGIS calls and interpretation |
| Health domain | backend/app/health | Models, aggregation, caching |
| Content domain | backend/app/content | Search, safe item details, reference extraction |
| Dependency domain | backend/app/dependencies | Bounded graph traversal and paths |
| Access domain | backend/app/access | Sharing findings and explicit access limits |
| API | backend/app/api | HTTP routes and dependencies |
| Runtime configuration | backend/app/core | Validated backend settings |
| Frontend data access | frontend/src/api | Typed Console API requests |
| Health lifecycle | frontend/src/features/health | Query hook and health components |
| Content and investigation UI | frontend/src/features/content, dependencies, access | Filters, details, evidence lists, sharing reports |
| Navigation and layout | frontend/src/layout | Shared application shell |
| Feature catalog | frontend/src/config | Sections and honest readiness status |

## Overview surface

Mode: Operate. The first viewport must show the current observed status, the scope
of checks, an endpoint results table, and a clear connection recovery action.
Use English product labels initially, consistent with the ArcGIS terminology in
the specification. Arabic localization remains open.

## Direction contract

THESIS: An evidence-first operator workspace where observed endpoint results and
unconnected capabilities are immediately distinguishable.

OWN-WORLD: White work surface, slate navigation, blue action color, restrained
semantic status colors, Segoe UI, consistent small icons and thin table rules.

STORY: Identify what was checked, inspect its evidence, navigate to the responsible
section, and connect the remaining environment as later increments arrive.

FIRST VIEWPORT: Persistent navigation at left, environment and read-only indicator
above the workspace, a compact status summary and refresh action, an endpoint
table, then coverage and next-step information. On mobile, navigation opens as a
drawer with the same task order.

FORM: Direct implementation of the authorized administration workspace. The
Impeccable launcher is unavailable under the shell allowlist; no concept seed or
standing workflow preference is recorded. No generated raster assets are needed.

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish
review, the verdict, DESIGN.md, and every shipping raster carrying its provenance.
