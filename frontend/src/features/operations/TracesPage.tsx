import { useSearchParams } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { operationsApi } from '../../api/operations'
import { DirectoryPagination } from '../directory/DirectoryPagination'
import { useOperationsQuery } from './useOperationsQuery'
import { OperationsState } from './OperationsState'
import { TraceFilters } from './TraceFilters'
import { TracesTable } from './TracesTable'
import { operationTime } from './format'

export function TracesPage() {
  const [params, setParams] = useSearchParams()
  const query = useOperationsQuery(
    'traces',
    [params.toString()],
    (signal) => operationsApi.traces(params, signal),
    {
      pollWhile: (data) => Boolean(data?.traces.some((trace) => trace.status === 'running')),
    },
  )
  function move(start: number) {
    const next = new URLSearchParams(params)
    next.set('start', String(start))
    setParams(next)
  }
  return (
    <>
      <TraceFilters
        key={`${params.get('status')}:${params.get('operation')}`}
        params={params}
        busy={query.isFetching}
        onFilter={setParams}
      />
      <div className="section-heading">
        <h2>Your recorded operations</h2>
        <button
          className="button button-secondary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={16} /> Refresh history
        </button>
      </div>
      <OperationsState
        loading={query.isPending}
        error={query.error}
        hasData={Boolean(query.data)}
      />
      {query.data ? (
        <>
          <p className="check-meta">
            {query.data.scope} · Read {operationTime(query.data.checked_at)}
          </p>
          <TracesTable traces={query.data.traces} />
          <DirectoryPagination
            page={{ ...query.data, start: Number(params.get('start') ?? 1) }}
            count={query.data.traces.length}
            busy={query.isFetching}
            label="Operation history pages"
            onMove={move}
          />
        </>
      ) : null}
      <p className="operations-limits">
        History records what the Console requested and observed. It does not trace an individual
        user's request through Portal, IIS, and a database.
      </p>
    </>
  )
}
