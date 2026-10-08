import { Link, Outlet } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'

export function OperationsSessionBoundary() {
  const session = useConsoleSession()
  if (session.status?.state !== 'authenticated')
    return (
      <section className="empty-state">
        <h2>Sign in to inspect your operations</h2>
        <p>
          History, collector runs, and schedules belong to your verified Portal account. Sign in to
          inspect your own records and manage your collectors.
        </p>
        <div className="detail-actions">
          <Link className="button button-primary" to="/signin">
            Sign in to Portal
          </Link>
        </div>
      </section>
    )
  return <Outlet />
}
