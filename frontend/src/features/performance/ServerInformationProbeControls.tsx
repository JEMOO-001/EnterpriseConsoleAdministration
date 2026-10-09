import { useId } from 'react'
import { Link } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { RequestState } from '../../components/RequestState'
import { PerformanceProbeEvidence } from './PerformanceProbeEvidence'
import { useServerInformationProbe } from './useServerInformationProbe'

export function ServerInformationProbeControls() {
  const heading = useId()
  const help = useId()
  const probe = useServerInformationProbe()
  return (
    <section className="operations-record" aria-labelledby={heading}>
      <h2 id={heading}>Read configured Server information</h2>
      <p id={help} className="operations-limits">
        Choose a configured Server alias. The Console verifies its current Portal registration
        before an anonymous information read. The public route may include a Web Adaptor or load
        balancer; this does not establish a direct Server hop or service health.
      </p>
      {probe.sourcesLoading ? (
        <p className="request-loading" role="status">
          Reading configured Server sources…
        </p>
      ) : null}
      <RequestState loading={false} error={probe.sourcesError} />
      {probe.servers.length ? (
        <form
          className="content-filters"
          onSubmit={(event) => {
            event.preventDefault()
            probe.run()
          }}
        >
          <label>
            Configured Server source
            <select
              value={probe.source}
              disabled={probe.busy || probe.sourcesBusy}
              aria-describedby={help}
              onChange={(event) => probe.setSource(event.target.value)}
            >
              {probe.servers.map((source) => (
                <option key={source.key} value={source.key}>
                  {source.label}
                </option>
              ))}
            </select>
          </label>
          <button className="button button-primary" disabled={!probe.canRun}>
            <RefreshCw size={16} className={probe.busy ? 'spin' : undefined} />
            {probe.busy ? 'Reading Server information…' : 'Run Server information read'}
          </button>
        </form>
      ) : !probe.sourcesLoading && !probe.sourcesError ? (
        <p className="operations-limits">
          No Server source is configured. Add trusted public and admin bases to the backend
          configuration to make a Server alias available.
        </p>
      ) : null}
      <button
        type="button"
        className="button button-secondary"
        disabled={!probe.canReloadSources}
        onClick={probe.reloadSources}
      >
        Reload configured sources
      </button>
      {probe.busy ? (
        <p className="request-loading" role="status">
          <RefreshCw size={16} className="spin" /> Reading Server information…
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
          No Server information read has been started in this view.
        </p>
      ) : null}
    </section>
  )
}
