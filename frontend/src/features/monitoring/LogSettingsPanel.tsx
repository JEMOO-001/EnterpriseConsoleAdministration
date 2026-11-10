import { useId, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import type { MonitoringSource } from '../../api/monitoring'
import { RequestState } from '../../components/RequestState'
import { LogSettingsResults } from './LogSettingsResults'
import { useLogSettings } from './useLogSettings'
import { LogDebugPanel } from './LogDebugPanel'
import { invalidLoggingSelection, selectLoggingView } from './log-debug-selection'

export function LogSettingsPanel({ sources }: { sources: MonitoringSource[] }) {
  const headingId = useId()
  const helpId = useId()
  const [source, setSource] = useState('Portal')
  const [debugBusy, setDebugBusy] = useState(false)
  const [params, setParams] = useSearchParams()
  const remote = sources.filter((item) => item.logs && ['portal', 'server'].includes(item.kind))
  const view = selectLoggingView(
    remote.map((item) => item.key),
    source,
    params,
  )
  const selected = remote.find((item) => item.key === view.settingsSource)
  const selectedKey = selected?.key ?? ''
  const settings = useLogSettings(selectedKey)
  function rememberAction(id: string) {
    if (!id) setSource(selectedKey || 'Portal')
    setParams((current) => {
      const next = new URLSearchParams(current)
      if (id) {
        next.set('loggingAction', id)
        next.set('loggingSource', view.source)
      } else {
        next.delete('loggingAction')
        next.delete('loggingSource')
      }
      return next
    })
  }
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!debugBusy) settings.read()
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
            disabled={settings.busy || debugBusy || !remote.length}
            onChange={(event) => {
              setSource(event.target.value)
              setParams((current) => {
                const next = new URLSearchParams(current)
                next.delete('loggingAction')
                next.delete('loggingSource')
                return next
              })
            }}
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
          disabled={!settings.canRead || debugBusy}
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
      {view.invalid ? (
        <div className="error-notice" role="alert">
          <div>
            <p>{invalidLoggingSelection}</p>
            <button
              type="button"
              className="button button-secondary"
              onClick={() => rememberAction('')}
            >
              Close invalid saved selection
            </button>
          </div>
        </div>
      ) : (
        <LogDebugPanel
          source={view.source}
          actionId={view.actionId}
          readOnly={view.readOnly}
          blocked={settings.busy}
          onAction={rememberAction}
          onBusy={setDebugBusy}
        />
      )}
    </section>
  )
}
