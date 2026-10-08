import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { LogLevel, MonitoringSource } from '../../api/monitoring'
import { LogResults } from './LogResults'
import { useLogTail } from './useLogTail'

export function LogTailPanel({ sources }: { sources: MonitoringSource[] }) {
  const [source, setSource] = useState('')
  const [level, setLevel] = useState<LogLevel>('WARNING')
  const selected = sources.some((item) => item.key === source) ? source : sources[0]?.key || ''
  const tail = useLogTail()
  const active = tail.state === 'connecting' || tail.state === 'running'
  return (
    <section className="log-tail-panel" aria-label="Live log tail">
      <h3>Live tail</h3>
      <p className="monitoring-intro">
        Poll a recent two-minute source window over a session-bound connection. Windows refresh
        after each read plus 15 seconds. Paging, polling and source retention can omit events.
      </p>
      <form
        className="content-filters monitoring-source-form"
        onSubmit={(event) => {
          event.preventDefault()
          if (selected) tail.start({ source: selected, level })
        }}
      >
        <label>
          Tail source
          <select
            value={selected}
            disabled={active}
            onChange={(event) => setSource(event.target.value)}
          >
            {sources.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <label>
          Tail minimum level
          <select
            value={level}
            disabled={active}
            onChange={(event) => setLevel(event.target.value as LogLevel)}
          >
            {(['SEVERE', 'WARNING', 'INFO', 'FINE', 'VERBOSE', 'DEBUG'] as const).map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        <button className="button button-primary" disabled={active || !selected}>
          Start tail
        </button>
        <button
          className="button button-secondary"
          type="button"
          disabled={!active}
          onClick={tail.stop}
        >
          Stop tail
        </button>
      </form>
      <p className="monitoring-meta" role="status">
        {tail.message || 'Tail is stopped. No source polling runs until you start it.'}
      </p>
      {tail.selection ? (
        <p className="monitoring-meta">
          Selected: {tail.selection.source} · {tail.selection.level}
        </p>
      ) : null}
      {tail.frame ? (
        <>
          <p>{tail.frame.interpretation}</p>
          <Link className="inspection-link" to={`/traces/${tail.frame.trace_id}`}>
            Inspect this window’s Console trace
          </Link>
          <LogResults inspection={tail.frame.inspection} />
        </>
      ) : null}
    </section>
  )
}
