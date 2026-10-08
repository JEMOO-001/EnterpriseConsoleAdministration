# Scheduled monitoring extension

This extends the existing Operate surface at `/jobs` and `/monitoring`; the
Evidence Workspace composition, DESIGN.md tokens and incumbent controls apply.
The user authorized autonomous implementation and one consolidated handoff, so
this extension has no additional visual direction or per-section approval gate.

An operator with the exact separately configured backend identity can queue
fixed log/report selections, add a paused or enabled schedule, change its
interval, pause/resume, cancel a run and inspect recorded steps. Each job uses
backend credentials, verifies the Portal identity again, and stores only private
projected snapshots. It never copies the browser token into a schedule.

The run screen must show configuration loading, unavailable/error states,
queued/running/cancelled/failed/succeeded runs and saved source coverage. A run
status is distinct from environment health. Missing source coverage or retention
omission cannot be called complete. Saved snapshots may overlap and counts must
not be summed. Links identify the latest saved view rather than promising that
an older collection ID can be opened.

Source choices are backend configuration: at most eight selections, one per
kind and source; usage requires a currently resolvable existing report reference.
The UI does not accept arbitrary URLs, report names, credentials or native SQL.
This extension does not yet schedule privileged database/host metrics or create
long-term rollups. Those are separate unfinished implementation work.

Verification: actual local worker/storage/HTTP-fixture cases must cover sign-out,
restart, schedule dispatch/coalescing, pause/resume, cancellation, identity/expiry
denial, source timeout and retained coverage. Inspect the actual synthetic `/jobs`
screen on desktop/mobile and its keyboard/form states in one batched round,
fix findings together and confirm at most once. No live Portal mutations or
external database contacts are required or authorized by this local extension.
