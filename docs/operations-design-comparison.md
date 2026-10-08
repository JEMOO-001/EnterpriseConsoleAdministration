# Operations design comparison

Comparison date: 2026-10-08. Scope: roadmap step 4 operation history, trace
details, collector jobs, schedules, and Console storage/worker health.

The finished surfaces extend the incumbent **Evidence Workspace** in Operate
mode. They retain white work surfaces, the pale canvas, slate navigation, blue
actions, compact Segoe UI typography, thin rules, and contained evidence tables.
The new work changes the task content and composition while preserving that
visual system. It does not establish a new identity or a new universal page
template.

## Authority and scope

[DESIGN.md](../DESIGN.md) remains the normative design-token source.
[The existing sidecar](../.impeccable/design.json) remains its historical
specimen and metadata snapshot. Both files were preserved; the scoped Git diff
for them was empty during this comparison.

There was no approved visual comparison image or instruction to replace the
incumbent identity. The comparison therefore uses the existing design source,
shared components, and saved captures of the finished operations UI. The
acceptance boundary is [operations-acceptance.md](operations-acceptance.md);
implemented capability and verification limits belong to
[operations-increment.md](operations-increment.md). Whole Enterprise
administration remains the product scope; these screens expose the implemented
Console records and public health collector.

## Comparison with the incumbent

| Area | Incumbent grammar retained | Operations expression |
| --- | --- | --- |
| Application shell | Slate task navigation, environment/account bar, pale workspace, existing page-title hierarchy | Operation history joins the existing navigation. History and Collectors reuse the directory section tabs. |
| History | Labeled content filters, blue submit action, white ruled table, secondary refresh and pagination actions | Status and operation filters precede the verified account's records. Each row links to a trace and shows its status, start, duration, and step count. Scope, read time, and the Console-request limitation remain adjacent. |
| Trace summary | Bordered white report surface, compact headings, ruled definition lists, restrained status treatment | Actor, identifiers, timestamps, duration, and step count form a scannable record before the detailed evidence. |
| Recorded steps | Ordered evidence, fixed markers beside flexible text, readable findings and next steps, pale limitations panel | Numbered markers establish request order. Each step shows measured timing and available request/error facts, followed by classified recovery guidance. |
| Storage and worker | The existing settings/report label-value language and explicit Unknown states | Storage availability, worker state, account-scoped queue counts, and last outcomes appear together. Unavailable storage uses Unknown counts rather than implying zero work. |
| Collector runs | Ruled lists, existing primary/secondary actions, native evidence disclosure, the existing endpoint probe table | A primary action queues a collection. Refresh, cancellation, and retry as a new run use secondary actions. Collected observations remain separate from the run status. |
| Schedules | Native labeled fields, existing control borders and radii, neutral state labels, blue creation action | The interval field and explicit enabled checkbox create a schedule. Save interval and pause/enable actions sit with the corresponding schedule and its dispatch timestamps. |
| Empty and unavailable states | Bordered white empty panels, red request alerts, explicit recovery directions | Empty own records, a sign-in requirement, and unreadable storage are separate presentations with different next actions. |

The new stylesheet reuses the shared surface, text, border, accent, and radius
variables. It adds no color primitives, font family, shadow vocabulary, or raster
assets. Panel corners and control shapes remain within the incumbent vocabulary.
The numbered step marker uses the existing compact control shape and the same
small marker scale already used by access evidence.

Run status and observed environment health intentionally have separate meanings.
Operation labels use the existing semantic color pairs: Completed is green,
Failed is red, Running and Interrupted are amber, and Queued, Cancelled, and
Skipped are neutral. The text carries the meaning. The reused probe table keeps
its health labels and dots. A completed collection can contain degraded health;
the captures show that distinction explicitly. A failed collection can also retain
completed checks beside Unknown observations.

## Layout and responsive behavior

The history table extends the existing contained-table pattern with a local
minimum width of 750px. Narrow viewports keep its readable columns inside the
table's scrolling region. This is a surface-specific width, not a replacement
for the incumbent endpoint or content-table sizes.

