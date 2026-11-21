import { Suspense, useState, type FormEvent } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { SectionRecoveryBoundary } from '../../layout/SectionRecoveryBoundary'
import { useNavigation } from '../../layout/useNavigation'
import { useConsoleSession } from '../auth/session-context'
import { useHealthOverview } from './useHealthOverview'
import { healthToEasy } from './easy-builders'
import { StatusPill } from './easy-kit'

const NAV = [
  { to: '/home', label: 'Home', subtitle: 'Is everything OK?', end: true },
  { to: '/items', label: 'Items', subtitle: 'Search & inspect items' },
  { to: '/problems', label: 'Problems', subtitle: 'What needs me?' },
  { to: '/sharing', label: 'Sharing', subtitle: 'Who can see what?' },
  { to: '/monitoring', label: 'Monitoring', subtitle: 'Live health over time' },
  { to: '/settings', label: 'Settings', subtitle: 'Connection & checks' },
]

function GatewayEmblem() {
  return (
    <span className="easy-emblem" aria-hidden="true">
      <svg viewBox="0 0 40 40" width="40" height="40">
        <rect x="1" y="1" width="38" height="38" rx="9" fill="#0F172A" stroke="#334155" />
        <polygon
          points="9.6,28.8 14.4,11.2 30.4,8.8 32,24.8 21.6,32"
          fill="#1D4ED8"
          fillOpacity="0.85"
          stroke="#38BDF8"
          strokeWidth="2"
        />
        <circle cx="26" cy="26" r="4" fill="#0F172A" stroke="#38BDF8" strokeWidth="1.5" />
        <circle cx="26" cy="26" r="1.6" fill="#10B981" />
      </svg>
    </span>
  )
}

export function EasyLayout() {
  const navigate = useNavigate()
  const session = useConsoleSession()
  const { data } = useHealthOverview()
  const [query, setQuery] = useState('')
  const { open: menuOpen, isMobile, panel, menuButton, close, toggle } = useNavigation()
  const identity = session.status?.identity
  const username = identity?.username ?? ''
  const portalAddress = (data?.portal_url ?? session.status?.portal_url)?.replace(
    /^https?:\/\//,
    '',
  )
  const portalHost = portalAddress?.split('/')[0]
  const problemCount = data
    ? data.checks.filter((check) => check.status === 'down' || check.status === 'degraded').length
    : 0

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const term = query.trim()
    navigate(term ? `/items?q=${encodeURIComponent(term)}` : '/items')
  }

  return (
    <div className="easy-shell">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <aside
        ref={panel}
        id="easy-console-navigation"
        className={`easy-sidebar ${menuOpen ? 'easy-sidebar-open' : ''}`}
        aria-label="Console sections"
        aria-modal={menuOpen || undefined}
        role={menuOpen ? 'dialog' : undefined}
        inert={isMobile && !menuOpen}
      >
        <div className="easy-brand">
          <GatewayEmblem />
          <div>
            <strong>Portal Console</strong>
            <span>
              {data
                ? `ArcGIS ${data.expected_arcgis_version} · Unified Gateway`
                : 'ArcGIS Enterprise · Unified Gateway'}
            </span>
          </div>
          <button
            className="icon-button easy-mobile-close"
            type="button"
            aria-label="Close navigation"
            onClick={close}
          >
            ✕
          </button>
        </div>
        <nav>
          {NAV.map((entry) => (
            <NavLink
              key={entry.to}
              to={entry.to}
              end={entry.end}
              onClick={close}
              className={({ isActive }) => `easy-nav ${isActive ? 'easy-nav-active' : ''}`}
            >
              <span className="easy-nav-label">{entry.label}</span>
              <span className="easy-nav-sub">{entry.subtitle}</span>
              {entry.to === '/problems' && problemCount > 0 ? (
                <span className="easy-nav-count" aria-label={`${problemCount} problems`}>
                  {problemCount}
                </span>
              ) : null}
            </NavLink>
          ))}
          <Link to="/investigate" className="easy-investigate" onClick={close}>
            <span className="easy-nav-label">Investigate a Report</span>
            <span className="easy-nav-sub">Someone reported an issue?</span>
          </Link>
        </nav>
        <div className="easy-sidebar-foot">
          <div className="easy-gateway">
            <span className="easy-gateway-eyebrow">Unified Spatial Gateway</span>
            <strong>Survey &amp; Spatial Data</strong>
            <span className="easy-gateway-url">{portalAddress ?? 'Reading Portal settings…'}</span>
            <Link className="easy-gateway-button" to="/settings" onClick={close}>
              Switch Gateway Service ▾
            </Link>
          </div>
        </div>
      </aside>
      {menuOpen ? (
        <button
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={close}
          tabIndex={-1}
        />
      ) : null}
      <div className="easy-workspace" inert={menuOpen}>
        <header className="easy-topbar">
          <button
            ref={menuButton}
            className="icon-button easy-menu-toggle"
            type="button"
            aria-label="Open navigation"
            aria-expanded={menuOpen}
            aria-controls="easy-console-navigation"
            onClick={toggle}
          >
            ☰
          </button>
          <form className="easy-search" onSubmit={search} role="search">
            <input
              aria-label="Search Portal items"
              value={query}
              onChange={(event) => setQuery(event.currentTarget.value)}
              placeholder="Search items by name, owner, or type…"
            />
          </form>
          {data ? (
            <span className="easy-portal-pill">
              <StatusPill
                status={healthToEasy(data.status)}
                label={`●  Portal ${data.status === 'healthy' ? 'Responding' : data.status === 'down' ? 'Blocked' : data.status === 'degraded' ? 'Needs checking' : 'Unknown'}${portalHost ? ` · ${portalHost}` : ''}`}
              />
            </span>
          ) : (
            <span className="easy-portal-pill">
              <StatusPill status="unknown" label="○  Portal — checking…" />
            </span>
          )}
          <Link to={identity ? '/settings' : '/signin'} className="easy-user-pill">
            <span className="easy-avatar" aria-hidden="true">
              {(username || 'J').slice(0, 1).toUpperCase()}
            </span>
            <span>
              <strong>{username || 'Not signed in'}</strong>
              <span>
                {identity?.role === 'org_admin'
                  ? 'Portal Administrator'
                  : identity
                    ? 'Portal account'
                    : 'Sign in to Portal'}
              </span>
            </span>
          </Link>
        </header>
        <main id="main-content" className="easy-main" tabIndex={-1}>
          <SectionRecoveryBoundary>
            <Suspense fallback={<p role="status">Loading Console view…</p>}>
              <Outlet />
            </Suspense>
          </SectionRecoveryBoundary>
        </main>
        <nav className="easy-bottom-nav" aria-label="Console sections">
          <Link to="/home">Home</Link>
          <Link to="/items">Items</Link>
          <Link to="/problems">Problems{problemCount > 0 ? ` (${problemCount})` : ''}</Link>
          <Link to="/sharing">Sharing</Link>
          <Link to="/settings">Settings</Link>
        </nav>
      </div>
    </div>
  )
}
