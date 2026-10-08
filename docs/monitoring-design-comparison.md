# Monitoring design comparison

Comparison date: 2026-10-08. Scope: the partial roadmap step 6 monitoring
extension: service statistics, Logs Center, private saved collections, recent-window
tail, database metrics, and Windows/IIS observations.

The finished extension preserves the incumbent **Evidence Workspace** in Operate
mode. Source and saved synthetic captures retain the slate shell, pale canvas,
white ruled evidence surfaces, blue actions, compact Segoe UI typography, and
contained tables. No required design-contract divergence was identified by this
comparison. The supplied fresh finish review reports **Ship** for this scoped
increment, with all required findings resolved; that disposition does not complete
step 6 or establish live Enterprise readiness.

## Authority and scope

[DESIGN.md](../DESIGN.md) remains the design-token authority, and
[the existing sidecar](../.impeccable/design.json) remains its historical extraction
and specimen snapshot. The [monitoring surface contract](monitoring-surface.md)
defines the ordinary extension and its operator tasks. This comparison does not
edit either incumbent design artifact, introduce tokens or a new identity, or
promote monitoring page measurements into a global layout template.

There is no replacement visual comp or approved identity change. The comparison
uses the established contract, implemented frontend source, eleven existing local
captures, and explicitly attributed implementation handoff evidence. The
[acceptance contract](monitoring-acceptance.md) describes the broader target;
the [current increment](monitoring-increment.md) records what is implemented and
what remains unfinished. Whole ArcGIS Enterprise 11.4 administration and monitoring
remain the product scope.

## Comparison with the incumbent

| Area | Incumbent grammar retained | Monitoring expression |
| --- | --- | --- |
| Shell and task navigation | Slate navigation, environment/account bar, pale workspace, existing page-heading hierarchy, ruled section navigation | Service statistics, Database metrics, Windows & IIS, Logs Center, and Console operations form a wrapping task map. |
| Source selection and reads | Persistent labels, native controls, blue primary actions, white secondary actions, adjacent scope guidance | Each source page begins with configured-source selection and an explicit read action. Logs add bounded local-time and severity fields; additional filters use native disclosure. |
| Source coverage | Ruled observations, muted timestamps, readable availability, explicit limitations | Completed coverage remains separate from system health. Observed, not configured, unavailable, incomplete, and empty evidence retain different explanations. |
| Diagnostic results | White table, pale header, thin rules, breakable references, right-aligned comparable values | Fixed inferred pattern groups precede projected events. Severity, code, source, private aliases, and native elapsed values remain adjacent to the diagnostic summary. |
| Service statistics | Blue evidence marks, compact metadata, native disclosure, ruled point tables | Each series identifies its native unit and source slice endings. The chart exposes missing gaps; the accompanying table retains every source point and its evidence state. |
| Database metrics | Ruled evidence table, tabular figures, readable row headings and units | Native sample gauges and source counters remain distinct. Lossless integer text preserves large counters without inferring a rate, ratio, threshold, or health verdict. |
| Windows and IIS | Compact fact sections, ruled resource lists, native event disclosure, contained table | CPU includes its sample interval. Memory and disks explicitly use approximate rounded GiB. IIS retains UTC event timestamps, native milliseconds, and symptom labels without exposing source paths or request subjects. |
| Saved evidence and tail | Existing actions, request states, metadata, empty panels, and limitations language | Saved results are identified as historical collections. Start/stop controls precede the tail state; each recent window replaces the previous window and links to its Console trace. |
| Session and unavailable states | Verified-session recovery, sign-in guidance, status regions, readable alerts, explicit next actions | Monitoring requires authentication. Expiration replaces private evidence with recovery actions; missing source setup is distinct from an unavailable read or an unfinished capability. |

[monitoring.css](../frontend/src/styles/monitoring.css) reuses the existing surface,
ink, muted, rule, accent, and radius variables. Its chart lines and points use the
action blue; its axes use the fine rule. It adds no palette primitive, font family,
shadow vocabulary, decorative metric cards, or raster asset. Shared control,
navigation, table, empty-state, and limitations styles carry the established visual
language into the new content.

The native-data chart is a task-specific addition rather than a replacement visual
system. [MetricTimeline](../frontend/src/features/monitoring/MetricTimeline.tsx)
labels the displayed scale and native unit. The
[timeline calculation](../frontend/src/features/monitoring/timeline.ts) breaks the
line at missing or invalid values, and the saved request-count specimen shows an
observed zero separately from an unavailable point. The display does not derive a
rate, percentile, first-slice width, saturation diagnosis, or performance baseline.

## Layout and accessibility

The Logs Center table has a local 780px minimum width; native point, database,
and IIS tables use the local 530px minimum. These widths preserve readable columns
inside the inherited bordered horizontal-scroll region. Narrow captures show only
the currently visible columns; the remaining columns belong to that region rather
than a wider document. Source controls shrink within their form, navigation wraps,
and form labels/actions stack through the existing responsive filter patterns.
The Logs Center form reduces its padding at the existing 800px drawer breakpoint.

