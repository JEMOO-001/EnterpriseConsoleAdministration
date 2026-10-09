import { useId } from 'react'
import { Link } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import type { PerformanceProbeKind } from '../../api/performance-probe-types'
import { RequestState } from '../../components/RequestState'
import { PerformanceProbeEvidence } from './PerformanceProbeEvidence'
import { usePerformanceProbe } from './usePerformanceProbe'

export function PerformanceProbeControls() {
  const heading = useId()
  const help = useId()
  const probe = usePerformanceProbe()
  return (
    <section className="operations-record" aria-labelledby={heading}>
      <h2 id={heading}>Run a fixed Portal read</h2>
      <p id={help} className="operations-limits">
        Choose one read against your configured Portal. Timing evidence describes this Console
        request and does not establish component health or another user's access.
      </p>
      <div className="content-filters">
        <label>
          Fixed read
          <select
            value={probe.kind}
            disabled={probe.busy}
            aria-describedby={help}
            onChange={(event) => probe.setKind(event.target.value as PerformanceProbeKind)}
          >
            <option value="portal-information">Portal Sharing information</option>
            <option value="portal-search">Authenticated Portal search</option>
          </select>
        </label>
        <button className="button button-primary" disabled={!probe.canRun} onClick={probe.run}>
          <RefreshCw size={16} className={probe.busy ? 'spin' : undefined} />
          {probe.busy ? 'Reading…' : 'Run fixed read'}
        </button>
      </div>
      <RequestState loading={probe.busy} error={probe.error} hasData={Boolean(probe.data)} />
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
        <p className="operations-limits">No fixed read has been started in this view.</p>
      ) : null}
    </section>
  )
}
