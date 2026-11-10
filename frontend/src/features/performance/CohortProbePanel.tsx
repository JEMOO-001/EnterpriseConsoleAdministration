import { useId } from 'react'
import { RequestState } from '../../components/RequestState'
import { CohortProbeResults } from './CohortProbeResults'
import { useCohortProbe } from './useCohortProbe'

export function CohortProbePanel({
  probe,
  source,
  blocked,
}: {
  probe: string
  source: string
  blocked: boolean
}) {
  const help = useId()
  const capture = useCohortProbe(probe, source, blocked)
  return (
    <details className="monitoring-filter-details">
      <summary>Compare with observed service queries</summary>
      <p id={help} className="operations-limits">
        Run one empty-count query with before and after registration, administrative lifecycle and
        layer checks. This separate action needs lifecycle read access and an explicit
        administrative mapping for feature-service extensions. Comparisons include only successful
        prior captures with matching sampled observations in the same retained segment.
      </p>
      <form
        className="content-filters"
        onSubmit={(event) => {
          event.preventDefault()
          capture.run()
        }}
      >
        <button
          className="button button-secondary"
          disabled={!capture.canRun}
          aria-describedby={help}
        >
          {capture.busy ? 'Capturing query and observations…' : 'Run query with comparison checks'}
        </button>
      </form>
      <RequestState loading={capture.busy} error={capture.error} hasData={Boolean(capture.data)} />
      {capture.data ? <CohortProbeResults result={capture.data} /> : null}
    </details>
  )
}
