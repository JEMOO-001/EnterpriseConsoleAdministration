import type { HistoryResolution } from '../../api/usage-history'

export function HistoryWindowForm({
  resolution,
  days,
  ending,
  busy,
  valid,
  onResolution,
  onDays,
  onEnding,
  onRead,
}: {
  resolution: HistoryResolution
  days: number
  ending: string
  busy: boolean
  valid: boolean
  onResolution: (value: HistoryResolution) => void
  onDays: (value: number) => void
  onEnding: (value: string) => void
  onRead: () => void
}) {
  return (
    <form
      className="content-filters monitoring-source-form"
      onSubmit={(event) => {
        event.preventDefault()
        if (valid) onRead()
      }}
    >
      <label>
        Bucket size
        <select
          value={resolution}
          disabled={busy}
          onChange={(event) => onResolution(event.target.value as HistoryResolution)}
        >
          <option value="hourly">One hour</option>
          <option value="five_minutes">Five minutes</option>
        </select>
      </label>
      <label>
        Window length
        <select
          value={days}
          disabled={busy}
          onChange={(event) => onDays(Number(event.target.value))}
        >
          {(resolution === 'hourly' ? [1, 7, 30, 90] : [1, 7]).map((span) => (
            <option key={span} value={span}>
              {span} {span === 1 ? 'day' : 'days'}
            </option>
          ))}
        </select>
      </label>
      <label>
        Window ending (UTC)
        <input
          type="datetime-local"
          value={ending}
          disabled={busy}
          required
          onChange={(event) => onEnding(event.target.value)}
          aria-describedby="history-window-help"
        />
      </label>
      <button className="button button-primary" disabled={busy || !valid}>
        {busy ? 'Reading history…' : 'Read retained history'}
      </button>
      <p id="history-window-help" className="monitoring-filter-help">
        The ending rounds down to a UTC bucket boundary. Browse older windows within the retained
        year. Each read verifies the current report before returning your private history.
      </p>
    </form>
  )
}
