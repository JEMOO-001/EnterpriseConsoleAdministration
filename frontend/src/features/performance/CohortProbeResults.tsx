import { Link } from 'react-router-dom'
import type { CohortExecution, CohortReason } from '../../api/cohort-types'

const reasons: Record<CohortReason, string> = {
  pending: 'The capture has not been sealed. Comparison eligibility is unknown.',
  admitted:
    'The sampled observations agreed and this successful query is eligible for its observed segment.',
  observation_unavailable:
    'A required registration, lifecycle or layer observation could not be established.',
  observations_changed: 'The before and after observations differed. This measurement is excluded.',
  query_failed: 'The fixed query failed. Failed queries are excluded from comparisons.',
  clock_changed: 'The Console clock order could not be established. This measurement is excluded.',
  overlap: 'This capture overlapped another recorded attempt. This measurement is excluded.',
  superseded: 'A newer capture started before this one was sealed. This measurement is excluded.',
  trace_not_successful: 'The operation did not finish with a verified successful trace.',
  capture_missing: 'The required capture evidence was not durably recorded.',
  predecessor_gap: 'A retained predecessor could not be established. This measurement is excluded.',
}

const utc = (value: string) => value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')

export function CohortProbeResults({ result }: { result: CohortExecution }) {
  const { query, report } = result
  const baseline = report?.baseline
  return (
    <>
      <dl className="operations-facts">
        <div>
          <dt>Fixed query outcome</dt>
          <dd>{query.status === 'completed' ? 'Completed · returned zero' : 'Failed'}</dd>
        </div>
        <div>
          <dt>Query-only Console duration</dt>
          <dd>{query.duration_ms === null ? 'Unavailable' : `${query.duration_ms} ms`}</dd>
        </div>
        <div>
          <dt>Query observation time</dt>
          <dd>{utc(query.checked_at)}</dd>
        </div>
        <div>
          <dt>Observed cohort eligibility</dt>
          <dd>
            {report?.eligibility === 'eligible'
              ? 'Eligible'
              : report?.eligibility === 'ineligible'
                ? 'Excluded'
                : 'Unknown'}
          </dd>
        </div>
      </dl>
      <p>
        {report
          ? reasons[report.reason]
          : 'The query outcome was received, but its retained cohort evidence could not be read. No baseline is established.'}
      </p>
      {baseline?.status === 'available' ? (
        <dl className="operations-facts">
          <div>
            <dt>Prior successful queries</dt>
            <dd>{baseline.sample_count}</dd>
          </div>
          <div>
            <dt>Prior query median</dt>
            <dd>{baseline.median_duration_ms} ms</dd>
          </div>
          <div>
            <dt>Selected query minus median</dt>
            <dd>{baseline.difference_ms} ms</dd>
          </div>
          <div>
            <dt>Prior observation range</dt>
            <dd>
              {utc(baseline.oldest_sample_at!)} – {utc(baseline.newest_sample_at!)}
            </dd>
          </div>
        </dl>
      ) : baseline?.reason === 'insufficient_history' ? (
        <p>
          {baseline.sample_count} prior successful measurements are retained in this observed
          segment. At least five are required for a comparison. Old probes are not backfilled.
        </p>
      ) : null}
      <p className="operations-limits">
        This measures the fixed query through the configured public route, including its request
        queue, transport, reading and validation. Supporting observations and recording are
        separate. Matching samples do not establish physical service continuity, an unchanged
        deployment, component health or the cause of a slowdown.
      </p>
      <p>
        <Link to={`/traces/${result.traceId}`}>Inspect this private capture operation</Link>
      </p>
    </>
  )
}
