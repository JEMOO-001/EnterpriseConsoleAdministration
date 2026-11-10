import { Link } from 'react-router-dom'
import type { CohortReport } from '../../api/cohort-types'
import { CohortProbeResults } from './CohortProbeResults'

export function CohortSavedReport({ report }: { report: CohortReport }) {
  return (
    <>
      <p className="monitoring-meta">
        Recorded probe: {report.probe} · Recorded source: {report.source}
      </p>
      {report.query ? (
        <CohortProbeResults
          result={{
            traceId: report.trace_id,
            query: report.query,
            report,
            reportUnavailable: false,
          }}
        />
      ) : (
        <>
          <p>
            No verified query payload is available for this capture. Query outcome and duration
            remain unknown.
          </p>
          <p>
            {report.eligibility === 'pending'
              ? 'The saved capture is still pending.'
              : 'This capture is excluded from comparisons.'}
          </p>
          <Link to={`/traces/${report.trace_id}`}>Inspect this private capture operation</Link>
        </>
      )}
    </>
  )
}
