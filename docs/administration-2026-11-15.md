# Administration — item 5 (2026-11-15)

Backend logic + API only, on the `muse` branch. No Console UI was added; the maintainer
redesigns the UI later. No live Portal was contacted: every Portal fact below is
read from a signed-in session against the configured Portal, or from a saved
inventory run, and every test uses synthetic fixtures.

## What was added

### 1. Organization summary + identity providers (read-only)

- `GET /api/organization` — one signed-in `portals/self` read, projected to
  allowlisted fields only: `org_id`, `name`, `description`, `access`,
  `identity_provider`, plus `scope`, `checked_at`, `notes`.
- `GET /api/organization/identity-providers` — the same evidence as a list
  (zero or one entry in Portal 11.4, which reports a single `idp` object).
- The identity provider is `portals/self.idp` (`name`, `idpType`) exactly as
  Portal reports it. A missing or malformed `idp` stays unknown: the response
  says Portal did not report one to this identity, never "none is configured".
  Other missing fields stay `null` / `"unknown"`; nothing is invented.
- New traced read operations `directory.organization` and
  `directory.identity_providers` (same sign-in/CSRF/origin posture as the other
  directory reads). Files: `backend/app/directory/organization.py` (new),
  `backend/app/clients/directory.py`, `backend/app/directory/service.py`,
  `backend/app/directory/models.py`, `backend/app/api/directory.py`,
  `backend/app/operations/catalog.py`.

### 2. Licensing summary from the latest saved inventory run (read-only)

- `GET /api/administration/licensing` — reads the latest saved enterprise
  inventory snapshot for the signed-in operator (same ownership as
  `/api/inventory/latest`) and returns only its `licenses` catalog: the
  "License summary" facts (registered-member counts, license version) and the
  per-entitlement facts, with the catalog `complete` flag.
- When no inventory run has been saved, the status is `"not_collected"` and
  every count is absent, not zero. No live Portal read is made and no capacity
  or usability verdict is derived. File: `backend/app/api/administration.py`.

### 3. Webhooks — durable Console-side definitions, dry-run tests only

- `POST /api/webhooks` (201), `GET /api/webhooks`, `GET /api/webhooks/{id}`,
  `GET /api/webhooks/{id}/deliveries`, `POST /api/webhooks/{id}/test`,
  `DELETE /api/webhooks/{id}` (204). All are owner-scoped (Portal + exact
  signed-in username); another operator's ID answers 404 like an unknown one.
  Mutations need the session CSRF token and configured origin, like other
  Console changes.
- A definition has a name (1–128 chars), an HTTPS URL (no credentials, query,
  or fragment), and 1–5 unique events from `item.shared`, `item.unshared`,
  `certificate.expiring`, `alert.raised`, `organization.changed`. At most 20
  webhooks per operator.
- The signing secret is never stored and never returned: only its SHA-256
  digest is kept (`has_secret` in responses). No digest or secret is ever
  exported.
- `POST /{id}/test` builds the payload that *would* be sent for one event,
  stores it as a delivery with status `dry_run_not_sent`, and returns it.
  **No request is ever sent to the webhook URL and no Portal change is made.**
  At most 100 dry-run records per webhook are kept (oldest pruned first).
- Storage: migration `0029_administration_webhooks` adds `webhooks` and
  `webhook_deliveries` (owner columns, indexes, FK cascade on delete).
  Downgrade refuses while any webhook or governed-sharing duty rows exist.
  Files: `backend/app/administration/` (new package: `models.py`,
  `webhooks.py`), `backend/app/api/administration.py`,
  `backend/app/storage/schema.py`,
  `backend/migrations/versions/0029_administration_webhooks.py`.
- Because the head revision moved 0028 → 0029, the seven existing
  schema-version assertions in `test_alert_archives.py`,
  `test_alert_maintenance.py`, `test_alert_recovery.py`,
  `test_group_sharing_store.py`, `test_incidents.py`, `test_job_notices.py`,
  and `test_saved_health_alerts.py` were updated to `0029` (one token each;
  no behavior changed).

## API summary

| Method | Path | Auth |
| --- | --- | --- |
| GET | `/api/organization` | signed-in read |
| GET | `/api/organization/identity-providers` | signed-in read |
| GET | `/api/administration/licensing` | signed-in read |
| POST | `/api/webhooks` | CSRF change |
| GET | `/api/webhooks`, `/api/webhooks/{id}`, `/api/webhooks/{id}/deliveries` | signed-in read |
| POST | `/api/webhooks/{id}/test` | CSRF change |
| DELETE | `/api/webhooks/{id}` | CSRF change |

## Limits / what was deliberately NOT done

- No item/user/group/service change endpoint: Portal writes outside the
  governed sharing flow are not implemented. Admin changes to items, users,
  groups, or services remain read-only inspection through the existing
  directory/content/access endpoints, or a future validated-request flow.
- No organization-settings write: there is no Portal settings mutation here;
  the organization endpoint is read-only.
- No certificate inventory summary endpoint: certificates are already covered
  by the inventory `certificates` catalog and the saved-certificate-evidence
  API; no duplicate summary was added.
- No webhook delivery/sending: the URL is validated but never contacted.
  Sending needs a separate sender design (retry, timeout, signing, failure
  handling) and the maintainer's approval of a destination.
- No frontend: the endpoints are API-only for the maintainer's later UI redesign.
- No live Portal 11.4 verification: the `idp` field shape in `portals/self`
  and the license catalog contents still need the maintainer's live localhost run
  (see below).

## Tests

- `backend/tests/test_administration_organization.py` (5 tests) and
  `backend/tests/test_administration_webhooks.py` (7 tests): real app + ASGI,
  synthetic Portal, migrated temporary SQLite.
- Run: `12 passed` for the two new files; `229 passed` for those plus
  `test_directory.py`, `test_group_sharing_store.py`,
  `test_inventory_platform.py`; `6 passed` for the six targeted
  schema-head tests in the alert/incident/job-notice files.
- Ruff check and `ruff format --check` clean on all changed files.

## Still needs the maintainer's live localhost run

1. Sign in, open `GET /api/organization` and confirm the org name/id and the
   identity provider (name/type) match Portal; if Portal reports no `idp`,
   the endpoint must show the unknown note, not an invented provider.
2. Run an enterprise inventory collection, then check
   `GET /api/administration/licensing` against Portal's license page.
3. Create a webhook pointing at a test receiver, run its dry-run test, and
   confirm no request arrives at the receiver (delivery is recorded only).
