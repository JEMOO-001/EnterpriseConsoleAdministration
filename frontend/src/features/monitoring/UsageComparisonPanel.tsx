import { RequestState } from '../../components/RequestState'
import { useUsageComparison } from './useUsageComparison'
import { UsageComparisonResults } from './UsageComparisonResults'
import { UsageLogContextPanel } from './UsageLogContextPanel'
import { MetricCapturePanel } from './MetricCapturePanel'
import { LoggingChangePanel } from './LoggingChangePanel'
import { HourInvestigationPanel } from './HourInvestigationPanel'

export function UsageComparisonPanel({
  source,
  reportRef,
  resourceRef,
  busy,
}: {
  source: string
  reportRef: string
  resourceRef: string
  busy: boolean
}) {
  const comparison = useUsageComparison(source, reportRef, resourceRef)
  return (
    <section className="usage-series" aria-labelledby="usage-comparison-heading">
      <h3 id="usage-comparison-heading">Investigate an hour</h3>
      <p id="usage-comparison-help" className="monitoring-intro">
        Choose a completed UTC hour and collect its available evidence together. Reported times help
        you compare observations; they do not establish service health, synchronized clocks or the
        cause of a slowdown.
      </p>
      <div className="content-filters monitoring-source-form">
        <label>
          Hour beginning (UTC)
          <input
            type="datetime-local"
            required
            step={3600}
            value={comparison.hourField}
            disabled={busy || comparison.busy}
            onChange={(event) => comparison.setHourField(event.target.value)}
            aria-describedby="usage-comparison-help"
          />
        </label>
        <label>
          Compare only after a known change (UTC)
          <input
            type="datetime-local"
            step={1}
            value={comparison.baselineField}
            disabled={busy || comparison.busy}
            onChange={(event) => comparison.setBaselineField(event.target.value)}
            aria-describedby="usage-boundary-help"
          />
        </label>
      </div>
      <p id="usage-boundary-help" className="monitoring-filter-help">
        Optional. If you know when a restart or deployment happened, compare only hours after it.
        This is your chosen boundary; the Console has not verified the change. Leave blank to use
        all eligible history.
      </p>
      {!comparison.boundaryValid ? (
        <p role="alert">
          Enter a valid UTC change boundary at or before the selected hour begins, or clear it.
        </p>
      ) : null}
      <HourInvestigationPanel
        key={`${source}:${reportRef}:${resourceRef}`}
        source={source}
        reportRef={reportRef}
        resourceRef={resourceRef}
        hourField={comparison.hourField}
        baselineField={comparison.baselineField}
        busy={busy || comparison.busy}
      />
      <details className="usage-series">
        <summary>Separate reads and comparison controls</summary>
        <p className="monitoring-intro">
          These controls use the hour above. Compare complete native hourly averages with the same
          UTC weekday and hour in the preceding 12 weeks, or read individual sources. Five eligible
          prior hours are required; report and service continuity remain unknown.
        </p>
        <form
          className="content-filters monitoring-source-form"
          onSubmit={(event) => {
            event.preventDefault()
            if (!busy) comparison.read()
          }}
        >
          <button className="button button-secondary" disabled={busy || !comparison.canRead}>
            {comparison.busy ? 'Comparing retained hours…' : 'Compare retained hours separately'}
          </button>
        </form>
        <RequestState
          loading={comparison.busy}
          error={comparison.error}
          hasData={Boolean(comparison.data)}
        />
        {comparison.data ? <UsageComparisonResults result={comparison.data} /> : null}
        <UsageLogContextPanel
          source={source}
          reportRef={reportRef}
          resourceRef={resourceRef}
          hourField={comparison.hourField}
          baselineField={comparison.baselineField}
          busy={busy || comparison.busy}
        />
        <MetricCapturePanel
          key={`${source}:${reportRef}:${resourceRef}`}
          source={source}
          reportRef={reportRef}
          resourceRef={resourceRef}
          hourField={comparison.hourField}
          busy={busy || comparison.busy}
        />
        <LoggingChangePanel hourField={comparison.hourField} busy={busy || comparison.busy} />
      </details>
    </section>
  )
}
