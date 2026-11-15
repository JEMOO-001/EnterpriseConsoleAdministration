# Monitoring and diagnosis — unified item investigation timeline, 2026-11-15

Item 2 work on the `muse` branch: the first backend unified investigation
timeline, plus a per-target filter for operation history. No live Portal run;
all proof is synthetic fixtures on migrated temporary SQLite with real
SessionStore/ASGI.

## What was missing (audit)

- The only timeline in the product was the frontend selected-hour lane view
  (`frontend/src/features/monitoring/hour-timeline.ts`): five-minute lanes for
  one hour, grouping server logs, metric captures and Console audit records.
  It is hour-scoped, not item-scoped, and has no backend assembly.
- Roadmap step 7 records "broader unified investigation timelines remain
  unfinished" and that "a unified causal investigation [is] not established".
- Alert evaluations are anchored to Portal/sharing health probes (anchor = a
  health-job id), not to items; incidents anchor to alert evaluations through
  member ids; maintenance windows and job-failure notices are Portal-wide.
  The only retained evidence that actually names an item is an operation
  trace step (`TraceStep.target`, a validated 32-hex item/group id).
- `GET /api/traces` could filter by status and operation only — there was no
  way to list Console actions that touched one item.

## What was added

### 1. Unified investigation timeline — `GET /api/investigations/{item_id}/timeline`

One chronological assembly for one 32-hex item over a bounded window
(`since`/`until` query params, aware UTC, `since < until <= now`, at most
7 days, starting within the last 30 days = trace retention).

Entry kinds, each with `kind`, `at`, `association`, `time_basis`, `ref_id`,
`summary` and kind-specific fields:

| kind | association | what it is |
|---|---|---|
| `console_trace_step` | `item_target` | Console trace step whose `target` is the item. The only item evidence. Placed at the step start; a step with no recorded start is placed at its trace start (`time_basis: trace_started_at`, noted in `limitations`). |
| `alert_evaluation` | `portal_wide` | Portal/sharing alert evaluation in the window (probe, outcome, decision). |
| `maintenance_window` | `portal_wide` | Maintenance change marker whose window overlaps the window (reason, action, window bounds). A window that does not overlap is excluded. |
| `job_failure` | `portal_wide` | Failed-job notice in the window (job kind, attempt, trace evidence). |
| `incident_record` | `via_alert_evaluation` | Operator incident record in the window whose members name an included alert evaluation. Incidents linked only to out-of-window evaluations are excluded. |

Rules the assembly keeps:

- One transaction, owner-scoped reads only; another operator's rows never appear.
- Per-source caps (50 trace steps, 25 each of evaluations / maintenance /
  job failures / incidents) and a 100-entry total cap; `limited: true` when
  a cap cut verified entries.
- Unverifiable retained records (bad payload, id/time mismatch) are excluded
  and reported with the fixed `limitations` note, never repaired or guessed.
- `limitations` always states that Portal-wide entries are not evidence
  about the item and do not establish a cause, and that per-source retention
  may have pruned older records.
- Entries sort by `(at, kind order, ref_id)`; `counts` per kind must match
  the returned entries (enforced by the response model).
- No schema change, no migration, no new dependency. No writes at all.

Files: `backend/app/monitoring/investigation_timeline_models.py`
(window validation, closed entry/response models),
`backend/app/monitoring/investigation_timeline.py` (repository window reads,
pure builder, service), `backend/app/api/investigations.py` (route),
`backend/app/operations/catalog.py` (`Operation.INVESTIGATION_TIMELINE` +
title), `backend/app/main.py` (router + input-error registration).

### 2. Trace history by target — `GET /api/traces?target=<32-hex id>`

Lists the signed-in operator's traces that have at least one step targeting
the item/group id. Combines with the existing status/operation filters.
Malformed target → 422 `INVALID_INPUT`; no target → unchanged behaviour.

Files: `backend/app/operations/trace_store.py`
(`TraceRepository.page` gains an optional `target`),
`backend/app/operations/traces.py` (thread-through),
`backend/app/api/operations.py` (query param + validation).

## API

```
GET /api/investigations/{item_id}/timeline?since=<UTC ISO>&until=<UTC ISO>
  200 InvestigationTimeline { item_id, since, until, entries[], counts{}, limited, limitations[], checked_at }
  403 no signed-in session
  404 malformed item id
  422 bad window (including naive datetimes, window > 7 days, until in the future, start older than 30 days)

GET /api/traces?target=<32-hex id>&status=&operation=&start=1&num=20
  200 TracesPage (as before, filtered to traces with a step targeting the id)
  422 malformed target
```

## Limits / what this does not do

- No Server log, metric-capture or usage-rollup evidence is in the timeline:
  none of it is associated with an item, and the codebase does not invent
  that association. A timeline entry is never a cause or a health verdict.
- No baseline comparison for host/database metric captures was added: the
  comparison module only covers Server usage rollups, and metric snapshots
  are independent observations whose values must not be summed or rated
  against each other without a defined comparable scalar. That remains open.
- No frontend: the maintainer owns the UI redesign; the endpoints above are the
  contract for it.
- No live Portal 11.4 run: `portal.example.com` is unreachable from this VM.
  Live verification needs the maintainer's localhost run (see below).

## Proof

```
cd backend && python -m pytest tests/test_investigation_timeline.py -q
10 passed in 19.40s
```

Covers: 403 without sign-in; 404 malformed item; 422 for empty, >7-day,
future and naive windows and duplicate params; empty timeline shape;
trace-step-only item evidence incl. trace-start fallback; Portal-wide
context joining with incident linkage (and exclusion of unlinked incidents
and non-overlapping maintenance windows); unverifiable payload exclusion;
other-operator isolation; 50-step cap with `limited`; traces `target`
filter (match, other item, malformed, unfiltered); window validator units.

Regression slices (same venv/pytest):
`test_traces.py test_jobs.py test_monitoring_api.py
test_monitoring_console_logs.py test_saved_health_alerts.py
test_incidents.py test_alert_maintenance.py test_job_notices.py` —
192 passed, 1 failed in 351.31s. The failure,
`test_jobs.py::test_job_time_budget_is_enforced`, is a pre-existing timing
flake, not a regression: it passes alone and as the whole `test_jobs.py`
file (28 passed) in this copy, and passes alone on the unmodified
`eca-muse` copy; it failed only once inside the 8-file combined run, and
the change touches no job execution, timeout or trace-write path.

Ruff: `ruff check` and `ruff format --check` clean on all changed files.

## Still needs the maintainer's live localhost run

1. Sign in, run any Console action that touches an item (e.g. a Share preview
   on the test map), then
   `GET /api/investigations/<item id>/timeline?since=<1h ago>&until=<now>`
   and confirm the trace step appears with `association: item_target`.
2. Confirm a Portal health alert evaluation (if one fires) appears as
   `portal_wide` context in the same window, and that `GET /api/traces?target=<item id>`
   lists the action's trace.
3. Nothing to clean up: the timeline reads only; no test objects are created
   by it, and the maintainer's test map/group were not touched.
