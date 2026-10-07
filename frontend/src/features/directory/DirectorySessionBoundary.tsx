import { Link, Outlet } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'

export function DirectorySessionBoundary() {
  const session = useConsoleSession()
  if (session.status?.state !== 'authenticated')
    return (
      <section className="empty-state">
        <h2>Sign in to browse users and groups</h2>
        <p>
          Portal requires an account for directory searches. Sign in to see the users, groups, and
          role details your account is allowed to inspect.
        </p>
        <div className="detail-actions">
          <Link className="button button-primary" to="/signin">
            Sign in to Portal
          </Link>
        </div>
        <p className="muted">Account and membership changes remain planned.</p>
      </section>
    )
  return <Outlet />
}
