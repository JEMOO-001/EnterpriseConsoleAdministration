import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { alertsApi } from '../../api/alerts'
import { contentApi } from '../../api/content'
import { incidentsApi } from '../../api/incidents'
import { operationsApi } from '../../api/operations'
import type { HealthOverview } from '../../api/types'
import { useConsoleSession } from '../auth/session-context'
import { useHealthOverview } from '../health/useHealthOverview'
import { useHealthRefresh } from '../health/useHealthRefresh'
import { buildChanges, buildProblems, healthToEasy, relativeTime } from './easy-builders'
import { EmptyState, StatusPill } from './easy-kit'

function healthCard(
  label: string,
  value: string,
  detail: string,
  status: 'ok' | 'check' | 'broken' | 'unknown',
) {
  return (
    <section className="easy-card easy-health-card" aria-label={label}>
      <div className="easy-health-head">
        <span>{label}</span>
        <StatusPill status={status} />
      </div>
      <strong className="easy-health-value">{value}</strong>
      <p className="easy-muted">{detail}</p>
    </section>
  )
}

function pickCheck(overview: HealthOverview, needle: string) {
  return (
    overview.checks.find((check) => check.name.toLowerCase().includes(needle)) ??
    overview.checks.find((check) => check.layer.toLowerCase().includes(needle)) ??
    overview.checks[0]
  )
}

export function EasyHomePage() {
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
  const traces = useQuery({
    queryKey: ['easy-changes', session.status?.context_id],
    queryFn: ({ signal }) => operationsApi.traces(new URLSearchParams(), signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  const contentTotal = useQuery({
    queryKey: ['content-total', session.status?.context_id],
    queryFn: ({ signal }) => contentApi.search(new URLSearchParams(), signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })

  const overview = health.data
  const problems = buildProblems(overview, alerts.data, incidents.data)
  const changes = buildChanges(traces.data?.traces ?? [])
  const lastCheck = overview ? relativeTime(overview.checked_at) : ''

  return (
    <div className="easy-page">
      <header className="easy-page-head">
        <div>
          <h1>Home — Is everything OK?</h1>
          <p className="easy-muted">
            Last full check {lastCheck || '…'} · Everything on one screen, no scrolling needed.
          </p>
        </div>
        <button
          type="button"
          className="easy-button easy-button-secondary"
          disabled={refresh.isPending || refresh.remaining > 0}
          onClick={() => refresh.mutate()}
        >
          {refresh.isPending ? 'Checking…' : 'Check again ↻'}
        </button>
      </header>
      {health.isPending ? (
        <p role="status">Reading Portal evidence…</p>
      ) : health.isError ? (
        <p className="easy-error" role="alert">
          The Console backend could not complete the health check. Confirm it is running, then try
          again.
        </p>
      ) : overview && problems.length > 0 ? (
        <section className="easy-card easy-status-card easy-status-broken" aria-label="Problems">
          <div className="easy-status-head">
            <StatusPill status="broken" label="✕  Action Needed" />
            <h2>
              {problems.length} {problems.length === 1 ? 'problem needs' : 'problems need'} you
              right now
            </h2>
          </div>
          {problems.slice(0, 2).map((problem) => (
            <article
              key={problem.id}
              className={`easy-problem-row easy-problem-${problem.severity}`}
            >
              <StatusPill status={problem.severity === 'broken' ? 'broken' : 'check'} />
              <div>
                <p className="easy-problem-sentence">{problem.sentence}</p>
                <p className="easy-muted">{problem.detail}</p>
              </div>
              <Link
                className={`easy-button ${problem.severity === 'broken' ? 'easy-button-navy' : 'easy-button-blue'}`}
                to={problem.investigateTo}
              >
                Investigate →
              </Link>
            </article>
          ))}
          {problems.length > 2 ? (
            <p className="easy-muted">
              And {problems.length - 2} more — <Link to="/problems">see all problems →</Link>
            </p>
          ) : null}
        </section>
      ) : (
        <EmptyState
          heading="Nothing needs you."
          detail={`Last full check ${lastCheck || 'just now'}. Everything the Console watches is working normally.`}
          onCheckAgain={() => refresh.mutate()}
        />
      )}
      {overview ? (
        <div className="easy-health-row">
          {(() => {
            const portal = pickCheck(overview, 'portal')
            const sharing = pickCheck(overview, 'sharing')
            return (
              <>
                {healthCard(
                  'Portal',
                  portal.status === 'healthy' ? 'Online & responding' : portal.message,
                  `Last checked ${relativeTime(portal.checked_at)} · ${portal.endpoint}`,
                  healthToEasy(portal.status),
                )}
                {healthCard(
                  'Sharing API',
                  sharing.status === 'healthy' ? 'All share rules synced' : sharing.message,
                  `Last checked ${relativeTime(sharing.checked_at)} · Response time ${sharing.duration_ms} ms`,
                  healthToEasy(sharing.status),
                )}
                {healthCard(
                  'Content',
                  contentTotal.data ? `${contentTotal.data.total.toLocaleString()} items` : '…',
                  contentTotal.data
                    ? `Last checked ${relativeTime(contentTotal.data.checked_at)}`
                    : 'Counting visible items…',
                  contentTotal.data ? 'ok' : 'unknown',
                )}
              </>
            )
          })()}
        </div>
      ) : null}
      <section className="easy-card" aria-label="Latest changes">
        <div className="easy-card-head">
          <h2>Latest changes</h2>
          <p className="easy-muted">
            The last {changes.length} things this Console did, written in plain sentences.
          </p>
        </div>
        {changes.length === 0 ? (
          <p className="easy-muted">
            No Console operations recorded yet. The Console does not keep a Portal change feed, so
            changes made directly in Portal do not appear here.
          </p>
        ) : (
          <ul className="easy-changes">
            {changes.map((change) => (
              <li key={change.id} className="easy-change-row">
                <span className="easy-change-time">{change.time}</span>
                <StatusPill
                  status={change.kind === 'broken' ? 'broken' : 'ok'}
                  label={
                    change.kind === 'shared'
                      ? '●  Shared'
                      : change.kind === 'broken'
                        ? '✕  Broken'
                        : change.kind === 'updated'
                          ? '●  Updated'
                          : '●  OK'
                  }
                />
                <span className="easy-change-sentence">{change.sentence}</span>
                <Link className="easy-open" to={`/traces/${change.id}`}>
                  Open trace →
                </Link>
              </li>
            ))}
          </ul>
        )}
        <p className="easy-muted">
          Changes made directly in Portal are not listed here — the Console has no Portal change
          feed.
        </p>
      </section>
    </div>
  )
}
