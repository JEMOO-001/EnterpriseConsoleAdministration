# Alerts expansion — 2026-11-15 (item 4, `muse` branch)

Three concrete gaps from the audit of `backend/app/alerts/`, `backend/app/api/alerts.py`,
`docs/implementation-status.md` and `docs/roadmap.md` (which listed "additional
sources/rules, dependency-aware dedupe, scheduling, synthetic notification adapters"
as unfinished). All work is backend logic + API only; no UI change, no live Portal
access, synthetic fixtures only in tests. Nothing is ever sent anywhere.

## 1. Dependency-aware alert dedupe

**Problem.** The two alert probes (`portal`, `sharing`) are evaluated from the same
`portal_health` job stream against the same Portal host. When the Portal was down,
both probes opened separate inbox alerts for one root cause.

**Rule.** `sharing` depends on `portal`. When a fresh `sharing` evaluation proposes
`opened` while the `portal` rule has an active alert whose opening evidence decision
is `down`, the sharing evaluation is recorded as a dependent duplicate:

- `deduplicated: true`, `dedupe_key: "portal:<root_alert_id>"`
  (one key per root alert; every dependent opening under it shares the key),
  `root_alert_id: <portal alert id>`, `suppressed: true`, `suppressed_by: "dedupe"`,
  `inbox: false`, `alert_id: <root alert id>`, `active_alert: null`.
- The history still records the evaluation (visible in `GET /api/alerts/history`
  and `GET /api/alerts/records/{preview_id}`), but no second inbox entry and no
  recorded notification are produced.
- The dedupe lasts while the root alert stays active. Once the portal recovers, a
  still-down sharing probe opens as its own alert with its own `active_alert`.
- A deduped opening creates no active alert on the sharing rule, so there is no
  spurious recovery for it; a genuine sharing alert opened before the portal went
  down still recovers normally. A portal-down / sharing-healthy evaluation stays
  `unchanged` and is never deduped.
- Precedence when several suppressions could apply: maintenance window, then
  dedupe, then quiet hours. A preview that disagrees with the recomputed
  suppression at apply time is refused (409), like a changed maintenance window.
- Incidents consume alert openings through `app/incidents/store.py::opening()`.
  A deduplicated evaluation is verified but is not its own opening, so
  `opening()` now skips it (instead of treating it as incoherent) and
  `GET /api/incidents/openings` lists only the root alert. An incident is
  opened on the root cause; the duplicate stays linked to it in alert history.
  `tests/test_incidents.py::test_group_note_and_operator_resolution_...` was
  updated to that behaviour (one root member instead of two).

## 2. Recurring quiet hours per rule

**Problem.** Only one-off maintenance windows (≤ 1 day, within 7 days) could suppress
notifications. There was no recurring schedule.

**What was added.** One UTC quiet-hours rule per probe, stored durably in the new
`alert_quiet_hours` table (migration `0029_alert_quiet_hours_notifications`):

- `QuietHoursRule`: `probe`, `days` (UTC weekdays, Monday 0 .. Sunday 6, 1–7 distinct),
  `starts_at` / `ends_at` (`HH:MM` UTC, must differ; end at/before start crosses
  midnight into the next day), `revision` (compare-and-swap, 0–200), `updated_at`.
- Set/clear go through the usual preview → explicit-confirm apply flow
  (2-minute ticket, kind `quiet_hours` in `alert_previews`, revision named from
  the rule read; a rule change between preview and apply refuses the apply).
  No request-history tables: the single-use ticket plus revision CAS is the
  replay guard, as for other single-write config changes.
- Enforcement: while a rule is active, an `opened`/`recovered` evaluation is
  recorded with `suppressed: true`, `suppressed_by: "quiet_hours"`, `inbox: false`.
  A suppressed opening still opens the alert (so it can recover later); only the
  inbox entry is withheld. The rule revision read at preview is stored on the
  preview/evaluation as `quiet_hours_revision`; a mismatch at apply refuses.
- `GET /api/alerts` shows the rule per probe (`rules[].quiet_hours`, null when unset).

**API** (`/api/alerts/quiet-hours/...`):

- `POST /quiet-hours/preview` (201) — body `QuietHoursRequest`
  (`probe`, `revision`, `action: "set" | "clear"`, `days`, `starts_at`, `ends_at`).
- `POST /quiet-hours/apply` — body `ApplyRequest` (`preview_id`, `confirm: true`).
- `GET /quiet-hours/previews/{id}` — applied/expired receipt.
- `GET /quiet-hours/{probe}` — current rule, 404 when none is set.

## 3. Notification adapter + recorded (dry-run) deliveries

**Problem.** `Evaluation.inbox` was only a boolean; there was no adapter interface
and no durable record of what notification an inbox evaluation was supposed to
produce.

**What was added.**

- `NotificationAdapter` protocol (`kind`, `deliver(record) -> Delivery`) and
  `RecordedAdapter` (`kind="recorded"`): a pure, dry-run adapter. `deliver()`
  computes the delivery record with no I/O. Every delivery has
  `status: "recorded"`, `destination: "recorded-only"`, and the detail
  "Dry-run record only. No external transport is configured and nothing was sent."
