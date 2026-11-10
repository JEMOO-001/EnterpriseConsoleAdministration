import { useId } from 'react'
import {
  hourStatisticDefinitions,
  type HourStatistic,
  type UsageHourStatistics,
} from '../../api/hour-statistics'

const labels = {
  complete: 'Complete retained hour',
  partial: 'Partial evidence only',
  not_retained: 'No retained hour',
  invalid_evidence: 'Retained evidence not verified',
  not_currently_visible: 'Not currently visible in this report',
} as const
const utcTime = (value: string) => value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')

function StatisticEvidence({ item }: { item: HourStatistic }) {
  if (item.observed_at === null) return <span>No verified retained metadata</span>
  return (
    <details>
      <summary>Retained evidence</summary>
      <p>Coverage: {item.covered_seconds} of 3600 seconds</p>
      <p>
        Native slices: {item.native_slices}; missing: {item.missing_slices}; excluded:{' '}
        {item.excluded_slices}
      </p>
      <p>Snapshot recorded: {utcTime(item.observed_at)}</p>
      {item.limitations.length ? (
        <ul className="scope-list">
          {item.limitations.map((code) => (
            <li key={code}>{code.replaceAll('_', ' ')}</li>
          ))}
        </ul>
      ) : null}
    </details>
  )
}

export function HourServiceStatistics({ statistics }: { statistics?: UsageHourStatistics | null }) {
  const heading = useId()
  return (
    <section className="hour-statistics" aria-labelledby={heading}>
      <h4 id={heading}>Resource statistics for this hour</h4>
      <p className="monitoring-filter-help">
        These retained sums and maxima describe the selected report resource for the whole hour,
        independently of the event-marker filters. Partial values cover accepted observations only.
        Missing statistics are unknown. Sampled running instances are not configured capacity or
        evidence of saturation; no rate, percentage, percentile, health or cause is inferred.
      </p>
      {statistics ? (
        <div
          className="table-scroll"
          role="region"
          tabIndex={0}
          aria-label="Selected-resource hourly statistics"
        >
          <table className="probe-table usage-points-table hour-evidence-table">
            <caption>
              Same selected report/resource/hour; lifecycle continuity remains unknown.
            </caption>
            <thead>
              <tr>
                <th scope="col">Metric</th>
                <th scope="col">Retained value</th>
                <th scope="col">Evidence scope</th>
                <th scope="col">Details</th>
              </tr>
            </thead>
            <tbody>
              {statistics.items.map((item) => (
                <tr key={item.metric}>
                  <th scope="row">
                    {
                      hourStatisticDefinitions.find(
                        (definition) => definition.metric === item.metric,
                      )!.label
                    }
                  </th>
                  <td>
                    {item.value === null
                      ? 'Unknown'
                      : `${item.value.toLocaleString('en-US', { maximumSignificantDigits: 16 })} ${item.unit}`}
                    <p className="monitoring-filter-help">
                      {item.aggregation === 'sum' ? 'Retained sum' : 'Observed maximum'}
                    </p>
                  </td>
                  <td>{labels[item.state]}</td>
                  <td>
                    <StatisticEvidence item={item} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>
          Selected-hour resource statistics were not verified. Other evidence keeps its own scope.
        </p>
      )}
    </section>
  )
}
