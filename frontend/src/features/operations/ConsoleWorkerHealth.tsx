import { RefreshCw } from 'lucide-react'
import { operationsApi } from '../../api/operations'
import { useOperationsQuery } from './useOperationsQuery'
import { OperationsState } from './OperationsState'
import { operationTime } from './format'

export function ConsoleWorkerHealth() {
  const query = useOperationsQuery('self-health', [], operationsApi.selfHealth, {
    pollWhile: () => true,
  })
  const data = query.data
  return (
    <section className="operations-record" aria-labelledby="console-worker-heading">
      <div className="section-heading">
        <h2 id="console-worker-heading">Console storage and worker</h2>
        <button
          className="button button-secondary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={16} /> Refresh Console status
        </button>
      </div>
      <OperationsState loading={query.isPending} error={query.error} hasData={Boolean(data)} />
      {data ? (
        <>
          <dl className="operations-facts">
            <div>
              <dt>History storage</dt>
              <dd>
                {data.storage.status === 'available' ? 'Available' : 'Unavailable'} ·{' '}
                {data.storage.engine === 'sqlite'
                  ? 'Local development database'
                  : 'PostgreSQL database'}
                <span className="table-secondary">{data.storage.message}</span>
              </dd>
            </div>
            <div>
              <dt>Collector worker</dt>
              <dd>
                {data.worker.status}
                <span className="table-secondary">{data.worker.message}</span>
              </dd>
            </div>
            <div>
              <dt>Your queued runs</dt>
              <dd>{data.worker.pending ?? 'Unknown'}</dd>
            </div>
            <div>
              <dt>Your running collectors</dt>
              <dd>{data.worker.running ?? 'Unknown'}</dd>
            </div>
            <div>
              <dt>Last successful run</dt>
              <dd>
                {data.worker.status === 'unavailable'
                  ? 'Unavailable'
                  : operationTime(data.worker.last_success_at)}
              </dd>
            </div>
            <div>
              <dt>Last failed run</dt>
              <dd>
                {data.worker.status === 'unavailable'
                  ? 'Unavailable'
                  : operationTime(data.worker.last_failure_at)}
              </dd>
            </div>
            <div>
              <dt>Last interrupted run</dt>
              <dd>
                {data.worker.status === 'unavailable'
                  ? 'Unavailable'
                  : operationTime(data.worker.last_interrupted_at)}
              </dd>
            </div>
          </dl>
          {data.limitations.length ? (
            <ul className="inspection-notes">
              {data.limitations.map((note, index) => (
                <li key={`${index}-${note}`}>{note}</li>
              ))}
            </ul>
          ) : null}
          <p className="check-meta">
            {data.scope} · Checked {operationTime(data.checked_at)}
          </p>
        </>
      ) : null}
    </section>
  )
}
