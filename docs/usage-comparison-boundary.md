# Limit a comparison to history after a known change

Implemented locally: focused248 backend tests,139 frontend tests, zero-warning lint,
formatting, TypeScript and production build passed. Independent backend/API/test,
frontend and route reviews are clear. Full backend3376 tests passed,13 environment
skips and one existing TestClient warning,419.82s; Ruff and339-file formatting passed.
Mounted React, date-input interaction, responsive/keyboard, new PostgreSQL predicate
execution and live11.4 verification remain pending.

When investigating a completed UTC hour, the optional **Compare only after a known
change (UTC)** field limits which earlier weekly hours can enter the comparison.
Use it when you know a restart, deployment, statistics reset or other relevant
change occurred. Leave it blank to use the existing twelve-week comparison.

The timestamp is your declared boundary. The Console does not independently verify
the event, its target, or service continuity. The selected hour must begin at or
after it. An earlier weekly hour is eligible only when its entire interval begins
at or after the boundary; a straddling hour is excluded, never split. Five eligible
complete hours are still required. Insufficient history remains unavailable.
For a recent change there may be fewer than five matching weekly hours; the
Console shows that shortage instead of using older measurements across the boundary.

The same choice applies to the primary hour collection and separate comparison or
log-context reads. It changes baseline membership only. The selected measurement,
Server log window, metric capture window and recorded logging-event window remain
the chosen hour. Editing the boundary hides the previous comparison, log-context
and combined-collection results. Separate capture and audit reads keep their own
unchanged hour selections.

The comparison and log-context endpoints accept optional `baseline_since` as an
aware timestamp, normalize offsets to UTC and retain microsecond precision. Responses
echo `baseline_since` and `boundary_basis` (`operator_declared` or `not_supplied`).
Excluded weekly slots have reason `before_declared_boundary`, with no measurement
or capture timestamp; their retained payloads are not read. The ordinary private
ownership, current native visibility, bounds, cancellation and retention policies
still apply. No schema migration, historical backfill or native edit is added.

This does not turn a retrospective capture into evidence available at that earlier
time. Report-definition, statistics-reset and service lifecycle continuity remain
unknown. Automatic lifecycle detection and recorded forward-probe cohorts are
separate unfinished work.
