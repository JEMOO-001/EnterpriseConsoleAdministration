import { useState } from 'react'
import { monitoringApi } from '../../api/monitoring'
import { RequestState } from '../../components/RequestState'
import { SourceEvidence } from './SourceEvidence'
import { UsageResults } from './UsageResults'
import { useMonitoringQuery } from './useMonitoringQuery'
import { metricLabels } from './metric-labels'

export function MonitoringPage() {
  const [source, setSource] = useState('')
  const [reportRef, setReportRef] = useState('')
  const [mode, setMode] = useState<'report' | 'saved'>('report')
  const sources = useMonitoringQuery('monitoring-sources', [], monitoringApi.sources)
  const servers = sources.data?.filter((item) => item.usage_reports) ?? []
  const selectedSource = source || servers[0]?.key || ''
  const catalog = useMonitoringQuery(
    'monitoring-reports',
    [selectedSource],
    (signal) => monitoringApi.reports(selectedSource, signal),
    false,
  )
  const selectedReport = catalog.data?.reports.some((item) => item.report_ref === reportRef)
    ? reportRef
    : catalog.data?.reports[0]?.report_ref || ''
  const report = useMonitoringQuery(
    'monitoring-report',
    [selectedSource, selectedReport],
    (signal) => monitoringApi.report(selectedSource, selectedReport, signal),
    false,
  )
  const latest = useMonitoringQuery(
    'monitoring-latest',
    ['usage', selectedSource],
    (signal) => monitoringApi.latest('usage', selectedSource, signal),
    false,
  )
  const active = mode === 'saved' ? latest : report
  const current =
    mode === 'saved'
      ? latest.data?.kind === 'usage'
        ? latest.data.report
        : undefined
      : report.data
  const busy = catalog.isFetching || report.isFetching || latest.isFetching
  return (
    <>
      <h2>Service statistics</h2>
      <p className="monitoring-intro">
        Inspect reports that already exist on a configured federated Server. Report creation and
        settings changes are not part of this read. Native request counts, response times and
        sampled instance maxima keep their source meaning.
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
                disabled={busy}
                value={selectedSource}
                onChange={(event) => {
                  setSource(event.target.value)
                  setReportRef('')
                  setMode('report')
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
              {catalog.isFetching ? 'Reading report catalog…' : 'Read existing reports'}
            </button>
            <button
              type="button"
              className="button button-secondary"
              disabled={busy}
              onClick={() => {
                setMode('saved')
                void latest.refetch()
              }}
            >
              Read saved statistics
            </button>
          </form>
          <RequestState
            loading={catalog.isFetching}
            error={catalog.error}
            hasData={Boolean(catalog.data)}
          />
          {catalog.data ? (
            <>
              <SourceEvidence
                complete={catalog.data.complete}
                observations={catalog.data.observations}
                limitations={catalog.data.limitations}
              />
              {catalog.data.reports.length ? (
                <form
                  className="content-filters monitoring-source-form"
                  onSubmit={(event) => {
                    event.preventDefault()
                    setMode('report')
                    void report.refetch()
                  }}
                >
                  <label>
                    Existing report
                    <select
                      disabled={busy}
                      value={selectedReport}
                      onChange={(event) => setReportRef(event.target.value)}
                    >
                      {catalog.data.reports.map((item) => (
                        <option key={item.report_ref} value={item.report_ref}>
                          {item.report_ref} · {item.period.replaceAll('_', ' ')} ·{' '}
                          {item.metrics.map((metric) => metricLabels[metric]).join(', ') ||
                            'Metrics not reported'}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button className="button button-primary" disabled={busy || !selectedReport}>
                    {report.isFetching ? 'Inspecting report…' : 'Inspect report'}
                  </button>
                </form>
              ) : (
                <section className="empty-state">
                  <h3>
                    {catalog.data.complete
                      ? 'No existing reports were listed'
                      : 'No existing reports were observed'}
                  </h3>
                  <p>
                    Review source coverage and privileges. This Console does not create reports
                    automatically.
                  </p>
                </section>
              )}
            </>
          ) : null}
          <RequestState
            loading={active.isFetching}
            error={active.error}
            hasData={Boolean(current)}
          />
          {mode === 'saved' && current ? (
            <p className="monitoring-meta">
              Saved collection · Raw metric retention: 14 days, subject to collection caps. Saved
              data is historical evidence.
            </p>
          ) : null}
          {current ? (
            <UsageResults result={current} />
          ) : mode === 'saved' && latest.data === null ? (
            <section className="empty-state">
              <h3>No saved statistics for this source</h3>
              <p>
                Inspect an existing report to retain a private projected collection. Missing saved
                values do not mean zero requests.
              </p>
            </section>
          ) : null}
        </>
      ) : !sources.isPending && !sources.error ? (
        <section className="empty-state">
          <h3>No Server sources configured</h3>
          <p>
            Configure trusted public and admin bases on the backend, then reload this page. Portal
            discovery alone does not authorize a connection.
          </p>
        </section>
      ) : null}
      <p className="monitoring-setup-note">
        Windows, IIS and database collection require separate backend source configuration and
        authorization. Configured collectors can save private native snapshots on a schedule.
        Retained history shows service-report buckets with their observed coverage; database and
        host reads remain separate snapshots.
      </p>
    </>
  )
}
