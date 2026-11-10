import { useState } from 'react'
import { databaseApi } from '../../api/database'
import { hostApi } from '../../api/hosts'
import type { MetricKind } from '../../api/metric-history'
import type { UsageAssociationDestination } from '../../api/usage-associations'
import { RequestState } from '../../components/RequestState'
import { useMonitoringQuery } from './useMonitoringQuery'
import { useMetricCaptureHistory } from './useMetricCaptureHistory'
import { MetricCaptureResults } from './MetricCaptureResults'
import { UsageAssociationsPanel } from './UsageAssociationsPanel'

export function MetricCapturePanel({
  hourField,
  busy,
  source: usageSource,
  reportRef,
  resourceRef,
}: {
  hourField: string
  busy: boolean
  source: string
  reportRef: string
  resourceRef: string
}) {
  const [kind, setKind] = useState<MetricKind>('host')
  const [source, setSource] = useState('')
  const hosts = useMonitoringQuery('host-sources', [], hostApi.sources)
  const databases = useMonitoringQuery('database-sources', [], databaseApi.sources)
  const catalog = kind === 'host' ? hosts : databases
  const sources = catalog.data?.sources ?? []
  const selected = sources.some((item) => item.key === source) ? source : (sources[0]?.key ?? '')
  const history = useMetricCaptureHistory(kind, selected, hourField)
  const pending = busy || history.busy
  const result = !catalog.error && !catalog.isFetching ? history.data : undefined
  function canSelect(destination: UsageAssociationDestination) {
    const granted = destination.kind === 'host' ? hosts : databases
    return (
      !pending &&
      !granted.isFetching &&
      !granted.error &&
      Boolean(granted.data?.sources.some((item) => item.key === destination.source))
    )
  }
  function chooseAssociatedSource(destination: UsageAssociationDestination) {
    if (!canSelect(destination)) return
    setKind(destination.kind)
    setSource(destination.source)
  }
  return (
    <section className="usage-series" aria-labelledby="metric-capture-heading">
      <h3 id="metric-capture-heading">Host and database captures for this hour</h3>
      <p id="metric-capture-help" className="monitoring-intro">
        Choose a source you want to compare with the service evidence above. This reads private
        saved captures from the same UTC hour; it does not take a new native sample. Source
        association, continuous coverage and the cause of a slowdown remain unverified. Native
        sample times may fall outside the capture hour.
      </p>
      <UsageAssociationsPanel
        source={usageSource}
        reportRef={reportRef}
        resourceRef={resourceRef}
        busy={pending}
        selectedKind={kind}
        selectedSource={selected}
        canSelect={canSelect}
        onSelect={chooseAssociatedSource}
      />
      <form
        className="content-filters monitoring-source-form"
        onSubmit={(event) => {
          event.preventDefault()
          if (!busy) history.read()
        }}
      >
        <label>
          Metric source type
          <select
            value={kind}
            disabled={pending}
            onChange={(event) => {
              setKind(event.target.value as MetricKind)
              setSource('')
            }}
          >
            <option value="host">Windows host</option>
            <option value="database">Database</option>
          </select>
        </label>
        <label>
          Granted source
          <select
            value={selected}
            disabled={pending || !sources.length}
            onChange={(event) => setSource(event.target.value)}
          >
            {!sources.length ? (
              <option value="">No granted sources</option>
            ) : (
              sources.map((item) => (
                <option key={item.key} value={item.key}>
                  {item.key}
                </option>
              ))
            )}
          </select>
        </label>
        <button
          className="button button-primary"
          disabled={pending || !history.canRead || catalog.isFetching}
          aria-describedby="metric-capture-help"
        >
          {history.busy ? 'Reading saved captures…' : 'Read saved captures'}
        </button>
      </form>
      <RequestState
        loading={catalog.isFetching || history.busy}
        error={catalog.error || history.error}
        hasData={Boolean(result)}
      />
      {!history.valid ? (
        <p className="monitoring-meta">
          Choose a completed UTC hour within the last 14 days in the hour field above.
        </p>
      ) : null}
      {!catalog.isFetching && !catalog.error && !sources.length ? (
        <p>No currently granted sources of this type are configured.</p>
      ) : null}
      {result ? <MetricCaptureResults result={result} /> : null}
    </section>
  )
}
