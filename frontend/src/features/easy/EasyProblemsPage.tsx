import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { alertsApi } from '../../api/alerts'
import { incidentsApi } from '../../api/incidents'
import { useConsoleSession } from '../auth/session-context'
import { HealthRefreshAction } from './HealthRefreshAction'
import { useHealthOverview } from './useHealthOverview'
import { useHealthRefresh } from './useHealthRefresh'
import { buildProblems, relativeTime } from './easy-builders'
import { EmptyState, StatusPill } from './easy-kit'

export function EasyProblemsPage() {
  const session = useConsoleSession()
  const signedIn = session.status?.state === 'authenticated'
  const health = useHealthOverview()
  const refresh = useHealthRefresh(health.data?.refresh_available_at)
  const alerts = useQuery({
    queryKey: ['alerts-status', session.status?.context_id],
    queryFn: ({ signal }) => alertsApi.status(signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })
  const incidents = useQuery({
    queryKey: ['incident-openings', session.status?.context_id],
    queryFn: ({ signal }) => incidentsApi.openings(0, signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })
  const problems = buildProblems(health.data, alerts.data, incidents.data)
  const lastCheck = health.data ? relativeTime(health.data.checked_at) : ''

  return (
    <div className="easy-page">
      <header className="easy-page-head">
        <div>
          <h1>Problems — What needs me?</h1>
          <p className="easy-muted">
            {problems.length === 0
              ? 'This list covers Portal health, alerts and incidents only — it does not check whether a user can reach an individual item. Worst problems first. Every problem includes a plain explanation, a suggested next step, and one Investigate button.'
              : `${problems.length} ${problems.length === 1 ? 'problem needs' : 'problems need'} you — ${problems.filter((problem) => problem.severity === 'broken').length} blocked, ${problems.filter((problem) => problem.severity !== 'broken').length} to check. Worst first.`}
          </p>
        </div>
        <HealthRefreshAction signedIn={signedIn} refresh={refresh} />
      </header>
      {alerts.error ? (
        <p className="easy-error" role="alert">
          Alerts could not be loaded. {alerts.error.message}
        </p>
      ) : null}
      {incidents.error ? (
        <p className="easy-error" role="alert">
          Active incidents could not be loaded. {incidents.error.message}
        </p>
      ) : null}
      {health.isPending ? (
        <p role="status">Reading Portal evidence…</p>
      ) : health.isError ? (
        <p className="easy-error" role="alert">
          The Console backend could not complete the health check. Confirm it is running, then try
          again.
        </p>
      ) : problems.length === 0 && (alerts.error || incidents.error) ? (
        <p className="easy-note">
          Some checks are unavailable, so the problem list may be incomplete.
        </p>
      ) : problems.length === 0 ? (
        <EmptyState
          heading="Portal health needs nothing."
          detail={`Last full check ${lastCheck || 'just now'}. Portal health, alerts and incidents are clear. This list does not check whether a user can reach an individual item — open an item to check access for that item.`}
        />
      ) : (
        problems.map((problem) => (
          <article
            key={problem.id}
            className={`easy-card easy-problem-card easy-problem-${problem.severity}`}
            aria-label={problem.sentence}
          >
            <div className="easy-problem-head">
              <StatusPill
                status={problem.severity === 'broken' ? 'broken' : 'unknown'}
                label={problem.severity === 'broken' ? '✕ Blocked' : '○ Not checked'}
              />
              <span className="easy-muted">{problem.foundLabel}</span>
            </div>
            <p className="easy-problem-sentence">{problem.sentence}</p>
            <p className="easy-muted">{problem.detail}</p>
            <p className="easy-next-step">
              <strong>Suggested next step:</strong> {problem.nextStep}
            </p>
            <Link className="easy-button easy-button-navy" to={problem.investigateTo}>
              Investigate →
            </Link>
          </article>
        ))
      )}
      {problems.length === 0 && !health.isPending && !health.isError ? (
        <p className="easy-note">
          Item access is checked per item, not here — <Link to="/items">open an item →</Link> to see
          its dependencies and who can reach it.
        </p>
      ) : null}
    </div>
  )
}
