# Selected-hour investigation timeline

Current checkpoint: implemented and verified locally, authorized by the human's
"Let's go" on 2026-10-18. This extends the existing **Monitoring → Usage history →
Investigate this hour** view. It does not complete the full performance roadmap.

## Acceptance

- Keep the existing explicit **Collect hour evidence** action and current account,
  source, resource, UTC hour and optional history-boundary guards.
- Show the retained average response value as one whole-hour interval. Do not
  manufacture a response curve, request rate or within-hour measurements.
- Place returned Server warning/severe records, saved metric captures and private
  Console action records into separate five-minute lanes. Native event time,
  Console capture time and Console audit recording time remain distinct.
- A marked slot opens its matching records, oldest first with original UTC
  precision. Native metric sample timestamps remain separate, including samples
  outside the selected hour. Filters and pages operate locally without rereads.
- Preserve evidence gaps, truncation, unknown period coverage and unknown target
  association. Empty slots and temporally adjacent records do not establish health,
  absence of activity, an applied change or cause.
- Use semantic controls, keyboard-visible focus, bounded marker/table rendering
  and a horizontally scrollable timeline on narrow screens. Add no dependencies.
- Run full frontend tests/lint/format/types/build and independent source review.
  Mounted/browser verification remains unavailable under the recorded restriction;
  do not label source/synthetic proof as visual acceptance.

Backend/native behavior and storage are unchanged. The existing 3,554-test backend
proof belongs to the prior checkpoint; it is not a newly executed gate here.

## Using the view

Open **Monitoring → Usage history**, choose a visible Server report/resource and
a completed UTC hour, then select **Collect hour evidence**. The optional metric
source still comes from your currently granted host/database catalog. Existing
setup, retention and visibility requirements continue to apply.

The timeline shows one whole-hour response value and three independent record
lanes. The number on a marker is a count of returned records, not a request rate,
severity score or measure of source health. Every slot is half-open: its beginning
is included and its ending belongs to the next slot. The last slot ends at the
excluded hour boundary, including when that falls on the next UTC date.

Select a marker to show that five-minute window across the enabled evidence
types. Activate the selected marker again, or use **Show whole hour**, to remove
the time filter. Checkboxes include the
number of returned records in each entire lane. The matching count and table
reflect both the time window and enabled types. At most 25 detail records render
per page; **Previous records** and **Next records** browse the rest. These actions
do not collect new evidence. Original timestamps and database counter text remain
unchanged; native metric sample times can predate the capture hour. A missing or
unverified average says **Average not verified**, separate from an observed
ineligible interval. A genuine zero remains **0 s**.

Evidence gaps remain visible above the timeline even when a lane is hidden.
**Read times, evidence scope and retained average details** expands the original
read/coverage/baseline-boundary metadata. The existing Server trace link and saved
Console action status links remain read-only inspection routes. A reread hides
the prior result while collecting and remounts the local controls afterward;
changed selection/account evidence stays governed by the existing hook.

## Verification and limits

Full frontend gate passed 164 tests, including eight timeline cases: microsecond
slot edges, midnight rollover, original ordering, independent capture/native
sample axes, zero/exact counter values, filters/whole-hour selection, empty gaps and
maximum 880 returned records without expanding the 12-slot structure, average
certainty/zero labels and distinct empty-state guidance. Lint reported
zero warnings/errors; formatting, TypeScript and production build passed.
Main bundle 451.38 kB and usage-history 73.60 kB; no size warning or new dependency.

Independent local source review found no material issue in boundaries, counts,
filters, page clamping/reset, existing private-query ownership, certainty labels
or CSS/keyboard-control composition. Root adopted its optional audit wording
improvement. The explicitly approved 12-file Claude review and same-session debate
then found no demonstrated blocker and identified narrow label/toggle/alignment/
empty-state improvements. Codex implemented those, verified both 44px target
dimensions against the existing design statement and reran the complete frontend
gate. A local reviewer read the actual final edits and found no material issue.
Claude reviewed the frozen pre-fix copy, not the later root changes. No new backend
code required review. [Review scope, decisions and limits](hour-timeline-review.md).
This approval does not authorize the next capability.

The pure transformation tests and source review are not mounted React interaction,
pagination/reset-focus, screen-reader, tooltip or responsive visual proof. Those
browser checks remain pending under the recorded restriction. Real source and native 11.4 evidence
requirements are unchanged. The broader performance timeline still needs additional
request metrics, lifecycle/deployment/change sources and established associations
where available; no new causal verdict, continuous CPU/RAM curve, automatic alert
or administration action is implemented.
