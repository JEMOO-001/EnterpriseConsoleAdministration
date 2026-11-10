import { useId } from 'react'
import { Link } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { RequestState } from '../../components/RequestState'
import { PerformanceProbeEvidence } from './PerformanceProbeEvidence'
import { useServiceQueryProbe } from './useServiceQueryProbe'
import { ServiceLifecyclePanel } from './ServiceLifecyclePanel'
import { CohortProbePanel } from './CohortProbePanel'

export function ServiceQueryProbeControls() {
  const heading = useId()
  const help = useId()
  const probe = useServiceQueryProbe()
  return (
    <section className="operations-record" aria-labelledby={heading}>
      <h2 id={heading}>Run a configured service empty-count query</h2>
      <p id={help} className="operations-limits">
        Choose a configured feature-layer probe. The Console verifies its current Server
        registration and query capability before querying a fixed empty selection. A returned zero
        does not establish zero database work, service health or access for another identity.
      </p>
      {probe.catalogLoading ? (
        <p className="request-loading" role="status">
          Reading configured service probes…
        </p>
      ) : null}
      <RequestState loading={false} error={probe.catalogError} />
      {probe.probes.length ? (
        <form
          className="content-filters"
          onSubmit={(event) => {
            event.preventDefault()
            probe.run()
          }}
        >
          <label>
            Configured feature-layer probe
            <select
              value={probe.selectedProbe?.key ?? ''}
              disabled={probe.busy || probe.catalogBusy}
              aria-describedby={help}
              onChange={(event) => probe.setProbeKey(event.target.value)}
            >
              {probe.probes.map((source) => (
                <option key={source.key} value={source.key}>
                  {source.label} · {source.source_key}
                </option>
              ))}
            </select>
          </label>
          <button className="button button-primary" disabled={!probe.canRun}>
            <RefreshCw size={16} className={probe.busy ? 'spin' : undefined} />
            {probe.busy ? 'Querying empty count…' : 'Run empty-count query'}
          </button>
        </form>
      ) : !probe.catalogLoading && !probe.catalogError ? (
        <p className="operations-limits">
          No service probe is configured. An approved feature-layer probe must be configured before
          this query can run.
        </p>
      ) : null}
      <button
        type="button"
        className="button button-secondary"
        disabled={!probe.canReloadCatalog}
        onClick={probe.reloadCatalog}
      >
        Reload configured service probes
      </button>
      <ServiceLifecyclePanel
        probe={probe.selectedProbe?.key ?? ''}
        source={probe.selectedProbe?.source_key ?? ''}
        blocked={probe.busy || probe.catalogBusy || Boolean(probe.catalogError)}
      />
      <CohortProbePanel
        probe={probe.selectedProbe?.key ?? ''}
        source={probe.selectedProbe?.source_key ?? ''}
        blocked={probe.busy || probe.catalogBusy || Boolean(probe.catalogError)}
      />
      {probe.busy ? (
        <p className="request-loading" role="status">
          <RefreshCw size={16} className="spin" /> Querying the configured empty selection…
        </p>
      ) : null}
      <RequestState loading={false} error={probe.error} hasData={Boolean(probe.data)} />
      {probe.data ? (
        <>
          {probe.busy ? (
            <p className="operations-limits">
              The evidence below is from the previous completed run.
            </p>
          ) : null}
          <PerformanceProbeEvidence result={probe.data.result} />
          <p>
            <Link to={`/performance?trace=${probe.data.traceId}`}>Open retained diagnosis</Link> ·{' '}
            <Link to={`/traces/${probe.data.traceId}`}>Open private trace</Link>
          </p>
        </>
      ) : !probe.busy && !probe.error ? (
        <p className="operations-limits">
          No service empty-count query has been started in this view.
        </p>
      ) : null}
    </section>
  )
}
