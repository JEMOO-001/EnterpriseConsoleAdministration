import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { alertsApi } from '../../api/alerts'
import { incidentsApi } from '../../api/incidents'
import { useConsoleSession } from '../auth/session-context'
import { useHealthOverview } from '../health/useHealthOverview'
import { useHealthRefresh } from '../health/useHealthRefresh'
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
            Worst problems first. Every problem includes a plain explanation, a suggested next step,
            and one Investigate button.
          </p>
        </div>
        <button
          type="button"
          className="easy-button easy-button-navy"
          disabled={refresh.isPending || refresh.remaining > 0}
          onClick={() => refresh.mutate()}
        >
          {refresh.isPending ? 'Checking…' : 'Check all now ↻'}
        </button>
      </header>
      {health.isPending ? (
        <p role="status">Reading Portal evidence…</p>
      ) : health.isError ? (
        <p className="easy-error" role="alert">
          The Console backend could not complete the health check. Confirm it is running, then try
          again.
        </p>
      ) : problems.length === 0 ? (
        <EmptyState
          heading="Nothing needs you."
          detail={`Last full check ${lastCheck || 'just now'}. Everything the Console watches is working normally.`}
          onCheckAgain={() => refresh.mutate()}
        />
      ) : (
        problems.map((problem) => (
          <article
            key={problem.id}
            className={`easy-card easy-problem-card easy-problem-${problem.severity}`}
            aria-label={problem.sentence}
          >
            <div className="easy-problem-head">
              <StatusPill status={problem.severity === 'broken' ? 'broken' : 'check'} />
              <span className="easy-muted">{problem.foundLabel}</span>
            </div>
            <p className="easy-problem-sentence">{problem.sentence}</p>
            <p className="easy-muted">{problem.detail}</p>
            <p className="easy-next-step">
              <strong>Suggested next step:</strong> {problem.nextStep}
            </p>
            <Link
              className={`easy-button ${problem.severity === 'broken' ? 'easy-button-navy' : 'easy-button-blue'}`}
              to={problem.investigateTo}
            >
              Investigate →
            </Link>
          </article>
        ))
      )}
    </div>
  )
}
