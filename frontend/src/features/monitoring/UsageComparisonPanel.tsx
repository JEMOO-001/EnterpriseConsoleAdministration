import { RequestState } from '../../components/RequestState'
import { useUsageComparison } from './useUsageComparison'
import { UsageComparisonResults } from './UsageComparisonResults'
import { UsageLogContextPanel } from './UsageLogContextPanel'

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
      <h3 id="usage-comparison-heading">Compare hourly response averages</h3>
      <p className="monitoring-intro">
        Compare one complete native hour with the same UTC weekday and hour in the preceding 12
        weeks. This retrospective comparison uses private retained history. It does not establish
        request P95, service health or the cause of a slowdown. Report and service continuity remain
        unknown.
      </p>
      <form
        className="content-filters monitoring-source-form"
        onSubmit={(event) => {
          event.preventDefault()
          if (!busy) comparison.read()
        }}
      >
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
        <button className="button button-primary" disabled={busy || !comparison.canRead}>
          {comparison.busy ? 'Comparing retained hours…' : 'Compare retained hours'}
        </button>
        <p id="usage-comparison-help" className="monitoring-filter-help">
          Choose the exact beginning of a completed UTC hour. Five complete prior weekly hours are
          required. Missing or partial hours remain unknown; this read checks current report
          visibility.
        </p>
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
        busy={busy || comparison.busy}
      />
    </section>
  )
}