- One delivery is recorded, in the same transaction as the evaluation, for each
  inbox evaluation (`opened`/`recovered`, not suppressed, not deduped) in the new
  `alert_notification_deliveries` table (migration 0029). One row per evaluation
  per owner; pruned to the latest 100 per owner and 10,000 globally. Recording
  never blocks alerting: it happens only for evaluations that are already being
  saved, and a failed record rolls back with the evaluation.
- **API**: `GET /api/alerts/notifications` (paged, 20 per page, `start` 0–80) and
  `GET /api/alerts/notifications/{id}`. Owner-scoped like all alert reads.

## Files

- `backend/migrations/versions/0029_alert_quiet_hours_notifications.py` — new tables
  `alert_quiet_hours`, `alert_notification_deliveries`; downgrade refuses while any
  quiet-hours, delivery, sharing, or archive duty exists.
- `backend/app/storage/schema.py` — the two new tables.
- `backend/app/alerts/models.py` — `SuppressionReason`, `QuietHoursRule`,
  `dedupe_key_for()`, new fields on `Evaluation`/`Preview` (`suppressed_by`,
  `deduplicated`, `dedupe_key`, `root_alert_id`, `quiet_hours_revision`) and
  `quiet_hours` on `RuleState`. All new fields defaulted, so stored evaluations
  from before this change still validate (a legacy suppressed evaluation reads
  as a maintenance suppression).
- `backend/app/alerts/service.py` — `suppression()` (maintenance → dedupe →
  quiet hours), dedupe + quiet-hours evaluation in preview/apply, notification
  recording on inbox evaluations, quiet hours in `status()`.
- `backend/app/alerts/recovery.py` — `correlated()` invariants extended for the
  new suppression/dedupe shapes (legacy rows still accepted).
- `backend/app/incidents/store.py` — `opening()` skips verified dependent
  duplicates instead of treating them as incoherent openings.
- `backend/app/alerts/quiet_hours.py`, `quiet_hours_models.py`,
  `quiet_hours_store.py` — quiet-hours service, intents, repository, `is_quiet()`.
- `backend/app/alerts/notifications.py`, `notification_store.py` — adapter
  interface, `RecordedAdapter`, delivery models, service, bounded repository.
- `backend/app/api/alerts.py` — quiet-hours + notification endpoints.
- `backend/tests/test_alert_expansion.py` — 11 new tests (see below).
- Schema-head expectations in 7 existing test files moved `0028` → `0029`
  (the only change there; the `0028` module import in
  `test_group_sharing_store.py` is untouched).

## Tests

`cd backend && <venv>/python -m pytest tests/test_alert_expansion.py -q`
→ **11 passed** (dedupe under an active root, real opening after portal recovery,
unchanged-when-healthy guard, quiet-hours suppress/release/clear, quiet-hours
validation + stale revision, rule-change-between-preview-and-apply refusal,
notification list/record/owner privacy, 100-per-owner pruning, `is_quiet`
same-day/overnight spans, `RecordedAdapter` purity, schema head `0029`).

Regression slices (same command): `tests/test_saved_health_alerts.py`,
`tests/test_alert_recovery.py`, `tests/test_alert_maintenance.py`,
`tests/test_alert_archives.py` → **89 passed in 387.56s**.
`tests/test_job_notices.py`, `tests/test_certificate_notices.py`,
`tests/test_incidents.py`, `tests/test_notice_archives.py`,
`tests/test_alert_job_failures.py`, `tests/test_alert_certificates.py`,
`tests/test_job_notice_attempts.py`, `tests/test_incident_requests.py` →
**119 passed, 1 failed** on first run: the incidents opening test above, caused
by the intended dedupe behaviour (a dependent duplicate is no longer a separate
incident opening). After the `opening()` fix and the test update, the incidents
files re-run clean: `tests/test_incidents.py` +
`tests/test_incident_requests.py` → **32 passed in 41.19s**; the fixed test plus
the expansion file → **12 passed in 7.57s**.

## Limits / still to do

- Dedupe covers only the fixed `sharing` → `portal` dependency. Job-failure and
  certificate notices keep their own dedupe keys and are **not** deduped against
  health alerts, and quiet hours do **not** suppress job/certificate notices —
  only saved-health alert evaluations.
- Quiet hours are UTC only (the Console clock is UTC); there is no per-operator
  timezone, no defer-and-deliver-later (suppressed notifications are not queued),
  and no permanent audit table for quiet-hours changes — the current rule is
  readable via status/`GET /quiet-hours/{probe}` and the applied preview receipt
  survives a day in `alert_previews`.
- The recorded adapter is the only adapter. A real transport (email/webhook)
  would be a new adapter implementation behind `NotificationAdapter` plus an
  operator-configured destination; that needs the maintainer's explicit choice of
  destination and is deliberately not built here.
- No live run: Portal 11.4 verification, mounted Console checks, and a live
  localhost preview/apply against the maintainer's Console still need the maintainer (loopback is
  unreachable from here). The migration to `0029` also needs a live
  `migrate-on-start` run against his Console database before use.
