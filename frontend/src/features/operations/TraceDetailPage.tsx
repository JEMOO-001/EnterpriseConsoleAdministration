import { Link, useParams } from 'react-router-dom'
import { ArrowLeft, RefreshCw } from 'lucide-react'
import { operationsApi, validOperationId } from '../../api/operations'
import { OperationsState } from './OperationsState'
import { OperationStatus } from './OperationStatus'
import { TraceSteps } from './TraceSteps'
import { useOperationsQuery } from './useOperationsQuery'
import { operationDuration, operationName, operationTime } from './format'

export function TraceDetailPage() {
  const id = useParams().traceId ?? ''
  const valid = validOperationId(id)
  const query = useOperationsQuery('trace', [id], (signal) => operationsApi.trace(id, signal), {
    valid,
    pollWhile: (data) => data?.trace.status === 'running',
  })
  return (
    <>
      <Link className="back-link" to="/traces">
        <ArrowLeft size={15} /> All operation history
      </Link>
      {!valid ? (
        <div className="error-notice" role="alert">
          Choose an operation from your recorded history.
        </div>
      ) : (
        <>
          <OperationsState
            loading={query.isPending}
            error={query.error}
            hasData={Boolean(query.data)}
          />
          {query.data ? (
            <>
              <section className="operations-record">
                <div className="section-heading">
                  <h2>{operationName(query.data.trace.operation)}</h2>
                  <button
                    className="button button-secondary"
                    disabled={query.isFetching}
                    onClick={() => void query.refetch()}
                  >
                    <RefreshCw size={16} /> Refresh operation
                  </button>
                </div>
                <OperationStatus status={query.data.trace.status} />
                <p className="operation-actions">
                  <Link to={`/performance?trace=${query.data.trace.id}`}>
                    Inspect performance evidence
                  </Link>
                </p>
                <p className="operation-step-message">{query.data.trace.summary}</p>
                <dl className="operations-facts">
                  <div>
                    <dt>Trace ID</dt>
                    <dd>{query.data.trace.id}</dd>
                  </div>
                  <div>
                    <dt>Actor</dt>
                    <dd>{query.data.trace.actor}</dd>
                  </div>
                  <div>
                    <dt>Started</dt>
                    <dd>{operationTime(query.data.trace.started_at)}</dd>
                  </div>
                  <div>
                    <dt>Finished</dt>
                    <dd>{operationTime(query.data.trace.finished_at)}</dd>
                  </div>
                  <div>
                    <dt>Duration</dt>
                    <dd>{operationDuration(query.data.trace.duration_ms)}</dd>
                  </div>
                  <div>
                    <dt>Recorded steps</dt>
                    <dd>{query.data.trace.step_count}</dd>
                  </div>
                </dl>
                <p className="check-meta">{query.data.scope}</p>
              </section>
              <section className="operations-evidence" aria-labelledby="operation-steps-heading">
                <h2 id="operation-steps-heading">Recorded steps</h2>
                <TraceSteps steps={query.data.steps} />
              </section>
              {query.data.notes.length ? (
                <section className="inspection-limitations">
                  <h2>Evidence and recovery limits</h2>
                  <ul>
                    {query.data.notes.map((note, index) => (
                      <li key={`${index}-${note}`}>{note}</li>
                    ))}
                  </ul>
                </section>
              ) : null}
            </>
          ) : null}
        </>
      )}
    </>
  )
}
