import { Link } from 'react-router-dom'
import type { HourEvidenceRows } from './hour-evidence-rows'
import { HourEvidenceTimeline } from './HourEvidenceTimeline'
import { HourServiceStatistics } from './HourServiceStatistics'

const utcTime = (value: string | null) =>
  value === null ? 'Unavailable' : value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')

export function HourInvestigationResults({ rows }: { rows: HourEvidenceRows }) {
  const interval = rows.interval
  return (
    <>
      <p className="monitoring-meta">
        Selected hour: {utcTime(rows.hour_start)} to {utcTime(rows.hour_end)} (end excluded).
        Collection finished {utcTime(rows.checked_at)} on the browser clock.
      </p>
      {rows.gaps.length ? (
        <section aria-label="Evidence gaps">
          <h4>Evidence gaps</h4>
          <ul className="inspection-notes">
            {rows.gaps.map((gap, index) => (
              <li key={`${gap.section}:${index}`}>{gap.description}</li>
            ))}
          </ul>
        </section>
      ) : null}
      <HourServiceStatistics statistics={rows.hour_statistics} />
      <HourEvidenceTimeline rows={rows} />
      <details>
        <summary>Read times, evidence scope and retained average details</summary>
        <p className="monitoring-meta">
          {rows.boundary_basis === 'operator_declared' && rows.baseline_since !== null
            ? `Your declared prior-history boundary: ${utcTime(rows.baseline_since)}. It excludes earlier prior comparison slots without changing the selected-hour interval or evidence windows; no lifecycle continuity is established.`
            : 'No prior-history boundary was declared. Lifecycle continuity remains unknown.'}
        </p>
        <dl className="operations-facts">
          <div>
            <dt>Server section read time</dt>
            <dd>{utcTime(rows.read_times.native)}</dd>
          </div>
          <div>
            <dt>Saved metric section read time</dt>
            <dd>{utcTime(rows.read_times.metric)}</dd>
          </div>
          <div>
            <dt>Console event section read time</dt>
            <dd>{utcTime(rows.read_times.audit)}</dd>
          </div>
          <div>
            <dt>Server log records scanned</dt>
            <dd>{rows.native_logs_scanned ?? 'Unavailable'}</dd>
          </div>
          <div>
            <dt>Server log read scope</dt>
            <dd>
              {rows.native_logs_partial === null
                ? 'Unavailable'
                : rows.native_logs_partial
                  ? 'Partial read'
                  : 'Bounded read completed; total native coverage unknown'}
            </dd>
          </div>
          <div>
            <dt>Private Console event scope</dt>
            <dd>
              {rows.audit_truncated === null
                ? 'Unavailable'
                : rows.audit_truncated
                  ? 'First 200 events; additional matching events were recorded'
                  : 'Within the 200-event cap; outside changes and other operators excluded'}
            </dd>
          </div>
        </dl>
        <section aria-label="Native hourly average interval">
          <h4>Native hourly average interval</h4>
          {interval ? (
            <dl className="operations-facts">
              <div>
                <dt>Interval beginning</dt>
                <dd>{utcTime(interval.start_at)}</dd>
              </div>
              <div>
                <dt>Interval ending, excluded</dt>
                <dd>{utcTime(interval.end_at)}</dd>
              </div>
              <div>
                <dt>Retained average response time</dt>
                <dd>
                  {interval.value_seconds === null
                    ? 'Unknown'
                    : `${interval.value_seconds.toLocaleString('en-US', { maximumSignificantDigits: 8 })} s`}
                </dd>
              </div>
              <div>
                <dt>Value eligibility</dt>
                <dd>
                  {interval.eligible
                    ? 'Eligible retained hourly average'
                    : 'No eligible retained average'}
                </dd>
              </div>
              <div>
                <dt>Retained observation recorded</dt>
                <dd>{utcTime(interval.retained_at)}</dd>
              </div>
            </dl>
          ) : (
            <p>No verified native hourly average interval was returned.</p>
          )}
          <p className="monitoring-filter-help">
            An hourly average describes an interval, not an event at its beginning or ending. It is
            separate from the reported-time points above and does not establish request percentiles,
            service health or a cause.
          </p>
        </section>
      </details>
      {rows.native_trace_id ? (
        <p>
          <Link to={`/traces/${rows.native_trace_id}`}>Inspect the Server context operation</Link>
        </p>
      ) : null}
      <p className="monitoring-filter-help">
        Sources and clocks are independent. A selected host or database is comparison context;
        recorded Console aliases do not establish current physical targets or historical relations.
        Private Console events exclude other operators and changes outside Console. Request
        certainty stays separate from observed settings; this view neither applies nor settles a
        logging change.
      </p>
    </>
  )
}
