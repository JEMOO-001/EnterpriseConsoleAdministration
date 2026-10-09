import type { PerformanceDiagnosis } from '../../api/performance'
import { performanceDuration } from '../../api/performance'
import { operationTime } from '../operations/format'

export function PerformanceSteps({ diagnosis }: { diagnosis: PerformanceDiagnosis }) {
  return (
    <section className="operations-evidence" aria-labelledby="performance-steps-heading">
      <h2 id="performance-steps-heading">Recorded step timeline</h2>
      <p className="operations-limits">
        Measured spans and wall-clock timestamps are separate evidence. Overlapping steps are never
        added together. Missing measurements remain unknown.
      </p>
      {diagnosis.steps.length ? (
        <div
          className="table-scroll"
          tabIndex={0}
          role="region"
          aria-label="Recorded performance steps"
        >
          <table className="probe-table operations-table">
            <caption className="sr-only">
              Recorded performance steps and their native timing evidence
            </caption>
            <thead>
              <tr>
                <th scope="col">Step</th>
                <th scope="col">Outcome</th>
                <th scope="col">Started</th>
                <th scope="col">Finished</th>
                <th scope="col">Measured span</th>
                <th scope="col">HTTP / ArcGIS</th>
              </tr>
            </thead>
            <tbody>
              {diagnosis.steps.map((step) => (
                <tr key={step.id} id={`performance-step-${step.id}`}>
                  <td>
                    {step.number}. {step.label}
                    <br />
                    <span className="table-secondary">{step.id}</span>
                  </td>
                  <td>
                    {step.status}
                    {!step.timing_consistent ? ' · Timing inconsistent' : ''}
                  </td>
                  <td>{operationTime(step.started_at)}</td>
                  <td>{operationTime(step.finished_at)}</td>
                  <td>{performanceDuration(step.duration_ms)}</td>
                  <td>
                    {step.http_status ?? 'Unknown'} / {step.arcgis_code ?? 'Unknown'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>No recorded step timings are available.</p>
      )}
      <p className="operations-limits">
        Projected steps: {diagnosis.steps.length} · Omitted: {diagnosis.omitted_step_count} ·
        Recorded step coverage: {diagnosis.recorded_steps_complete ? 'Complete' : 'Incomplete'} ·
        Wall-clock timeline:{' '}
        {diagnosis.timeline_consistent ? 'Consistent' : 'Unknown or inconsistent'}
      </p>
      {diagnosis.wall_clock_gaps.length ? (
        <details className="collector-observations">
          <summary>Wall-clock intervals without a recorded step</summary>
          <ul>
            {diagnosis.wall_clock_gaps.map((gap) => (
              <li key={`${gap.started_at}:${gap.finished_at}`}>
                {operationTime(gap.started_at)} – {operationTime(gap.finished_at)} · Wall-clock
                interval {performanceDuration(gap.wall_duration_ms)}. {gap.interpretation}
              </li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  )
}
