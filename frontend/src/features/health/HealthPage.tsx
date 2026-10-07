import { CircleAlert, RefreshCw } from 'lucide-react'
import { PageHeading } from '../../components/PageHeading'
import { CoveragePanel } from './CoveragePanel'
import { HealthSummary } from './HealthSummary'
import { ProbeTable } from './ProbeTable'
import { useHealthOverview } from './useHealthOverview'
import { useHealthRefresh } from './useHealthRefresh'

export function HealthPage({ mode }: { mode: 'overview' | 'health' }) {
  const { data, isPending, isError, error, isFetching } = useHealthOverview()
  const refresh = useHealthRefresh(data?.refresh_available_at)
  const checking = isFetching || refresh.isPending
  const refreshError = refresh.isError ? refresh.error : isError ? error : null
  return (
    <>
      <PageHeading
        title={mode === 'overview' ? 'Environment overview' : 'Health checks'}
        description={
          mode === 'overview'
            ? 'Know what is responding, what needs attention, and what is still unobserved.'
            : 'Inspect endpoint responses and the evidence behind each result.'
        }
        action={
          <button
            className="button button-primary"
            disabled={checking || refresh.remaining > 0}
            onClick={() => refresh.mutate()}
          >
            <RefreshCw size={16} className={checking ? 'spin' : ''} />
            {checking
              ? 'Checking…'
              : refresh.remaining > 0
                ? `Refresh in ${refresh.remaining}s`
                : 'Refresh checks'}
          </button>
        }
      />
      {refreshError ? (
        <div className="error-notice" role="alert">
          <CircleAlert size={20} />
          <div>
            <strong>{data ? 'Latest refresh failed' : 'Backend connection unavailable'}</strong>
            <p>{refreshError.message}</p>
            {data ? <p>The results below are from the last successful check.</p> : null}
          </div>
        </div>
      ) : null}
      {isPending ? (
        <div className="loading-state" role="status">
          <RefreshCw size={24} className="spin" />
          <h2>Checking your Portal</h2>
          <p>Collecting responses from the configured endpoints.</p>
        </div>
      ) : null}
      {data ? (
        <>
          <HealthSummary overview={data} />
          <section className="results-section" aria-labelledby="results-title">
            <div className="section-heading">
              <h2 id="results-title">Endpoint results</h2>
              <span className="muted">Last check {new Date(data.checked_at).toLocaleString()}</span>
            </div>
            <ProbeTable checks={data.checks} />
            <p className="check-meta">
              Automatic checks every 30 seconds · Manual refresh available after 5 seconds · Results
              cached for {data.cache_seconds} seconds · Check reference{' '}
              <code>{data.trace_id.slice(0, 12)}</code>
            </p>
          </section>
          <div className="overview-bottom">
            <CoveragePanel />
            <section className="operator-note">
              <h2>Follow the evidence</h2>
              <p>
                A failed connection is shown as Unknown until a check can establish the endpoint
                state.
              </p>
              <p>
                These probes run from the Console host. Individual user access and application
                dependencies will be investigated in their dedicated sections.
              </p>
              <div className="scope-label">Public probes · No Portal changes</div>
            </section>
          </div>
        </>
      ) : null}
    </>
  )
}
