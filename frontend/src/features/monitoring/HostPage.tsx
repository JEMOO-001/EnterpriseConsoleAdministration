import { lazy, Suspense, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { hostApi } from '../../api/hosts'
import { RequestState } from '../../components/RequestState'
import { WindowsResults } from './WindowsResults'
import { NetworkResults } from './NetworkResults'
import { DiskLatencyResults } from './DiskLatencyResults'
import { HandleResults } from './HandleResults'
import { RestartIndicatorResults } from './RestartIndicatorResults'
import { HostClockResults } from './HostClockResults'
import { IisResults } from './IisResults'
import { useMonitoringQuery } from './useMonitoringQuery'
import { readSavedMetrics } from '../../api/metric-collections'
import { SavedMetricNotice } from './SavedMetricNotice'

// Loaded only beside a host result, keeping the shared entry chunk within its size budget.
const IisPoolResults = lazy(() =>
  import('./IisPoolResults').then((module) => ({ default: module.IisPoolResults })),
)

export function HostPage() {
  const [params] = useSearchParams()
  const [source, setSource] = useState(params.get('source') ?? '')
  const [mode, setMode] = useState<'live' | 'saved'>('live')
  const catalog = useMonitoringQuery('host-sources', [], hostApi.sources)
  const sources = catalog.data?.sources ?? []
  const selected = sources.some((item) => item.key === source) ? source : sources[0]?.key || ''
  const selectedSource = sources.find((item) => item.key === selected)
  const metrics = useMonitoringQuery(
    'host-metrics',
    [selected],
    (signal) => hostApi.metrics(selected, signal),
    false,
  )
  const latest = useMonitoringQuery(
    'metric-latest',
    ['host', selected],
    (signal) => readSavedMetrics('host', selected, signal),
    false,
  )
  const active = mode === 'saved' ? latest : metrics
  const result =
    mode === 'saved'
      ? latest.data?.kind === 'host'
        ? latest.data.report
        : undefined
      : metrics.data
  const busy = metrics.isFetching || latest.isFetching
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
              setMode('live')
              void metrics.refetch()
            }}
          >
            <label>
              Agent source
              <select
                value={selected}
                disabled={busy}
                onChange={(event) => setSource(event.target.value)}
              >
                {sources.map((item) => (
                  <option key={item.key} value={item.key}>
                    {item.key} · {item.availability.replaceAll('_', ' ')}
                  </option>
                ))}
              </select>
            </label>
            {selectedSource?.failure ? (
              <p className="monitoring-meta">
                {selectedSource.failure === 'NOT_CONFIGURED'
                  ? 'Setup required — no backend agent connection is configured for this source.'
                  : 'Setup required — a verified backend TLS context is required for this agent source.'}
              </p>
            ) : null}
            <button className="button button-primary" disabled={busy || !selected}>
              {metrics.isFetching ? 'Reading host evidence…' : 'Inspect Windows & IIS'}
            </button>
            <button
              type="button"
              className="button button-secondary"
              disabled={busy || !selected}
              onClick={() => {
                setMode('saved')
                void latest.refetch()
              }}
            >
              {latest.isFetching ? 'Reading saved evidence…' : 'Read saved Windows & IIS'}
            </button>
          </form>
          <RequestState
            loading={active.isFetching}
            error={active.error}
            hasData={Boolean(result)}
            onRetry={() => void active.refetch()}
          />
          {mode === 'saved' && latest.data?.kind === 'host' ? (
            <SavedMetricNotice collection={latest.data} />
          ) : null}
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
                {/* Every fixed note is kept; evidence, failures and reasons stay visible. */}
                <details>
                  <summary>Scope and limits</summary>
                  <ul className="scope-list">
                    {result.interpretation.map((note, index) => (
                      <li key={`${index}-${note}`}>{note}</li>
                    ))}
                  </ul>
                </details>
              </section>
              <HostClockResults clock={result.clock} />
              {result.telemetry ? (
                <>
                  {result.telemetry.windows ? null : (
                    <p className="monitoring-meta">
                      Windows metrics: not reported in this result —{' '}
                      {result.failure
                        ? result.failure.replaceAll('_', ' ')
                        : result.message}
                    </p>
                  )}
                  {result.telemetry.iis ? null : (
                    <p className="monitoring-meta">
                      IIS evidence: not reported in this result —{' '}
                      {result.failure
                        ? result.failure.replaceAll('_', ' ')
                        : result.message}
                    </p>
                  )}
                </>
              ) : (
                <p className="monitoring-meta">
                  Windows and IIS evidence: not reported in this result —{' '}
                  {result.failure ? result.failure.replaceAll('_', ' ') : result.message}
                </p>
              )}
              {result.telemetry?.windows ? (
                <>
                  <WindowsResults result={result.telemetry.windows} />
                  <NetworkResults
                    interfaces={result.telemetry.windows.network}
                    sampledAt={result.telemetry.windows.checked_at}
                  />
                  <DiskLatencyResults
                    volumes={result.telemetry.windows.disk_latency}
                    sampledAt={result.telemetry.windows.checked_at}
                  />
                  <HandleResults
                    handles={result.telemetry.windows.handles}
                    sampledAt={result.telemetry.windows.checked_at}
                  />
                  <RestartIndicatorResults
                    indicators={result.telemetry.windows.restart_indicators}
                    sampledAt={result.telemetry.windows.checked_at}
                  />
                </>
              ) : null}
              {result.telemetry?.iis ? (
                <IisResults
                  files={result.telemetry.iis.files}
                  checkedAt={result.telemetry.iis.checked_at}
                />
              ) : null}
              {/* Rendered with or without Windows evidence; pool-only results stay visible. */}
              {result.telemetry ? (
                <Suspense fallback={<p role="status">Loading application pool evidence…</p>}>
                  <IisPoolResults pools={result.telemetry.iis_pools ?? null} />
                </Suspense>
              ) : null}
            </>
          ) : (
            <p className="monitoring-meta">
              {mode === 'saved' && latest.data === null
                ? 'No saved host metrics for this account and source. Run a configured metric collector to retain observations.'
                : mode === 'saved' &&
                    latest.data !== undefined &&
                    latest.data !== null &&
                    latest.data.kind !== 'host'
                  ? 'Saved evidence for this source is not a host snapshot; run the metric collector again.'
                  : 'No agent query runs until you inspect the source.'}
            </p>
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
