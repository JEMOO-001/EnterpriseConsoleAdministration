# Fixed monitoring jobs and schedules

The collector screen supports `monitoring_collection` runs using the same native
Portal/Server readers as interactive monitoring. The verified owning account can
queue, cancel and retry jobs, or create, pause/resume and change durable schedules.
The existing worker coalesces missed occurrences and prevents duplicate dispatch
across workers. Collection continues after browser sign-out while the worker runs.

## Backend configuration

Configure the existing separate collector username/token/timezone-aware expiry
together. This identity must exactly match the owning Portal and case-sensitive
account. Never copy a browser session token. The worker verifies `community/self`
on every run and stops before source contact when identity or expiry is invalid.
Collector tokens are not persisted in jobs, schedules, traces or collections.

Set `CONSOLE_MONITORING_COLLECTION_PLANS` to a JSON list. Defaults are empty and
do not permit monitoring jobs. An example shape is:

```json
[
  {"kind": "logs", "source": "Portal", "window_seconds": 120, "level": "WARNING"},
  {"kind": "usage", "source": "hosting", "report_ref": "report-0123456789abcdef"}
]
```

The report reference above is illustrative. Use the actual opaque `report_ref`
returned by the signed-in existing-report catalog for the configured Server.
It is resolved again against that catalog; raw report names are not accepted.
Server sources require the existing exact configured public/admin registration
match before token exchange. At most eight selections are allowed, with one per
kind/source so the latest saved view remains unambiguous. Log windows span60–3600
seconds and collect WARNING/SEVERE levels. Optional report machine filters use
the existing bounded typed contract; no arbitrary destinations or SQL are accepted.

## Coverage and bounds

Each batch has a90-second read/storage budget inside the110-second worker bound.
Cancellation and lease checks surround native reads and storage. Completed private
collections can survive a later source timeout; the failed run reports only those
saved selections and does not claim complete coverage. Saved source coverage,
worker run completion and environment health remain separate facts.

Storage applies native-time warning/error90-day and raw-usage14-day retention,
the existing2MiB collection bound and per-account/Portal caps. Retention omissions
mark the saved selection and run incomplete. Repeated reports and log windows
can overlap; their counts must not be summed. Collection IDs identify retained
snapshots but the current UI links to the latest saved view, which later runs can
replace. These jobs do not yet collect privileged database/host sources or create
long-term metric rollups.

## Local verification

Root focused monitoring:152 tests passed. Independent scheduler cases proved
actual private collection after logout, pause/resume, restart persistence,
missed-run coalescing and one dispatch/job/collection/trace across competing workers.
Root regressions additionally prove retention omission cannot appear complete and
multiple reports for one source are rejected. Existing real session/client/worker/
migrated SQLite/storage boundaries were used; only external peers and clocks were
synthetic. Shared inventory identity regression:228 tests passed, with Ruff and
172-file formatting clean (including concurrent draft rollup files).
Frontend16 tests, lint/format, TypeScript and production build passed.

The actual synthetic browser queued a completed two-selection run and created a
paused120-second schedule. Desktop/mobile captures show ready controls and saved
coverage; mobile document/scroll width390 and form right edges374 stay within the
viewport. Fresh bounded source/capture review cleared the error-state fix. No
native Oracle/SQL Server, live Portal credentials, production deployment or
whole-roadmap completion is claimed. Consolidated full-product gates remain pending.

Related: [acceptance contract](monitoring-collector-acceptance.md),
[monitoring implementation](monitoring-increment.md) and
[database sources](database-metrics.md).
