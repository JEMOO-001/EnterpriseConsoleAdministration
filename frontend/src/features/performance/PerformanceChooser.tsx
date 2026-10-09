import { useSearchParams } from 'react-router-dom'
import { DirectoryPagination } from '../directory/DirectoryPagination'
import { OperationsState } from '../operations/OperationsState'
import { operationName, operationTime } from '../operations/format'
import type { usePerformanceHistory } from './usePerformanceHistory'

export function PerformanceChooser({ page }: { page: ReturnType<typeof usePerformanceHistory> }) {
  const [params, setParams] = useSearchParams()
  const start = params.get('start') ?? '1'
  const selected = params.get('trace') ?? ''
  function move(nextStart: number) {
    const next = new URLSearchParams(params)
    next.set('start', String(nextStart))
    setParams(next)
  }
  return (
    <section aria-labelledby="performance-selection-heading">
      <h2 id="performance-selection-heading">Choose a recorded operation</h2>
      <OperationsState loading={page.isPending} error={page.error} hasData={Boolean(page.data)} />
      {page.data ? (
        <>
          <div className="content-filters">
            <label>
              Your private operation
              <select
                value={selected}
                disabled={page.isFetching}
                onChange={(event) => {
                  const next = new URLSearchParams(params)
                  if (event.target.value) next.set('trace', event.target.value)
                  else next.delete('trace')
                  setParams(next)
                }}
              >
                <option value="">Choose an operation</option>
                {selected && !page.data.traces.some((trace) => trace.id === selected) ? (
                  <option value={selected}>Selected trace {selected}</option>
                ) : null}
                {page.data.traces.map((trace) => (
                  <option key={trace.id} value={trace.id}>
                    {operationName(trace.operation)} · {operationTime(trace.started_at)} ·{' '}
                    {trace.operation === 'performance.portal_information' ||
                    trace.operation === 'performance.portal_search' ||
                    trace.operation === 'performance.server_information' ||
                    trace.operation === 'performance.service_empty_count'
                      ? `Console recording: ${trace.status}`
                      : trace.status}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <DirectoryPagination
            page={{ ...page.data, start: Number(start) }}
            count={page.data.traces.length}
            busy={page.isFetching}
            label="Performance operation pages"
            onMove={move}
          />
          {!page.data.traces.length ? <p>No retained operations on this page.</p> : null}
        </>
      ) : null}
    </section>
  )
}
