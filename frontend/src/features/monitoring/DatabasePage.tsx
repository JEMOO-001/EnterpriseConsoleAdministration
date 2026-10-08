import { useState } from 'react'
import { databaseApi } from '../../api/database'
import { RequestState } from '../../components/RequestState'
import { DatabaseResults } from './DatabaseResults'
import { useMonitoringQuery } from './useMonitoringQuery'

export function DatabasePage() {
  const [source, setSource] = useState('')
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
              void metrics.refetch()
            }}
          >
            <label>
              Database source
              <select
                value={selectedSource}
                disabled={metrics.isFetching}
                onChange={(event) => setSource(event.target.value)}
              >
                {sources.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.key} · {item.engine} · {item.availability.replaceAll('_', ' ')}
                  </option>
                ))}
              </select>
            </label>
            <button
              className="button button-primary"
              disabled={metrics.isFetching || !selectedSource}
            >
              {metrics.isFetching ? 'Reading metrics…' : 'Inspect database metrics'}
            </button>
          </form>
          <RequestState
            loading={metrics.isFetching}
            error={metrics.error}
            hasData={Boolean(metrics.data)}
          />
          {metrics.data ? (
            <DatabaseResults result={metrics.data} />
          ) : (
            <p className="monitoring-meta">No native query runs until you inspect this source.</p>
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
