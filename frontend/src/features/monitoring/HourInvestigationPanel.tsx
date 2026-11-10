import { useId, useState } from 'react'
import { databaseApi } from '../../api/database'
import { hostApi } from '../../api/hosts'
import type { HourEvidenceSelection } from '../../api/hour-investigation'
import { RequestState } from '../../components/RequestState'
import { HourInvestigationResults } from './HourInvestigationResults'
import { useHourInvestigation } from './useHourInvestigation'
import { useMonitoringQuery } from './useMonitoringQuery'

function visibleAliases(value: unknown): string[] {
  if (!value || typeof value !== 'object' || !('sources' in value) || !Array.isArray(value.sources))
    return []
  return [
    ...new Set(
      value.sources.flatMap((item: unknown) => {
        if (
          !item ||
          typeof item !== 'object' ||
          !('key' in item) ||
          typeof item.key !== 'string' ||
          !/^[a-z][a-z0-9_-]{0,47}$/.test(item.key)
        )
          return []
        return [item.key]
      }),
    ),
  ]
}

export function HourInvestigationPanel({
  source,
  reportRef,
  resourceRef,
  hourField,
  baselineField = '',
  busy,
}: {
  source: string
  reportRef: string
  resourceRef: string
  hourField: string
  baselineField?: string
  busy: boolean
}) {
  const [metricChoice, setMetricChoice] = useState('')
  const heading = useId()
  const help = useId()
  const metricHelp = useId()
  const hosts = useMonitoringQuery('host-sources', [], hostApi.sources)
  const databases = useMonitoringQuery('database-sources', [], databaseApi.sources)
  const choices = [
    ...(!hosts.error && !hosts.isFetching
      ? visibleAliases(hosts.data).map((alias) => ({ kind: 'host' as const, source: alias }))
      : []),
    ...(!databases.error && !databases.isFetching
      ? visibleAliases(databases.data).map((alias) => ({
          kind: 'database' as const,
          source: alias,
        }))
      : []),
  ]
  const chosen = choices.find((choice) => `${choice.kind}:${choice.source}` === metricChoice)
  const metric: HourEvidenceSelection['metric'] | undefined = metricChoice === '' ? null : chosen
  const unavailableChoice = metricChoice !== '' && !chosen
  const investigation = useHourInvestigation(
    source,
    reportRef,
    resourceRef,
    hourField,
    metric,
    baselineField,
  )
  const pending = busy || investigation.busy
  const result = !busy ? investigation.data : undefined
  return (
    <section className="usage-series" aria-labelledby={heading}>
      <h3 id={heading}>Investigate this hour</h3>
      <p id={help} className="monitoring-intro">
        Collect the selected Server's hourly usage and warning/error context, your private Console
        logging events, and optional saved host or database captures. This does not take a new
        metric sample. Each section keeps its own reported time and evidence limits; shared physical
        targets, historical dependencies, synchronized clocks, service health and cause remain
        unverified.
      </p>
      <form
        className="content-filters monitoring-source-form"
        onSubmit={(event) => {
          event.preventDefault()
          if (!busy) investigation.read()
        }}
      >
        <label>
          Optional saved metric source
          <select
            value={chosen ? `${chosen.kind}:${chosen.source}` : ''}
            disabled={pending}
            onChange={(event) => setMetricChoice(event.target.value)}
            aria-describedby={metricHelp}
          >
            <option value="">No metrics</option>
            {choices.map((choice) => (
              <option
                key={`${choice.kind}:${choice.source}`}
                value={`${choice.kind}:${choice.source}`}
              >
                {choice.kind === 'host' ? 'Windows host' : 'Database'}: {choice.source}
              </option>
            ))}
          </select>
        </label>
        <button
          className="button button-primary"
          disabled={pending || !investigation.canRead}
          aria-describedby={help}
        >
          {investigation.busy ? 'Collecting hour evidence…' : 'Collect hour evidence'}
        </button>
      </form>
      <p id={metricHelp} className="monitoring-filter-help">
        Metric choices come from your currently visible source catalog. Selecting one supplies
        comparison context, not a proven dependency. Saved captures support the last 14 days; older
        selected hours retain an explicit metric gap.
      </p>
      {unavailableChoice ? (
        <div role="status">
          <p>
            The selected metric source is currently unavailable. Choose No metrics or a currently
            visible source before collecting again.
          </p>
          <button
            type="button"
            className="button button-secondary"
            disabled={pending}
            onClick={() => setMetricChoice('')}
          >
            Use No metrics
          </button>
        </div>
      ) : null}
      <RequestState
        loading={hosts.isFetching || databases.isFetching}
        error={hosts.error || databases.error}
      />
      <RequestState
        loading={investigation.busy}
        error={investigation.error}
        hasData={Boolean(result)}
      />
      {!investigation.valid && !unavailableChoice ? (
        <p className="monitoring-filter-help">
          Choose a visible Server resource, a completed UTC hour within the last 90 days, and a
          valid optional prior-history change boundary.
        </p>
      ) : null}
      {result ? <HourInvestigationResults rows={result} /> : null}
    </section>
  )
}
