import { useState } from 'react'
import { monitoringApi } from '../../api/monitoring'
import { RequestState } from '../../components/RequestState'
import { LogFilters } from './LogFilters'
import { LogResults } from './LogResults'
import { LogTailPanel } from './LogTailPanel'
import { LogSettingsPanel } from './LogSettingsPanel'
import { useMonitoringQuery } from './useMonitoringQuery'

export function LogsPage() {
  const [params, setParams] = useState('')
  const [mode, setMode] = useState<'query' | 'saved'>('query')
  const [savedSource, setSavedSource] = useState('')
  const latest = useMonitoringQuery(
    'monitoring-latest',
    ['logs', savedSource],
    (signal) => monitoringApi.latest('logs', savedSource, signal),
    mode === 'saved' && Boolean(savedSource),
  )
  const sources = useMonitoringQuery('monitoring-sources', [], monitoringApi.sources)
  const logs = useMonitoringQuery(
    'logs',
    [params],
    (signal) => monitoringApi.logs(params, signal),
    Boolean(params),
  )
  const current =
    mode === 'saved' ? (latest.data?.kind === 'logs' ? latest.data.report : undefined) : logs.data
  const active = mode === 'saved' ? latest : logs
  return (
    <>
      <h2>Logs Center</h2>
      <p className="monitoring-intro">
        Read Portal, Server, your private Console history, or an explicitly granted IIS agent. Each
        source shows its available evidence and coverage limits. Diagnostic patterns summarize
        symptoms; raw messages and private subjects are withheld.
      </p>
      <RequestState loading={sources.isPending} error={sources.error} />
      <LogFilters
        sources={sources.data ?? []}
        busy={logs.isFetching || latest.isFetching}
        onInspect={(value) => {
          setMode('query')
          if (value === params) void logs.refetch()
          else setParams(value)
        }}
        onLatest={(source) => {
          setMode('saved')
          if (source === savedSource) void latest.refetch()
          else setSavedSource(source)
        }}
      />
      <RequestState loading={active.isFetching} error={active.error} hasData={Boolean(current)} />
      {mode === 'saved' && current ? (
        <p className="monitoring-meta">
          Saved warning/error collection · Event retention: 90 days, subject to collection caps.
          Saved data is historical evidence.
        </p>
      ) : null}
      {current ? (
        <LogResults inspection={current} />
      ) : mode === 'saved' && latest.data === null ? (
        <section className="empty-state">
          <h3>No saved warnings for this source</h3>
          <p>
            Inspect logs to retain a private projected collection. Saved collections do not
            establish current source health.
          </p>
        </section>
      ) : !params && mode === 'query' ? (
        <section className="empty-state">
          <h3>Choose a source and time window</h3>
          <p>
            Inspect logs to read the selected source's safe evidence. No source query runs until you
            submit.
          </p>
        </section>
      ) : null}
      <LogTailPanel sources={(sources.data ?? []).filter((source) => source.live_tail)} />
      <LogSettingsPanel sources={sources.data ?? []} />
    </>
  )
}