Source inspection confirms named, keyboard-focusable scroll regions; table captions
and scoped headings; persistent form labels; native selects and `details`/`summary`
disclosures; connected diagnostic-search help; and busy action disabling. The SVG
has a titled image role that explains units, slice endings, gaps, and the following
point table. Request loading and tail state use status regions; failures use readable
alerts. The inherited focus outline and reduced-motion spinner behavior remain in
the shared styles.

The implementation handoff supplied final client/document widths of 375/375px at
a 390px viewport, 628/628px at 643px, and 1425/1425px at 1440px. It also reports
contained mobile form/navigation bounds, a solid visible focus outline on named
scroll regions, positive keyboard scroll offsets, and pointer scrolling in the
usage table to approximately 188.67px. These are supplied browser measurements and
interaction results, not independent execution by this documenter.

Routing places monitoring inside the existing verified-session boundary, then the
authenticated monitoring boundary. Its query keys include the current session
context; the shared session-cache purge includes logs, statistics, saved collections,
database, and host query families. The expired-session capture shows recovery in
place of private results. The supplied broader identity-isolation checks are
recorded in the increment; a static image alone does not prove cache isolation.

## Evidence inspected

Source inspection covered the incumbent design and sidecar, the monitoring surface
and acceptance/increment documents, monitoring page/form/result components,
source evidence, chart calculation, query/session boundaries, session-cache purge,
route composition, and the shared token, global, console, content, and directory
styles. In particular, table containment is implemented by
[console.css](../frontend/src/styles/console.css), form stacking by
[content.css](../frontend/src/styles/content.css), and the scoped extension by
[monitoring.css](../frontend/src/styles/monitoring.css).

All eleven existing captures below were opened. They reside in the ignored local
directory `.impeccable/review/monitoring/`; they are synthetic review evidence,
not live Portal observations or shipped assets. No new capture or browser session
was created for this comparison.

| Saved capture | Evidence |
| --- | --- |
| `logs-desktop.jpg` | Existing shell, source/time/severity form, diagnostic groups, projected table, interpretation, and stopped tail |
| `logs-mobile.jpg` | Stacked filters/actions, focused contained event region, historical collection label, and stopped tail retaining its last window |
| `saved-tail-desktop.jpg` | Saved warning collection and running recent-window tail with its Console trace and separate empty-window evidence |
| `database-desktop.jpg` | Native gauge/counter table, sample/reset metadata, exact large integer, and interpretation |
| `database-mobile.jpg` | Stacked source action, wrapped metric headings, contained wide table, and native-value limitations |
| `hosts-desktop.jpg` | CPU interval, approximate GiB facts, configured disk evidence, and expanded IIS events |
| `hosts-mobile.jpg` | Stacked source action, wrapped host scope, and expanded contained IIS events |
| `statistics-desktop.jpg` | Explicit source/report reads, native units, gap-preserving charts, and expanded request source points |
| `statistics-mobile.jpg` | Stacked controls, scaled charts, native-unit captions, and expanded contained points |
| `statistics-user-643.jpg` | The same report hierarchy, charts, and expanded points at the user's viewport width |
| `expired-user-643.jpg` | Session-ended recovery replacing the private monitoring surface |

Several tall full-page captures include the fixed sidebar and a focused skip link
at the scroll position used during capture. The sidebar's displaced position in
that composite and the skip link appearing partway down the image are capture
artifacts consistent with their existing fixed positioning. They are not evidence
that navigation moved into the document flow. Live viewport containment is supported
by the separately supplied DOM measurements, not inferred from those composites.

## Verification limits and historical coverage

The root handoff records 1,034 passing backend tests, 13 skips, one existing
TestClient deprecation warning, passed Ruff lint and 162-file formatting, and
16 passing frontend tests with lint, formatting, TypeScript, and production build
checks. Both dependency audits reported zero known vulnerabilities. This comparison
did not rerun those checks, sample computed styles, perform keyboard/browser
workflows, or execute native/live transports. No Impeccable launcher or detector
pass is claimed; the blocked detector was not retried or bypassed. The build-thread
capture ceiling was already reached, and this comparison adds no polish round.

The sidecar is dated `2026-10-07T17:29:21Z` and describes its earlier foundation,
content/investigation, and authentication extraction. It does not catalogue the
monitoring pages, native-data chart, or new local table measurements. `DESIGN.md`
also retains that earlier extraction provenance. The captures retain the existing
footer marker `Read-only workspace 0.4`. These are historical coverage/version
notes, not authority to regenerate the incumbent identity or tokens.

The local scoped finish disposition leaves the documented partial-step boundary
intact: scheduled collectors, long-term rollups, additional native transports and
log sources, and whole-product verification remain outstanding. Real Portal,
database, Windows/IIS, trust, TLS, least-privilege, and deployment behavior still
need the environment-specific verification recorded in the increment.
