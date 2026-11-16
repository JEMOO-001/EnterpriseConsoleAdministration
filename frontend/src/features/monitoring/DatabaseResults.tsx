import type { DatabaseMetrics } from '../../api/database'
import { databaseValue } from './database-value'

export function DatabaseResults({ result }: { result: DatabaseMetrics }) {
  return (
    <section className="monitoring-evidence" aria-label="Database observations">
      <h3>
        {result.source_ref} · {result.availability.replaceAll('_', ' ')}
      </h3>
      <p>{result.message}</p>
      <p className="monitoring-meta">
        Checked: {new Date(result.checked_at).toLocaleString()} · Native sample:{' '}
        {result.sampled_at ? new Date(result.sampled_at).toLocaleString() : 'Not reported'} · Scope:{' '}
        {result.scope.replaceAll('_', ' ')}
        {result.failure ? ` · ${result.failure.replaceAll('_', ' ')}` : ''}
      </p>
      <p>
        Statistics reset:{' '}
        {result.stats_reset_at ? new Date(result.stats_reset_at).toLocaleString() : 'Not reported'}{' '}
        · {result.complete ? 'Requested aggregates observed' : 'Coverage incomplete'}
      </p>
      {result.metrics.length ? (
        <div
          className="table-scroll"
          role="region"
          tabIndex={0}
          aria-label="Database metric values"
        >
          <table className="probe-table usage-points-table">
            <caption>
              Native aggregates. Gauges describe the sample; counters retain their source totals.
            </caption>
            <thead>
              <tr>
                <th scope="col">Metric</th>
                <th scope="col">Value</th>
                <th scope="col">Unit</th>
                <th scope="col">Reading</th>
              </tr>
            </thead>
            <tbody>
              {result.metrics.map((metric) => (
                <tr key={metric.name}>
                  <th scope="row">{metric.name.replaceAll('_', ' ')}</th>
                  <td>{databaseValue(metric)}</td>
                  <td>{metric.unit}</td>
                  <td>{metric.kind === 'counter' ? 'Source counter' : 'Sample gauge'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
      <ul className="scope-list">
        {result.interpretation.map((note, index) => (
          <li key={`${index}-${note}`}>{note}</li>
        ))}
      </ul>
    </section>
  )
}
