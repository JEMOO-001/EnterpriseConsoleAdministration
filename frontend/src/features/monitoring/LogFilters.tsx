import { useState, type FormEvent } from 'react'
import type { MonitoringSource } from '../../api/monitoring'
import { LogAdditionalFilters } from './LogAdditionalFilters'

function localTime(time: number) {
  const date = new Date(time)
  return new Date(time - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

export function LogFilters({
  sources,
  busy,
  onInspect,
  onLatest,
}: {
  sources: MonitoringSource[]
  busy: boolean
  onInspect: (params: string) => void
  onLatest: (source: string) => void
}) {
  const [source, setSource] = useState('Portal')
  const selected = sources.find((item) => item.key === source) ?? sources[0]
  const [initialTimes] = useState(() => {
    const now = Date.now()
    return { from: localTime(now - 3_600_000), to: localTime(now) }
  })
  const [error, setError] = useState('')
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const data = new FormData(event.currentTarget)
    const from = new Date(String(data.get('from_time')))
    const to = new Date(String(data.get('to_time')))
    if (
      !Number.isFinite(from.getTime()) ||
      !Number.isFinite(to.getTime()) ||
      to <= from ||
      to.getTime() - from.getTime() > 86_400_000
    ) {
      setError('Choose an increasing time window of at most 24 hours.')
      return
    }
    setError('')
    const params = new URLSearchParams()
    for (const [name, value] of data)
      if (typeof value === 'string' && value.trim()) params.set(name, value.trim())
    params.set('from_time', from.toISOString())
    params.set('to_time', to.toISOString())
    onInspect(params.toString())
  }
  return (
    <form className="content-filters monitoring-filters" onSubmit={submit}>
      <fieldset disabled={busy || !sources.length}>
        <label>
          Log source
          <select
            name="source"
            value={selected?.key ?? ''}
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
          From (local time)
          <input type="datetime-local" name="from_time" required defaultValue={initialTimes.from} />
        </label>
        <label>
          To (local time)
          <input type="datetime-local" name="to_time" required defaultValue={initialTimes.to} />
        </label>
        <label>
          Severity and above
          <select name="level" defaultValue="WARNING">
            {['SEVERE', 'WARNING', 'INFO', 'FINE', 'VERBOSE', 'DEBUG'].map((value) => (
              <option key={value}>{value}</option>
            ))}
          </select>
        </label>
        {selected ? <LogAdditionalFilters key={selected.key} kind={selected.kind} /> : null}
        <button className="button button-primary" type="submit">
          {busy ? 'Inspecting logs…' : 'Inspect logs'}
        </button>
        <button
          className="button button-secondary"
          type="button"
          onClick={() => selected && onLatest(selected.key)}
        >
          Read saved warnings
        </button>
      </fieldset>
      <p className="monitoring-filter-help">
        Within the last 90 days, up to 24 hours per query. Times are sent with their timezone.
        {selected?.kind === 'console'
          ? ' Console scans up to 200 available private operations; history retention can shorten coverage.'
          : selected?.kind === 'iis'
            ? ' IIS scans up to 600 retained snapshot records; complete historical coverage is unknown.'
            : ' Portal and Server scan up to 600 records. Allow up to 90 seconds.'}
      </p>
      {error ? <p role="alert">{error}</p> : null}
    </form>
  )
}
