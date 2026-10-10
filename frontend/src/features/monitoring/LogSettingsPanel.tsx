import { useId, useState, type FormEvent } from 'react'
import type { MonitoringSource } from '../../api/monitoring'
import { RequestState } from '../../components/RequestState'
import { LogSettingsResults } from './LogSettingsResults'
import { useLogSettings } from './useLogSettings'

export function LogSettingsPanel({ sources }: { sources: MonitoringSource[] }) {
  const headingId = useId()
  const helpId = useId()
  const [source, setSource] = useState('Portal')
  const remote = sources.filter((item) => item.logs && ['portal', 'server'].includes(item.kind))
  const selected = remote.find((item) => item.key === source) ?? remote[0]
  const settings = useLogSettings(selected?.key ?? '')
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    settings.read()
  }
  return (
    <section className="usage-series" aria-labelledby={headingId}>
      <h3 id={headingId}>Current logging settings</h3>
      <p id={helpId} className="monitoring-intro">
        Explicitly read the selected source's logging level and retention settings. Missing values
        stay unknown. Allow up to 90 seconds for source verification and the read.
      </p>
      <form className="content-filters monitoring-source-form" onSubmit={submit}>
        <label>
          Settings source
          <select
            value={selected?.key ?? ''}
            disabled={settings.busy || !remote.length}
            onChange={(event) => setSource(event.target.value)}
          >
            {remote.map((item) => (
              <option key={item.key} value={item.key}>
                {item.label}
              </option>
            ))}
          </select>
        </label>
        <button
          type="submit"
          className="button button-primary"
          disabled={!settings.canRead}
          aria-describedby={helpId}
        >
          {settings.busy ? 'Reading logging settings…' : 'Read current settings'}
        </button>
      </form>
      <RequestState
        loading={settings.busy}
        error={settings.error}
        hasData={Boolean(settings.data)}
      />
      {settings.data ? <LogSettingsResults result={settings.data} /> : null}
    </section>
  )
}
