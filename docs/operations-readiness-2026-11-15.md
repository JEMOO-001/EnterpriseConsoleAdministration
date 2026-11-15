# Operations readiness — 2026-11-15

Item 6 (operations and readiness, roadmap 12/13) as far as it can go without a live
Windows run: an API Explorer catalog, a deployment readiness report, and hash-only
configuration drift checks. Backend logic + API only; no UI was added (the maintainer redesigns
the UI himself). No live Portal was contacted; all tests use synthetic fixtures.

## What was added

### 1. API Explorer — `GET /api/operations/catalog` (signed-in read)

Exports the registered operation catalog from the application's own routes:
operation id, fixed title, kind (`read` / `mutation` / `job`), HTTP methods, path, and
the authentication required (`Signed-in read.` or `Signed-in change; configured origin
and session CSRF token required.`). There are no roles beyond the signed-in operator.

- Read and job operations are found by route name (`name=Operation.X`).
- The eight mutation endpoints that name their trace explicitly inside the handler
  (group-sharing preview/apply/recovery, log-debug preview/apply/recheck, Data Store
  validation preview/apply) are mapped by their registered method + path instead;
  see `UNNAMED_MUTATION_ROUTES` in `backend/app/operations/explorer.py`. If one of
  those routes disappears the entry is still listed with no method/path, never silently
  dropped.
- Job kinds (`jobs.*`) run through `POST /api/jobs`, not a route of their own.
- FastAPI defers included routers, so the export walks `effective_candidates()`; it
  never lists an operation the Console does not serve.

### 2. Deployment readiness — `GET /api/operations/readiness` (signed-in read)

One report aggregating checks that already exist, with `overall` of `ready`,
`attention`, `not_ready`, or `unknown`:

| Check | Source |
|---|---|
| `storage` | Self-health: operation storage available or not |
| `migrations` | Schema revision applied (storage reports available only at the migration head) |
| `worker` | Self-health: background worker running / stopped / unknown |
| `configuration` | Startup-validated Settings: Portal URL, expected ArcGIS 11.4, target OS |
| `grants` | Grant counts only (group sharing, temporary logging, Data Store validation, host/database metric grants, collector identity configured or not) |
| `portal_health` | Last Portal health overview observed **in this process**; `unknown` until a health check has run — no live probe is made here |

Unknown is preserved wherever evidence is missing; nothing is guessed. No check
performs a live Portal request, a Windows operation, or a file backup.

### 3. Configuration drift — `POST /api/operations/config-snapshots` (signed-in change, 201) and `GET /api/operations/config-drift` (signed-in read)

- A snapshot stores one SHA-256 digest per configuration key, never a value.
  Secrets (portal token, database URL, collector token) never enter the fingerprint;
  only whether one is configured. List settings contribute only their length, so
  grant contents and target details stay out of storage.
- The drift report names only `changed_keys` / `added_keys` / `removed_keys`, plus
  `status` (`unchanged`, `changed`, `no_snapshot`) and the snapshot id/time.
- Snapshots are private to the recording operator (same Portal + username scoping as
  other operation records); at most 10 per operator are retained.
- New table `config_snapshots`, migration `0029_config_snapshots` (down_revision
  `0028_group_sharing_actions`). The stored fingerprint is JSON text of key → digest.
  Downgrade drops the table; snapshots are diagnostics with no duties.

## API summary

- `GET /api/operations/catalog` — `OperationsCatalog{operations[], checked_at, scope}`
- `GET /api/operations/readiness` — `ReadinessReport{checked_at, overall, checks[], scope}`
- `POST /api/operations/config-snapshots` — `ConfigSnapshot{id, actor, created_at, key_count}`
- `GET /api/operations/config-drift` — `ConfigDriftReport{checked_at, status, snapshot_id, snapshot_at, changed_keys, added_keys, removed_keys, key_count, scope}`

All four need a signed-in session; the snapshot POST additionally needs the configured
origin and the session CSRF token. Anonymous calls get 403 `SIGN_IN_REQUIRED`.

## Limits / what was deliberately NOT done

- **No backup manifest service.** A manifest without a backup producer would record
  nothing real; the actual backup procedure (what to copy on the maintainer's Windows PC, where
  it lands, how often) still needs to be defined with him, then a manifest can record
  it. The readiness report therefore has no `backups` check rather than a permanent
  unknown.
- **No controlled Windows operations / restarts.** The Windows agent (`backend/app/agent`)
  already exists as a single authenticated telemetry read; no new Windows operation was
  added, and nothing here executes, restarts, or touches the host. Any future
  controlled operation must follow the existing allowlisted, dry-run-first pattern.
- **No UI.** Endpoints only; the maintainer redesigns the Console UI himself.
- **No migration beyond 0029**, no new dependencies, no schema change other than the
  one new table. `main` untouched; everything is in the `muse` working copy.
- `scripts/backend.py` gained a `check --slice operations-readiness` slice (and the
  matching ruff targets / pytest patterns). The file itself was not reformatted: it
  has pre-existing format drift against this ruff version, so only the added lines
  follow its existing style.

## Verification (this Linux VM, synthetic fixtures only)

- `pytest tests/test_operations_readiness.py -q` — **10 passed**.
- Slice run `pytest tests/test_operations_readiness.py tests/test_storage.py
  tests/test_health.py tests/test_jobs.py tests/test_traces.py -q` — **102 passed,
  1 failed**: `test_health.py::test_api_uses_injected_service_and_security_headers`
  fails with `httpx.InvalidURL: Invalid port: ':1]'`. It fails identically on the
  pristine `eca-muse` copy without these changes — a pre-existing sandbox failure
  (proxy environment variables break httpx URL parsing in that test), not a regression.
- `ruff check` and `ruff format --check` clean on all changed backend files.

## Still needs the maintainer's live localhost / Windows run

- `GET /api/operations/readiness` on his PC: confirm `portal_health` leaves `unknown`
  after a fresh start and turns `pass` after a health check, and that `worker` shows
  `running` (in tests it is `stopped` because the worker is disabled there, so the
  overall report is `attention` in tests).
- Record a config snapshot, change one `.env` value (e.g. a timeout), restart the
  backend, and confirm `GET /api/operations/config-drift` names exactly that key.
- Confirm the catalog at `/api/operations/catalog` lists the operations he uses, and
  that the new endpoints do not appear in the UI he is replacing.
