import { useId, useState } from 'react'
import type { CaptureOperationStatus, CohortHistoryItem } from '../../api/cohort-history'

const statuses: Record<CaptureOperationStatus, string> = {
  running: 'Running',
  succeeded: 'Succeeded',
  failed: 'Failed',
  cancelled: 'Cancelled',
  interrupted: 'Interrupted',
}
const utc = (value: string) => value.replace('T', ' ').replace(/(?:Z|[+-]00:00)$/, ' UTC')

export function CohortHistoryList({
  items,
  selectedId,
  choose,
}: {
  items: CohortHistoryItem[]
  selectedId?: string
  choose: (item: CohortHistoryItem) => void
}) {
  const id = useId()
  const [text, setText] = useState('')
  const [status, setStatus] = useState('')
  const [page, setPage] = useState(0)
  const filtered = items.filter(
    (item) =>
      (!status || item.status === status) &&
      `${item.probe} ${item.source}`.includes(text.trim().toLowerCase()),
  )
  const start = Math.min(page * 25, Math.max(0, Math.ceil(filtered.length / 25) - 1) * 25)
  const visible = filtered.slice(start, start + 25)
  return (
    <>
      <div className="content-filters">
        <label htmlFor={`${id}-text`}>
          Filter loaded captures
          <input
            id={`${id}-text`}
            value={text}
            placeholder="Probe or source alias"
            onChange={(event) => {
              setText(event.target.value)
              setPage(0)
            }}
          />
        </label>
        <label htmlFor={`${id}-status`}>
          Operation outcome
          <select
            id={`${id}-status`}
            value={status}
            onChange={(event) => {
              setStatus(event.target.value)
              setPage(0)
            }}
          >
            <option value="">All outcomes</option>
            {Object.entries(statuses).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
      </div>
      {visible.length ? (
        <div
          className="table-scroll"
          role="region"
          tabIndex={0}
          aria-label="Private saved query capture operations"
        >
          <table className="probe-table usage-points-table hour-evidence-table">
            <caption>
              Recorded operations; query outcomes and comparisons are verified when opened.
            </caption>
            <thead>
              <tr>
                <th scope="col">Recorded probe / source</th>
                <th scope="col">Capture started (UTC)</th>
                <th scope="col">Operation finished (UTC)</th>
                <th scope="col">Operation outcome</th>
                <th scope="col">Inspect</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((item) => (
                <tr key={item.trace_id}>
                  <th scope="row">
                    {item.probe}
                    <p className="monitoring-filter-help">{item.source}</p>
                  </th>
                  <td>{utc(item.started_at)}</td>
                  <td>{item.finished_at ? utc(item.finished_at) : 'Not finished at this read'}</td>
                  <td>{statuses[item.status]}</td>
                  <td>
                    <button
                      className="button button-secondary"
                      disabled={selectedId === item.trace_id}
                      onClick={() => choose(item)}
                      aria-label={`Open saved evidence for ${item.probe}, ${utc(item.started_at)}`}
                    >
                      {selectedId === item.trace_id
                        ? 'Viewing saved evidence'
                        : 'Open saved evidence'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>
          {items.length
            ? 'No loaded captures match these filters.'
            : 'No saved captures started in this hour. History coverage remains unknown.'}
        </p>
      )}
      <nav className="pagination" aria-label="Saved capture pages">
        <span>
          {filtered.length
            ? `${start + 1}–${start + visible.length} of ${filtered.length} loaded records`
            : '0 loaded records'}
        </span>
        <button
          className="button button-secondary"
          disabled={start === 0}
          onClick={() => setPage(Math.max(0, page - 1))}
        >
          Previous
        </button>
        <button
          className="button button-secondary"
          disabled={start + visible.length >= filtered.length}
          onClick={() => setPage(page + 1)}
        >
          Next
        </button>
      </nav>
    </>
  )
}
