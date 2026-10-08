import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { databaseApi } from '../../api/database'
import { RequestState } from '../../components/RequestState'
import { DatabaseResults } from './DatabaseResults'
import { useMonitoringQuery } from './useMonitoringQuery'
import { readSavedMetrics } from '../../api/metric-collections'
import { SavedMetricNotice } from './SavedMetricNotice'

export function DatabasePage() {
  const [params] = useSearchParams()
  const [source, setSource] = useState(params.get('source') ?? '')
  const [mode, setMode] = useState<'live' | 'saved'>('live')
  const catalog = useMonitoringQuery('database-sources', [], databaseApi.sources)
  const sources = catalog.data?.sources ?? []
  const selectedSource = sources.some((item) => item.key === source)
    ? source
    : sources[0]?.key || ''
  const metrics = useMonitoringQuery(
    'database-metrics',
    [selectedSource],
    (signal) => databaseApi.metrics(selectedSource, signal),
    false,
  )
  const latest = useMonitoringQuery(
    'metric-latest',
    ['database', selectedSource],
    (signal) => readSavedMetrics('database', selectedSource, signal),
    false,
  )
  const active = mode === 'saved' ? latest : metrics
  const result =
    mode === 'saved'
      ? latest.data?.kind === 'database'
        ? latest.data.report
        : undefined
      : metrics.data
  const busy = metrics.isFetching || latest.isFetching
  return (
    <>
      <h2>Database metrics</h2>
      <p className="monitoring-intro">
        Inspect aggregate readings from database sources explicitly assigned to your account. Native
        values show sessions, blocking and counters; they do not identify queries or establish a
        cause.
      </p>
      <RequestState loading={catalog.isPending} error={catalog.error} />
      {catalog.data ? <p>{catalog.data.message}</p> : null}
      {sources.length ? (
        <>
          <form
            className="content-filters monitoring-source-form"
            onSubmit={(event) => {
              event.preventDefault()
              setMode('live')
              void metrics.refetch()
            }}
          >
            <label>
              Database source
              <select
                value={selectedSource}
                disabled={busy}
                onChange={(event) => setSource(event.target.value)}
              >
                {sources.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.key} · {item.engine} · {item.availability.replaceAll('_', ' ')}
                  </option>
                ))}
              </select>
            </label>
            <button className="button button-primary" disabled={busy || !selectedSource}>
              {metrics.isFetching ? 'Reading metrics…' : 'Inspect database metrics'}
            </button>
            <button
              type="button"
              className="button button-secondary"
              disabled={busy || !selectedSource}
              onClick={() => {
                setMode('saved')
                void latest.refetch()
              }}
            >
              {latest.isFetching ? 'Reading saved metrics…' : 'Read saved metrics'}
            </button>
          </form>
          <RequestState
            loading={active.isFetching}
            error={active.error}
            hasData={Boolean(result)}
          />
          {mode === 'saved' && latest.data?.kind === 'database' ? (
            <SavedMetricNotice collection={latest.data} />
          ) : null}
          {result ? (
            <DatabaseResults result={result} />
          ) : (
            <p className="monitoring-meta">
              {mode === 'saved' && latest.data === null
                ? 'No saved database metrics for this account and source. Run a configured metric collector to retain observations.'
                : 'No native query runs until you inspect this source.'}
            </p>
          )}
        </>
      ) : !catalog.isPending && !catalog.error ? (
        <section className="empty-state">
          <h3>No database sources available</h3>
          <p>
            Configure a backend source and an explicit read grant for your Portal account. Missing
            setup does not establish database health.
          </p>
        </section>
      ) : null}
    </>
  )
}
