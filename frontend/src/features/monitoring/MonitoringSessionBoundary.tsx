import { Link, Outlet } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'

export function MonitoringSessionBoundary() {
  const session = useConsoleSession()
  if (session.status?.state !== 'authenticated')
    return (
      <section className="empty-state">
        <h2>Sign in to inspect monitoring sources</h2>
        <p>
          Portal and Server enforce their own log and statistics privileges. Sign in with an account
          allowed to read those sources.
        </p>
        <div className="detail-actions">
          <Link className="button button-primary" to="/signin">
            Sign in to Portal
          </Link>
        </div>
      </section>
    )
  return <Outlet key={session.status.context_id} />
}
