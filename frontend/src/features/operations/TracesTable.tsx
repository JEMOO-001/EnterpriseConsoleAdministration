import { Link } from 'react-router-dom'
import type { TraceSummary } from '../../api/operations-types'
import { OperationStatus } from './OperationStatus'
import { operationDuration, operationName, operationTime } from './format'

export function TracesTable({ traces }: { traces: TraceSummary[] }) {
  if (!traces.length)
    return (
      <section className="empty-state">
        <h2>No recorded operations match</h2>
        <p>
          Clear the filters, inspect content, or run a health collector to create your own operation
          history.
        </p>
        <Link className="back-link" to="/jobs">
          Open collectors
        </Link>
      </section>
    )
  return (
    <div className="table-scroll">
      <table className="probe-table operations-table">
        <caption className="sr-only">Console operation history for the signed-in account</caption>
        <thead>
          <tr>
            <th scope="col">Operation</th>
            <th scope="col">Status</th>
            <th scope="col">Started</th>
            <th scope="col">Duration</th>
            <th scope="col">Steps</th>
          </tr>
        </thead>
        <tbody>
          {traces.map((trace) => (
            <tr key={trace.id}>
              <td>
                <Link className="item-title" to={`/traces/${trace.id}`}>
                  {operationName(trace.operation)}
                </Link>
                <span className="table-secondary">
                  {trace.operation} · {trace.id}
                </span>
                <span className="table-secondary">{trace.summary}</span>
              </td>
              <td>
                <OperationStatus status={trace.status} />
              </td>
              <td>{operationTime(trace.started_at)}</td>
              <td>{operationDuration(trace.duration_ms)}</td>
              <td>{trace.step_count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
