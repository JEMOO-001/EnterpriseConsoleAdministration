import { Link } from 'react-router-dom'
import type { UsageLogContextResponse } from '../../api/usage-log-context'
import { operationTime } from '../operations/format'
import { LogResults } from './LogResults'
import { UsageComparisonResults } from './UsageComparisonResults'

export function UsageLogContextResults({ result }: { result: UsageLogContextResponse }) {
  const { report, traceId } = result
  return (
    <>
      <p className="monitoring-meta">
        Context captured {operationTime(report.checked_at)} · Source {report.comparison.source} ·
        Service association unknown
      </p>
      <p>
        These logs share the currently admitted Server and UTC hour with the comparison. They do not
        establish that an event belongs to the selected service or caused its response time. Clock
        synchronization and historical service continuity remain unknown.
      </p>
      {traceId ? (
        <p>
          <Link to={`/traces/${traceId}`}>Inspect this Console operation</Link>
        </p>
      ) : null}
      <details className="monitoring-filter-details">
        <summary>Hourly comparison captured with these logs</summary>
        <UsageComparisonResults result={report.comparison} />
      </details>
      <LogResults inspection={report.logs} />
      <details className="monitoring-filter-details">
        <summary>Server and time context limits</summary>
        <ul className="inspection-notes">
          {report.interpretation.map((note, index) => (
            <li key={`${index}-${note}`}>{note}</li>
          ))}
        </ul>
      </details>
    </>
  )
}
