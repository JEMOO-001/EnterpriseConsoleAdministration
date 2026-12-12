import { useState } from 'react'
import { monitoringApi } from '../../api/monitoring'
import { historyApi, type HistoryResolution } from '../../api/usage-history'
import { RequestState } from '../../components/RequestState'
import { useMonitoringQuery } from './useMonitoringQuery'
import { SourceEvidence } from './SourceEvidence'
import { metricLabels } from './metric-labels'
import { historyWindow, utcField } from './history-window'
import { HistoryWindowForm } from './HistoryWindowForm'
import { HistoryResults } from './HistoryResults'
import { UsageComparisonPanel } from './UsageComparisonPanel'
import { ResourceTablePanel } from './ResourceTablePanel'

export function UsageHistoryPage() {
  const [source, setSource] = useState('')
  const [reportRef, setReportRef] = useState('')
  const [seriesKey, setSeriesKey] = useState('')
  const [resolution, setResolution] = useState<HistoryResolution>('hourly')
  const [days, setDays] = useState(7)
  const [ending, setEnding] = useState(utcField)
  const sources = useMonitoringQuery('monitoring-sources', [], monitoringApi.sources)
  const servers = sources.data?.filter((item) => item.usage_reports) ?? []
  const selectedSource = servers.some((item) => item.key === source)
    ? source
    : servers[0]?.key || ''
  const catalog = useMonitoringQuery(
    'monitoring-reports',
    [selectedSource],
    (signal) => monitoringApi.reports(selectedSource, signal),
    false,
  )
  const selectedReport = catalog.data?.reports.some((item) => item.report_ref === reportRef)
    ? reportRef
    : catalog.data?.reports[0]?.report_ref || ''
  const series = useMonitoringQuery(
    'usage-history-series',
    [selectedSource, selectedReport],
    (signal) => historyApi.series(selectedSource, selectedReport, signal),
    false,
  )
  const identities = series.data?.identities ?? []
  const selected =
    identities.find((item) => `${item.resource_ref}:${item.metric}` === seriesKey) ?? identities[0]
  const window = historyWindow(resolution, days, ending)
  const params = new URLSearchParams({
    source: selectedSource,
    report_ref: selectedReport,
    resource_ref: selected?.resource_ref ?? '',
    metric: selected?.metric ?? '',
    resolution,
    ...window,
  })
  const history = useMonitoringQuery(
    'usage-history',
    [params.toString()],
    (signal) => historyApi.read(params, signal),
    false,
  )
  const busy = catalog.isFetching || series.isFetching || history.isFetching
  return (
    <>
      <h2>Retained service history</h2>
      <p className="monitoring-intro">
        Compare private five-minute and hourly buckets retained from existing native reports. Each
        read checks current source visibility. Repeated captures replace observations; unknown and
        overlapping intervals remain explicit.
      </p>
      <RequestState loading={sources.isPending} error={sources.error} />
      {servers.length ? (
        <>
          <form
            className="content-filters monitoring-source-form"
            onSubmit={(event) => {
              event.preventDefault()
              void catalog.refetch()
            }}
          >
            <label>
              Server source
              <select
                value={selectedSource}
                disabled={busy}
                onChange={(event) => {
                  setSource(event.target.value)
                  setReportRef('')
                  setSeriesKey('')
                }}
              >
                {servers.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.label}
                  </option>
                ))}
              </select>
            </label>
            <button className="button button-primary" disabled={busy}>
              {catalog.isFetching ? 'Reading reports…' : 'Read existing reports'}
            </button>
          </form>
          <RequestState
            loading={catalog.isFetching}
            error={catalog.error}
            hasData={Boolean(catalog.data)}
          />
          {catalog.data ? (
            <SourceEvidence
              complete={catalog.data.complete}
              observations={catalog.data.observations}
              limitations={catalog.data.limitations}
            />
          ) : null}
          {catalog.data?.reports.length ? (
            <form
              className="content-filters monitoring-source-form"
              onSubmit={(event) => {
                event.preventDefault()
                void series.refetch()
              }}
            >
              <label>
                Existing report
                <select
                  value={selectedReport}
                  disabled={busy}
                  onChange={(event) => {
                    setReportRef(event.target.value)
                    setSeriesKey('')
                  }}
                >
                  {catalog.data.reports.map((item) => (
                    <option key={item.report_ref} value={item.report_ref}>
                      {item.report_ref} · {item.period.replaceAll('_', ' ')}
                    </option>
                  ))}
                </select>
              </label>
              <button className="button button-primary" disabled={busy || !selectedReport}>
                {series.isFetching ? 'Checking current series…' : 'Read visible series'}
              </button>
            </form>
          ) : catalog.data ? (
            <p className="monitoring-meta">
              No current reports were observed. Review source coverage and privileges.
            </p>
          ) : null}
          {catalog.data?.target === selectedSource &&
          selectedReport &&
          !catalog.isError &&
          !catalog.isFetching ? (
            <ResourceTablePanel
              key={`${selectedSource}:${selectedReport}`}
              source={selectedSource}
              reportRef={selectedReport}
              busy={busy}
            />
          ) : null}
          <RequestState
            loading={series.isFetching}
            error={series.error}
            hasData={Boolean(series.data)}
          />
          {series.data?.limitations.length ? (
            <ul className="inspection-notes">
              {series.data.limitations.map((note, index) => (
                <li key={`${index}-${note}`}>{note}</li>
              ))}
            </ul>
          ) : null}
          {selected ? (
            <>
              <label className="history-series-select">
                Visible resource and metric
                <select
                  value={`${selected.resource_ref}:${selected.metric}`}
                  disabled={busy}
                  onChange={(event) => setSeriesKey(event.target.value)}
                >
                  {identities.map((item) => (
                    <option
                      key={`${item.resource_ref}:${item.metric}`}
                      value={`${item.resource_ref}:${item.metric}`}
                    >
                      {item.resource_ref} · {metricLabels[item.metric]}
                    </option>
                  ))}
                </select>
              </label>
              <HistoryWindowForm
                resolution={resolution}
                days={days}
                ending={ending}
                busy={busy}
                valid={Boolean(window)}
                onResolution={(value) => {
                  setResolution(value)
                  if (value === 'five_minutes' && days > 7) setDays(7)
                }}
                onDays={setDays}
                onEnding={setEnding}
                onRead={() => {
                  void history.refetch()
                }}
              />
            </>
          ) : series.data ? (
            <p className="monitoring-meta">
              No currently visible series were observed; retained data was not read.
            </p>
          ) : null}
          <RequestState
            loading={history.isFetching}
            error={history.error}
            hasData={Boolean(history.data)}
          />
          {history.data ? <HistoryResults key={params.toString()} result={history.data} /> : null}
          {selected?.metric === 'RequestAvgResponseTime' && selected.unit === 'seconds' ? (
            <UsageComparisonPanel
              key={`${selectedSource}:${selectedReport}:${selected.resource_ref}`}
              source={selectedSource}
              reportRef={selectedReport}
              resourceRef={selected.resource_ref}
              busy={busy}
            />
          ) : selected ? (
            <p className="monitoring-setup-note">
              Select an average response time series in seconds to compare retained hourly averages.
            </p>
          ) : null}
        </>
      ) : !sources.isPending && !sources.error ? (
        <section className="empty-state">
          <h3>No Server sources configured</h3>
          <p>Configure trusted Server sources before reading service history.</p>
        </section>
      ) : null}
    </>
  )
}
