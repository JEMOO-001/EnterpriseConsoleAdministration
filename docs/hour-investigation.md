# Collect evidence for a selected hour

Implemented locally:131 frontend tests, lint without warnings, formatting, TypeScript
and production build passed. Independent source review completed. Mounted/responsive,
actual React lifecycle and live verification remain pending.

In Monitoring usage history select a Server report and average-response resource,
choose a completed UTC hour, optionally choose one currently granted host/database
source, and click **Collect hour evidence**. **Separate reads and comparison controls**
retains the individual comparison, log, capture, association and audit controls.

An optional [known-change boundary](usage-comparison-boundary.md) limits the earlier
weekly hours used by the comparison. It is the operator's declared timestamp, not
an independently detected lifecycle event. It does not change the selected hour
or the log, capture and audit windows.

One manual collection runs the existing Server log-context request once (including
its usage comparison), optional saved metric history and the operator's recorded
logging events. It does not duplicate comparison/association reads, sample native
metrics, change native settings, retry or poll. The existing context operation still
retains its normal private Console reports/logs. Hours support90 days; optional
metric captures support14 days. No selection or an older hour yields an explicit
metric gap and no metric request.

The native average is an interval. Points keep native event, Console capture and
Console audit recording times separate. Native sample times are separately shown,
including outside the capture hour. UTC microsecond sorting does not prove synchronized
clocks, shared physical targets, historical dependencies or causal order. Partial
captures, scan limits, audit truncation and failures stay explicit. Audit excludes
other operators and changes outside Console.

Only a validated narrow projection is rendered. Ordinary failures preserve useful
independent sections with fixed gaps. HTTP401 aborts siblings and withholds the whole
collection. Account/selection changes, cancellation, rereads and errors hide old facts.
Regressions cover late cancelled-account401 and exact metric-hour microseconds.
Saved action links open read-only status. Lifecycle baselines, richer diagnosis and
the remaining administration roadmap are unfinished.
