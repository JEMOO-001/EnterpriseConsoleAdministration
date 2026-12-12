import { useId } from 'react'
import type { PerformanceProbeResult } from '../../api/performance-probe-types'
import { networkPhaseLabels } from '../../api/performance-probe-types'
import { performanceDuration } from '../../api/performance'
import { operationTime } from '../operations/format'

export function PerformanceProbeEvidence({
  result,
  retained = false,
}: {
  result: PerformanceProbeResult
  retained?: boolean
}) {
  const heading = useId()
  const phases = result.network_phases
  return (
    <section className="operations-evidence" aria-labelledby={heading}>
      <h2 id={heading}>{retained ? 'Retained fixed probe evidence' : 'Fixed probe result'}</h2>
      <p>
        <strong>{result.label}</strong> ·{' '}
        {result.kind === 'service-empty-count'
          ? result.status === 'completed'
            ? 'Query completed'
            : 'Query failed'
          : result.status === 'completed'
            ? 'Read completed'
            : 'Read failed'}
      </p>
      <dl className="operations-facts">
        {result.source_key ? (
          <div>
            <dt>Configured source alias</dt>
            <dd>
              <code>{result.source_key}</code>
            </dd>
          </div>
        ) : null}
        {result.kind === 'service-empty-count' ? (
          <>
            <div>
              <dt>Configured service probe alias</dt>
              <dd>
                <code>{result.service_key}</code>
              </dd>
            </div>
            <div>
              <dt>Returned feature count</dt>
              <dd>
                {result.status === 'completed' && result.returned_count === 0 ? 0 : 'Unknown'}
              </dd>
            </div>
          </>
        ) : null}
        <div>
          <dt>Console probe span</dt>
          <dd>{performanceDuration(result.duration_ms)}</dd>
        </div>
        <div>
          <dt>HTTP / ArcGIS</dt>
          <dd>
            {result.http_status ?? 'Unknown'} / {result.arcgis_code ?? 'Unknown'}
          </dd>
        </div>
        <div>
          <dt>Failure classification</dt>
          <dd>{result.error_class ?? 'None reported'}</dd>
        </div>
        <div>
          <dt>Captured</dt>
          <dd>{operationTime(result.checked_at)}</dd>
        </div>
      </dl>
      <p className="operations-limits">
        Native event coverage:{' '}
        {phases.status === 'complete' ? 'All supported phases observed' : 'Partial'}. Connection
        reuse can omit connection and TLS observations. Missing measurements stay unknown.
      </p>
      {phases.phases.length ? (
        <div className="table-scroll" tabIndex={0} role="region" aria-labelledby={heading}>
          <table className="probe-table operations-table">
            <caption className="sr-only">
              Native network phase observations for {result.label}
            </caption>
            <thead>
              <tr>
                <th scope="col">Phase</th>
                <th scope="col">Observation</th>
                <th scope="col">Started</th>
                <th scope="col">Finished</th>
                <th scope="col">Measured interval</th>
              </tr>
            </thead>
            <tbody>
              {phases.phases.map((phase) => (
                <tr key={phase.cycle}>
                  <td>{phase.label}</td>
                  <td>
                    {phase.status}
                    {phase.error_class ? ` · ${phase.error_class}` : ''}
                    {phase.issues.length ? ' · Limited evidence' : ''}
                  </td>
                  <td>{operationTime(phase.started_at)}</td>
                  <td>{operationTime(phase.finished_at)}</td>
                  <td>{performanceDuration(phase.duration_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No native transport phases were observed for this run.</p>
      )}
      {phases.unobserved_phase_codes.length ? (
        <p className="operations-limits">
          Unobserved:{' '}
          {phases.unobserved_phase_codes.map((code) => networkPhaseLabels[code]).join('; ')}.
        </p>
      ) : null}
      <details className="collector-observations">
        <summary>Coverage and interpretation</summary>
        {phases.issues.length ? (
          <p>
            Observation limits:{' '}
            {phases.issues.map((issue) => issue.replaceAll('_', ' ')).join('; ')}.
          </p>
        ) : null}
        <ul>
          {result.limitations.map((note, index) => (
            <li key={`${index}-${note}`}>{note}</li>
          ))}
        </ul>
      </details>
    </section>
  )
}
