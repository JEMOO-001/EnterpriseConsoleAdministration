import { useState } from 'react'
import { hostApi } from '../../api/hosts'
import { RequestState } from '../../components/RequestState'
import { WindowsResults } from './WindowsResults'
import { IisResults } from './IisResults'
import { useMonitoringQuery } from './useMonitoringQuery'

export function HostPage() {
  const [source, setSource] = useState('')
  const catalog = useMonitoringQuery('host-sources', [], hostApi.sources)
  const sources = catalog.data?.sources ?? []
  const selected = sources.some((item) => item.key === source) ? source : sources[0]?.key || ''
  const metrics = useMonitoringQuery(
    'host-metrics',
    [selected],
    (signal) => hostApi.metrics(selected, signal),
    false,
  )
  const result = metrics.data
  return (
    <>
      <h2>Windows & IIS</h2>
      <p className="monitoring-intro">
        Read telemetry from a configured agent using a separate backend credential and an explicit
        account grant. Sources must be configured on the agent before they can return evidence.
      </p>
      <RequestState loading={catalog.isPending} error={catalog.error} />
      {catalog.data ? <p>{catalog.data.message}</p> : null}
      {sources.length ? (
        <>
          <form
            className="content-filters monitoring-source-form"
            onSubmit={(event) => {
              event.preventDefault()
              void metrics.refetch()
            }}
          >
            <label>
              Agent source
              <select
                value={selected}
                disabled={metrics.isFetching}
                onChange={(event) => setSource(event.target.value)}
              >
                {sources.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.key} · {item.availability.replaceAll('_', ' ')}
                  </option>
                ))}
              </select>
            </label>
            <button className="button button-primary" disabled={metrics.isFetching || !selected}>
              {metrics.isFetching ? 'Reading host evidence…' : 'Inspect Windows & IIS'}
            </button>
          </form>
          <RequestState
            loading={metrics.isFetching}
            error={metrics.error}
            hasData={Boolean(result)}
          />
          {result ? (
            <>
              <section className="monitoring-evidence">
                <h3>
                  {result.source_ref} · {result.availability.replaceAll('_', ' ')}
                </h3>
                <p>{result.message}</p>
                <p className="monitoring-meta">
                  Checked: {new Date(result.checked_at).toLocaleString()} · Native sample:{' '}
                  {result.sampled_at
                    ? new Date(result.sampled_at).toLocaleString()
                    : 'Not reported'}{' '}
                  · {result.complete ? 'Configured evidence complete' : 'Coverage incomplete'}
                </p>
                {result.failure ? <p>{result.failure.replaceAll('_', ' ')}</p> : null}
                <ul className="scope-list">
                  {result.interpretation.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
              </section>
              {result.telemetry?.windows ? (
                <WindowsResults result={result.telemetry.windows} />
              ) : null}
              {result.telemetry?.iis ? (
                <IisResults
                  files={result.telemetry.iis.files}
                  checkedAt={result.telemetry.iis.checked_at}
                />
              ) : null}
            </>
          ) : (
            <p className="monitoring-meta">No agent query runs until you inspect the source.</p>
          )}
        </>
      ) : !catalog.isPending && !catalog.error ? (
        <section className="empty-state">
          <h3>No host sources available</h3>
          <p>
            Configure a verified HTTPS agent and an explicit backend read grant for your Portal
            account. Missing setup does not establish host health.
          </p>
        </section>
      ) : null}
    </>
  )
}