Trace and worker facts use two columns on wide screens, one column at 1000px
and below, and stacked label/value rows at the existing 800px drawer breakpoint.
At that drawer breakpoint the record padding reduces, step spacing tightens,
the collector-start action fills the available row, and existing schedule
controls stack. Long identifiers, request names, messages, and evidence wrap.
History filters and pagination inherit the existing responsive content patterns.

The saved desktop, 390px mobile, and 643px captures show the same information
hierarchy across those arrangements. The collector page remains a sequence of
storage/worker facts, collector action, runs, and schedules; it does not copy the
Overview's summary composition into a mandatory application template.

## State and interaction evidence

The inspected source uses persistent form labels, native selects and number
inputs, table captions and scoped column headings, named navigation/sections,
ordered step lists, native observation disclosure, and the shared visible focus
treatment. Loading uses a status region; request failures use an alert. The
shared spinner respects reduced-motion preferences. Busy actions are disabled,
and a failed read with prior data identifies those records as the last successful
read.

Operations routes reuse the existing verified-session recovery boundary, then
require an authenticated account for private history and controls. The saved
anonymous capture shows a sign-in panel rather than another account's records.
The separate reader capture shows zero own runs and no configured schedules.
The storage-outage capture shows unavailable storage/worker facts, Unknown queue
counts, and request alerts instead of an empty collection result.

This comparison checked the resulting source and static saved images. It did
not rerun keyboard interaction, browser workflows, tests, or the build, and did
not sample live computed styles. Those functional checks and the consolidated
verification belong to the increment's review record. No detector pass is
claimed for the unavailable Impeccable detector.

## Evidence inspected

Source inspection covered:

- `DESIGN.md`, `.impeccable/design.json`, `PRODUCT.md`, and the operations
  acceptance/increment documents.
- `frontend/src/features/operations`, including history, details, steps, run and
  schedule controls, storage/worker facts, state handling, and session/query
  boundaries; routing in `frontend/src/App.tsx`.
- `frontend/src/styles/operations.css` and the incumbent shared token, global,
  console, content, and directory styles.
- Reused page-heading, status, endpoint-table, directory-navigation, filter,
  pagination, empty-state, and limitations patterns evidenced by those sources.

All ten existing captures were opened for this comparison. They are local
synthetic fixture evidence, not live Portal observations or shipped raster assets.
Their directory is
`C:/Users/RTX/.codex/visualizations/2026/10/07/01a1163d-1034-7610-b0fb-b929ec5e8239/`.

| Saved capture | Evidence |
| --- | --- |
| `operations-history-desktop.png` | Desktop shell, filters, history rows, scope, and pagination |
| `operations-history-mobile.png` | Stacked filters and contained history evidence |
| `operations-trace-desktop.png` | Summary facts, ordered steps, classified failure, and limitations |
| `operations-trace-user-643.png` | Summary and evidence at the user's 643px width |
| `operations-trace-mobile.png` | Stacked facts, wrapped request/error evidence, and recovery guidance |
| `operations-jobs-desktop.png` | Storage/worker facts, runs, collected checks, and schedule controls |
| `operations-jobs-mobile.png` | The same collector hierarchy and responsive controls |
| `operations-reader-empty-user-643.png` | A separate account's empty runs and schedules |
| `operations-anonymous-mobile.png` | Explicit sign-in requirement for private operations |
| `operations-storage-unavailable-mobile.png` | Unavailable storage, Unknown counts, and readable request alerts |

## Historical artifact coverage

The existing sidecar is dated `2026-10-07T17:29:21Z`. Its extraction references
and specimen catalogue cover the foundation, content/investigation, and Portal
authentication patterns. They do not catalogue the later directory or operations
surfaces. Its breakpoint list also predates the local operations-facts collapse
at 1000px. `DESIGN.md` likewise retains its earlier extraction provenance rather
than claiming to be a fresh operations catalogue.

This is historical documentation coverage drift, not evidence of an approved
palette, typography, or identity change. It was reported without repairing or
regenerating either incumbent artifact. This comparison records the ordinary
operations extension without promoting its page layout or local measurements
into new global tokens.
