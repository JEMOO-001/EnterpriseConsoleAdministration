import type { ComparisonHour, ComparisonReason, UsageComparison } from '../../api/usage-comparison'
import { operationTime } from '../operations/format'

const reasons: Record<ComparisonReason, string> = {
  eligible: 'Complete weighted hourly average',
  not_retained: 'No retained hour',
  invalid_retained_evidence: 'Retained evidence could not be verified',
  incomplete_hour: 'Complete hourly coverage unavailable',
  invalid_interval: 'Exact UTC hour could not be verified',
  invalid_capture_time: 'Capture time could not be verified',
  invalid_value: 'Valid native average unavailable',
  unverified_unit: 'Seconds unit could not be verified',
  before_declared_boundary: 'Excluded before your declared change boundary',
}
const seconds = (value: number | null) =>
  value === null ? 'Unknown' : `${value.toLocaleString('en-US', { maximumSignificantDigits: 8 })} s`
const utcHour = (value: string) => new Date(value).toISOString().slice(0, 16).replace('T', ' ')

function ComparisonRow({ hour, label }: { hour: ComparisonHour; label: string }) {
  return (
    <tr>
      <th scope="row">
        {label} · {utcHour(hour.start_at)}
      </th>
      <td>
        {hour.reason === 'before_declared_boundary' ? 'Excluded' : seconds(hour.value_seconds)}
      </td>
      <td>{reasons[hour.reason]}</td>
      <td>
        {hour.reason === 'before_declared_boundary'
          ? 'Not used in this comparison'
          : hour.observed_at === null
            ? 'Unknown'
            : operationTime(hour.observed_at)}
      </td>
    </tr>
  )
}

export function UsageComparisonResults({ result }: { result: UsageComparison }) {
  const baseline = result.baseline
  return (
    <>
      <p className="monitoring-meta">
        {result.resource_ref} · {utcHour(result.hour_start)} to {utcHour(result.hour_end)} UTC ·
        Source checked {operationTime(result.source_checked_at)}
      </p>
      <p className="monitoring-meta">
        {result.baseline_since
          ? `Your declared prior-history boundary: ${result.baseline_since.replace('T', ' ').replace(/Z$/, ' UTC')}. Earlier whole prior-hour slots are excluded; this is not verified lifecycle evidence.`
          : 'No prior-history boundary was declared. Report and service lifecycle continuity remain unknown.'}
      </p>
      <p>
        {baseline.sample_count} of {baseline.candidate_count} prior weekly hours are eligible. The
        comparison requires {baseline.minimum_samples} complete hours. Each hour has equal weight in
        the median.
      </p>
      <dl className="operations-facts">
        <div>
          <dt>Selected hourly average</dt>
          <dd>{seconds(result.selected.value_seconds)}</dd>
        </div>
        <div>
          <dt>Median of retained hourly averages</dt>
          <dd>{seconds(baseline.median_seconds)}</dd>
        </div>
        <div>
          <dt>Absolute difference</dt>
          <dd>{seconds(result.absolute_difference_seconds)}</dd>
        </div>
        <div>
          <dt>Difference from the median</dt>
          <dd>
            {result.percent_difference === null
              ? 'Unknown'
              : `${result.percent_difference > 0 ? '+' : ''}${result.percent_difference.toLocaleString('en-US', { maximumSignificantDigits: 8 })}%`}
          </dd>
        </div>
      </dl>
      {result.comparison_availability === 'insufficient_history' ? (
        <p className="monitoring-meta">
          Insufficient retained history. No comparison statistics were calculated.
        </p>
      ) : result.comparison_availability === 'selected_hour_unavailable' ? (
        <p className="monitoring-meta">
          The selected hour has no verified complete average. No difference was calculated.
        </p>
      ) : result.percent_unavailable_reason === 'zero_baseline' ? (
        <p className="monitoring-meta">
          The median is zero. A percentage difference cannot be calculated.
        </p>
      ) : result.comparison_availability === 'numeric_precision_unavailable' ? (
        <p className="monitoring-meta">
          The median cannot be represented within the supported numeric range. No difference was
          calculated.
        </p>
      ) : result.percent_unavailable_reason === 'numeric_precision_unavailable' ? (
        <p className="monitoring-meta">
          The percentage cannot be represented within the supported numeric range.
        </p>
      ) : null}
      <div
        className="table-scroll"
        role="region"
        tabIndex={0}
        aria-label="Hourly comparison evidence"
      >
        <table className="probe-table usage-points-table history-buckets-table">
          <caption>
            Selected hour and the preceding {baseline.prior_week_limit} weekly UTC slots
          </caption>
          <thead>
            <tr>
              <th scope="col">UTC hour beginning</th>
              <th scope="col">Average (seconds)</th>
              <th scope="col">Eligibility</th>
              <th scope="col">Retained capture</th>
            </tr>
          </thead>
          <tbody>
            <ComparisonRow hour={result.selected} label="Selected" />
            {result.prior_hours.map((hour, index) => (
              <ComparisonRow key={hour.start_at} hour={hour} label={`${index + 1} weeks earlier`} />
            ))}
          </tbody>
        </table>
      </div>
      <details className="monitoring-filter-details">
        <summary>Comparison evidence and limits</summary>
        <ul className="inspection-notes">
          {result.interpretation.map((note, index) => (
            <li key={`${index}-${note}`}>{note}</li>
          ))}
        </ul>
      </details>
    </>
  )
}
