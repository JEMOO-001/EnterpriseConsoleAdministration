import { useState } from 'react'
import type { UsageHistory } from '../../api/usage-history'
import { operationTime } from '../operations/format'
import { metricLabels } from './metric-labels'

const PAGE_SIZE = 50
const utcTime = (value: string) => new Date(value).toISOString().slice(0, 16).replace('T', ' ')
const reasons: Record<string, string> = {
  no_native_slices: 'No retained native intervals',
  unknown_slice_start: 'Native interval start unknown',
  interval_crosses_bucket: 'Native interval crosses the bucket',
  overlapping_native_intervals: 'Overlapping intervals excluded',
  missing_native_value: 'Missing native value',
  incomplete_native_report: 'Incomplete native source coverage',
  uncovered_bucket_time: 'Unobserved bucket time',
  request_count_weight_missing: 'Matching request-count weight missing',
  zero_request_count_weight: 'Request-count weight is zero',
  numeric_bound_exceeded: 'Supported numeric bound exceeded',
}

export function HistoryResults({ result }: { result: UsageHistory }) {
  const [page, setPage] = useState(0)
  const pages = Math.max(1, Math.ceil(result.buckets.length / PAGE_SIZE))
  const currentPage = Math.min(page, pages - 1)
  const rows = result.buckets.slice(currentPage * PAGE_SIZE, (currentPage + 1) * PAGE_SIZE)
  const complete = result.buckets.filter((bucket) => bucket.complete).length
  const observed = result.buckets.filter((bucket) => bucket.value !== null).length
  return (
    <section className="usage-series">
      <h3>{metricLabels[result.metric]} history</h3>
      <p className="monitoring-meta">
        {result.resource_ref} · {result.unit} · {utcTime(result.from_time)} to{' '}
        {utcTime(result.to_time)} UTC · Source checked {operationTime(result.source_checked_at)}
      </p>
      <p>
        {complete} of {result.buckets.length} buckets have complete coverage. {observed} buckets
        contain observed values. Partial sums and maxima cover accepted intervals only; unknown time
        does not mean zero.
      </p>
      {result.observed_at === null ? (
        <p className="monitoring-meta">No retained observations for this series.</p>
      ) : (
        <p className="monitoring-meta">
          Latest retained capture for this series: {operationTime(result.observed_at)}
        </p>
      )}
      {result.limitations.length ? (
        <ul className="inspection-notes">
          {result.limitations.map((note, index) => (
            <li key={`${index}-${note}`}>{note}</li>
          ))}
        </ul>
      ) : null}
      <div className="table-scroll" role="region" tabIndex={0} aria-label="Retained usage buckets">
        <table className="probe-table usage-points-table history-buckets-table">
          <caption>
            {metricLabels[result.metric]} — retained UTC buckets for {result.resource_ref}
          </caption>
          <thead>
            <tr>
              <th scope="col">UTC bucket</th>
              <th scope="col">Observed value ({result.unit})</th>
              <th scope="col">Coverage</th>
              <th scope="col">Evidence</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((bucket) => (
              <tr key={bucket.start_at}>
                <th scope="row">{utcTime(bucket.start_at)}</th>
                <td>
                  {bucket.value === null
                    ? 'Unknown'
                    : bucket.value.toLocaleString('en-US', { maximumFractionDigits: 8 })}
                </td>
                <td>
                  {bucket.complete ? 'Complete' : 'Incomplete'} ·{' '}
                  {bucket.covered_seconds.toLocaleString('en-US')}s observed
                </td>
                <td>
                  {bucket.native_slices} native intervals · {bucket.missing_slices} missing ·{' '}
                  {bucket.excluded_slices} excluded
                  {bucket.limitations.length ? (
                    <p className="muted">
                      {bucket.limitations
                        .map((reason) => reasons[reason] ?? reason.replaceAll('_', ' '))
                        .join('; ')}
                    </p>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <nav className="directory-pagination" aria-label="History bucket pages">
        <button
          className="button button-secondary"
          disabled={currentPage === 0}
          onClick={() => setPage(currentPage - 1)}
        >
          Previous
        </button>
        <span>
          Page {currentPage + 1} of {pages} · {result.buckets.length} buckets
        </span>
        <button
          className="button button-secondary"
          disabled={currentPage + 1 >= pages}
          onClick={() => setPage(currentPage + 1)}
        >
          Next
        </button>
      </nav>
      <details className="monitoring-filter-details">
        <summary>Retention and interpretation</summary>
        <p>
          Raw intervals: {result.policy.raw_days} days. Retained buckets: up to{' '}
          {result.policy.bucket_days} days, subject to series and storage caps. Each request is
          limited to {result.policy.max_query_buckets} buckets.
        </p>
        <ul className="inspection-notes">
          {result.interpretation.map((note, index) => (
            <li key={`${index}-${note}`}>{note}</li>
          ))}
        </ul>
      </details>
    </section>
  )
}
