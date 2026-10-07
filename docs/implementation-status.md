# Implementation status

## Foundation increment

Acceptance: documented architecture guidance; a runnable Windows development
setup; separate FastAPI and React apps; navigation covering the agreed product;
real read-only Portal health and Sharing API probes with bounded concurrency,
timeouts, TLS verification, ArcGIS error-body handling, and explicit Unknown states;
an API-backed overview and Health page; focused backend tests and frontend checks.

This increment does not implement authenticated administration, inventory,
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

## Ownership

| Boundary | Location | Responsibility |
|---|---|---|
| External communication | backend/app/clients | Read-only ArcGIS calls and interpretation |
| Health domain | backend/app/health | Models, aggregation, caching |
| API | backend/app/api | HTTP routes and dependencies |
| Runtime configuration | backend/app/core | Validated backend settings |
| Frontend data access | frontend/src/api | Typed Console API requests |
| Health lifecycle | frontend/src/features/health | Query hook and health components |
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
