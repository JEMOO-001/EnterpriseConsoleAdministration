import { Link } from 'react-router-dom'
import type { PerformanceDiagnosis } from '../../api/performance'
import { performanceDuration } from '../../api/performance'
import { OperationStatus } from '../operations/OperationStatus'
import { operationTime } from '../operations/format'
import { PerformanceSteps } from './PerformanceSteps'
import { PerformanceProbeEvidence } from './PerformanceProbeEvidence'

export function PerformanceReport({ diagnosis }: { diagnosis: PerformanceDiagnosis }) {
  const baseline = diagnosis.baseline
  return (
    <>
      <section className="operations-record">
        <h2>{diagnosis.operation_title}</h2>
        {diagnosis.probe ? (
          <p className="operations-limits">
            Console recording: <OperationStatus status={diagnosis.status} /> ·{' '}
            <strong>
              {diagnosis.probe.kind === 'server-information'
                ? 'Configured Server read'
                : 'Fixed Portal read'}{' '}
              {diagnosis.probe.status === 'completed' ? 'completed' : 'failed'}
            </strong>{' '}
            (HTTP {diagnosis.probe.http_status ?? 'Unknown'} / ArcGIS{' '}
            {diagnosis.probe.arcgis_code ?? 'Unknown'}).
          </p>
        ) : (
          <OperationStatus status={diagnosis.status} />
        )}
        <dl className="operations-facts">
          <div>
            <dt>Measured Console span</dt>
            <dd>{performanceDuration(diagnosis.duration_ms)}</dd>
          </div>
          <div>
            <dt>Wall-clock interval</dt>
            <dd>{performanceDuration(diagnosis.wall_duration_ms)}</dd>
          </div>
          <div>
            <dt>Started</dt>
            <dd>{operationTime(diagnosis.started_at)}</dd>
          </div>
          <div>
            <dt>Finished</dt>
            <dd>{operationTime(diagnosis.finished_at)}</dd>
          </div>
        </dl>
        <p className="check-meta">
          Read {operationTime(diagnosis.checked_at)} ·{' '}
          <Link to={`/traces/${diagnosis.trace_id}`}>Open private trace</Link>
        </p>
      </section>
      {diagnosis.probe ? <PerformanceProbeEvidence result={diagnosis.probe} retained /> : null}
      <section className="operations-evidence" aria-labelledby="performance-findings-heading">
        <h2 id="performance-findings-heading">Ranked evidence</h2>
        {diagnosis.findings.length ? (
          <ol className="operation-steps">
            {diagnosis.findings.map((finding, index) => (
              <li key={`${finding.code}:${index}`}>
                <span className="operation-step-number">{index + 1}</span>
                <div>
                  <strong>
                    {finding.evidence === 'observed'
                      ? 'Observed evidence'
                      : 'Historical comparison'}
                  </strong>
                  <p className="operation-step-message">{finding.message}</p>
                  <p className="check-meta">
                    {finding.error_class ? `Classification: ${finding.error_class} · ` : ''}
                    {finding.http_status !== null ? `HTTP ${finding.http_status} · ` : ''}
                    {finding.arcgis_code !== null ? `ArcGIS ${finding.arcgis_code} · ` : ''}
                    {finding.duration_ms !== null ? performanceDuration(finding.duration_ms) : ''}
                  </p>
                  {finding.step_ids.map((id) => (
                    <p key={id}>
                      <a href={`#performance-step-${id}`}>
                        Recorded step <code>{id}</code>
                      </a>
                    </p>
                  ))}
                </div>
              </li>
            ))}
          </ol>
        ) : (
          <p>No ranked failure or comparison finding is established by these records.</p>
        )}
      </section>
      <section className="operations-record" aria-labelledby="performance-baseline-heading">
        <h2 id="performance-baseline-heading">Earlier comparable Console operations</h2>
        <p className="operation-step-message">{baseline.selection}</p>
        <dl className="operations-facts">
          <div>
            <dt>Observed samples</dt>
            <dd>
              {baseline.sample_count} / {baseline.sample_limit}
            </dd>
          </div>
          <div>
            <dt>Candidate exclusions</dt>
            <dd>
              {baseline.excluded_count} / {baseline.candidate_count}
            </dd>
          </div>
          <div>
            <dt>Nearest-rank median</dt>
            <dd>{performanceDuration(baseline.median_ms)}</dd>
          </div>
          <div>
            <dt>Nearest-rank p95</dt>
            <dd>{performanceDuration(baseline.p95_ms)}</dd>
          </div>
        </dl>
        {baseline.availability === 'insufficient_history' ? (
          <p className="operations-limits">
            At least {baseline.minimum_samples} eligible earlier operations are required;
            comparisons remain unknown.
          </p>
        ) : null}
        <p className="operations-limits">{baseline.interpretation}</p>
        {baseline.sample_ids.length ? (
          <details className="collector-observations">
            <summary>Private baseline evidence</summary>
            <ul>
              {baseline.sample_ids.map((id) => (
                <li key={id}>
                  <Link to={`/traces/${id}`}>
                    <code>{id}</code>
                  </Link>
                </li>
              ))}
            </ul>
          </details>
        ) : null}
      </section>
      <PerformanceSteps diagnosis={diagnosis} />
      <section className="inspection-limitations">
        <h2>Interpretation and coverage</h2>
        <ul>
          {diagnosis.limitations.map((note) => (
            <li key={note}>{note}</li>
          ))}
        </ul>
      </section>
    </>
  )
}
