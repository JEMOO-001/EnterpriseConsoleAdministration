import type { TraceStep } from '../../api/operations-types'
import { OperationStatus } from './OperationStatus'
import { operationDuration, operationName, operationTime } from './format'

export function TraceSteps({ steps }: { steps: TraceStep[] }) {
  if (!steps.length)
    return <p className="muted">No individual steps have been recorded for this operation.</p>
  return (
    <ol className="operation-steps">
      {steps.map((step) => (
        <li key={step.id}>
          <div className="operation-step-number" aria-label={`Step ${step.number}`}>
            {step.number}
          </div>
          <div className="operation-step-content">
            <div className="operation-step-heading">
              <h3>{operationName(step.name)}</h3>
              <OperationStatus status={step.status} />
            </div>
            <p className="operation-step-message">{step.message}</p>
            <dl className="operation-step-facts">
              <div>
                <dt>Duration</dt>
                <dd>{operationDuration(step.duration_ms)}</dd>
              </div>
              <div>
                <dt>Started</dt>
                <dd>{operationTime(step.started_at)}</dd>
              </div>
              {step.method || step.endpoint ? (
                <div>
                  <dt>Request</dt>
                  <dd>
                    {step.method} {step.endpoint ? operationName(step.endpoint) : ''}
                  </dd>
                </div>
              ) : null}
              {step.http_status !== null ? (
                <div>
                  <dt>HTTP status</dt>
                  <dd>{step.http_status}</dd>
                </div>
              ) : null}
              {step.target ? (
                <div>
                  <dt>Item or group ID</dt>
                  <dd>{step.target}</dd>
                </div>
              ) : null}
              {step.arcgis_code !== null ? (
                <div>
                  <dt>ArcGIS error code</dt>
                  <dd>{step.arcgis_code}</dd>
                </div>
              ) : null}
              {step.error_class ? (
                <div>
                  <dt>Error class</dt>
                  <dd>{step.error_class}</dd>
                </div>
              ) : null}
              <div>
                <dt>Retries</dt>
                <dd>{step.retries}</dd>
              </div>
            </dl>
            {step.recovery ? (
              <p className="next-step">
                <strong>Next step:</strong> {step.recovery}
              </p>
            ) : null}
          </div>
        </li>
      ))}
    </ol>
  )
}
