import { useState, type FormEvent } from 'react'
import { operationTitles } from './format'

export function TraceFilters({
  params,
  busy,
  onFilter,
}: {
  params: URLSearchParams
  busy: boolean
  onFilter: (params: URLSearchParams) => void
}) {
  const [status, setStatus] = useState(params.get('status') ?? '')
  const [operation, setOperation] = useState(params.get('operation') ?? '')
  function submit(event: FormEvent) {
    event.preventDefault()
    const next = new URLSearchParams()
    if (status) next.set('status', status)
    if (operation.trim()) next.set('operation', operation.trim())
    onFilter(next)
  }
  return (
    <form className="content-filters" onSubmit={submit} aria-label="Filter operation history">
      <label>
        Status
        <select value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">All statuses</option>
          <option value="running">Running</option>
          <option value="succeeded">Completed</option>
          <option value="failed">Failed</option>
          <option value="cancelled">Cancelled</option>
          <option value="interrupted">Interrupted</option>
        </select>
      </label>
      <label>
        Operation
        <select value={operation} onChange={(event) => setOperation(event.target.value)}>
          <option value="">All operations</option>
          {Object.entries(operationTitles).map(([code, title]) => (
            <option key={code} value={code}>
              {title}
            </option>
          ))}
        </select>
      </label>
      <button className="button button-primary" disabled={busy} type="submit">
        Filter history
      </button>
    </form>
  )
}
