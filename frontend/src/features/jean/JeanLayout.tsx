import { Suspense } from 'react'
import { Link, NavLink, Outlet } from 'react-router-dom'
import { SectionRecoveryBoundary } from '../../layout/SectionRecoveryBoundary'
import { useConsoleSession } from '../auth/session-context'
import { useHealthOverview } from '../easy/useHealthOverview'

const TABS = [
  ['/home', 'Home'],
  ['/items', 'Items'],
  ['/problems', 'Problems'],
  ['/sharing', 'Sharing'],
  ['/people', 'People'],
  ['/servers', 'Servers'],
  ['/logs', 'Logs'],
  ['/monitoring', 'Monitoring'],
] as const

/** Top bar with the 8 agreed tabs. See docs/UI-KIT.md section 4. */
export function JeanLayout() {
  const session = useConsoleSession()
  const { data } = useHealthOverview()
  const identity = session.status?.identity
  const problems = data
    ? data.checks.filter((check) => check.status === 'down' || check.status === 'degraded').length
    : 0
  return (
    <div className="j-shell">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <header className="j-top">
        <span className="j-brand">
          Portal<i>.</i>
        </span>
        <nav className="j-nav" aria-label="Console sections">
          {TABS.map(([to, label]) => (
            <NavLink key={to} to={to} className={({ isActive }) => (isActive ? 'active' : '')}>
              {label}
              {to === '/problems' && problems > 0 ? (
                <span className="j-count" aria-label={`${problems} problems`}>
                  {problems}
                </span>
              ) : null}
            </NavLink>
          ))}
        </nav>
        <div className="j-right">
          <Link className="j-invest" to="/investigate">
            Investigate a report
          </Link>
          <Link className="j-user" to={identity ? '/settings/you' : '/signin'}>
            {identity ? `${identity.username} ▾` : 'Sign in'}
          </Link>
        </div>
      </header>
      <main id="main-content" className="j-main" tabIndex={-1}>
        <SectionRecoveryBoundary>
          <Suspense fallback={<p role="status">Loading…</p>}>
            <Outlet />
          </Suspense>
        </SectionRecoveryBoundary>
      </main>
    </div>
  )
}
