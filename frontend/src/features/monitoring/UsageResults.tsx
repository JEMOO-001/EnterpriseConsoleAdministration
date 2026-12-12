import type { UsageReport } from '../../api/monitoring'
import { operationTime } from '../operations/format'
import { SourceEvidence } from './SourceEvidence'
import { MetricTimeline } from './MetricTimeline'
import { metricLabels } from './metric-labels'

export function UsageResults({ result }: { result: UsageReport }) {
  return (
    <>
      <p className="monitoring-meta">
        {result.target} · Observed {operationTime(result.checked_at)} · Report{' '}
        {result.report?.report_ref ?? 'not observed'}
      </p>
      <SourceEvidence
        complete={result.complete}
        observations={result.observations}
        limitations={result.limitations}
      />
      {result.report ? (
        <p className="monitoring-meta">
          Period: {result.report.period.replaceAll('_', ' ')} · Requested interval:{' '}
          {result.report.requested_interval_minutes === null
            ? 'not reported'
            : `${result.report.requested_interval_minutes} minutes`}{' '}
          (actual bucket width unverified)
        </p>
      ) : null}
      {result.series.map((series, i) => (
        <section className="usage-series" key={`${series.resource_ref}-${series.metric}-${i}`}>
          <h3>{metricLabels[series.metric]}</h3>
          <p className="monitoring-meta">
            {series.resource_ref} · Native unit: {series.unit}
          </p>
          <MetricTimeline series={series} label={metricLabels[series.metric]} />
          <details>
            <summary>Show {series.points.length} source points</summary>
            <div
              className="table-scroll"
              role="region"
              tabIndex={0}
              aria-label={`${metricLabels[series.metric]} source points`}
            >
              <table className="probe-table usage-points-table">
                <caption>
                  {metricLabels[series.metric]} — {series.resource_ref}
                </caption>
                <thead>
                  <tr>
                    <th scope="col">Slice ending</th>
                    <th scope="col">Value ({series.unit})</th>
                    <th scope="col">Evidence</th>
                  </tr>
                </thead>
                <tbody>
                  {series.points.map((point) => (
                    <tr key={point.end_at}>
                      <td>{operationTime(point.end_at)}</td>
                      <td>
                        {point.value === null
                          ? 'Unavailable'
                          : point.value.toLocaleString(undefined, { maximumSignificantDigits: 8 })}
                      </td>
                      <td>
                        {point.missing === 'invalid_value'
                          ? 'Invalid source value omitted'
                          : point.missing === 'not_reported'
                            ? 'Unavailable or unlogged'
                            : 'Reported by source'}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </section>
      ))}
      {!result.series.length ? (
        <section className="empty-state">
          <h3>No usage series observed</h3>
          <p>
            Check the selected report, source evidence and metric availability. Missing values do
            not mean zero requests.
          </p>
        </section>
      ) : null}
      <section className="inspection-limitations">
        <h3>Interpretation</h3>
        <ul>
          {result.interpretation.map((note, index) => (
            <li key={`${index}-${note}`}>{note}</li>
          ))}
        </ul>
      </section>
    </>
  )
}
