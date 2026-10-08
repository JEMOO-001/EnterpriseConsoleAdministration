import { useState, type FormEvent } from 'react'
import type { MonitoringSource } from '../../api/monitoring'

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
          <select name="source" value={source} onChange={(event) => setSource(event.target.value)}>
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
        <details className="monitoring-filter-details">
          <summary>Additional filters</summary>
          <div>
            <label>
              Machine
              <input name="machine" maxLength={128} />
            </label>
            <label>
              Service
              <input name="service" maxLength={256} />
            </label>
            <label>
              Portal username
              <input name="user" maxLength={128} />
            </label>
            <label>
              Request ID
              <input name="request_id" maxLength={64} pattern="[a-zA-Z0-9_-]*" />
            </label>
            <label>
              Component
              <select key={source} name="component" defaultValue="">
                <option value="">Any supported component</option>
                {(source === 'Portal'
                  ? ['SHARING', 'PORTAL ADMIN', 'PORTAL']
                  : ['ADMIN', 'REST', 'SERVER', 'SOAP', 'DATA STORE']
                ).map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            </label>
            <label>
              Diagnostic text
              <input name="text" maxLength={120} aria-describedby="log-text-help" />
            </label>
          </div>
          <p id="log-text-help">
            Text searches match projected diagnostic summaries and codes. Original messages are
            withheld.
          </p>
        </details>
        <button className="button button-primary" type="submit">
          {busy ? 'Inspecting logs…' : 'Inspect logs'}
        </button>
        <button className="button button-secondary" type="button" onClick={() => onLatest(source)}>
          Read saved warnings
        </button>
      </fieldset>
      <p className="monitoring-filter-help">
        Within the last 90 days, up to 24 hours per query and 600 scanned records. Times are sent
        with their timezone. Allow up to 90 seconds.
      </p>
      {error ? <p role="alert">{error}</p> : null}
    </form>
  )
}
