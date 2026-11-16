import { useState, type FormEvent } from 'react'
import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useConsoleSession } from '../auth/session-context'
import { useHealthOverview } from '../health/useHealthOverview'
import { healthToEasy } from './easy-builders'
import { StatusPill } from './easy-kit'

const NAV = [
  { to: '/', label: 'Home', subtitle: 'Is everything OK?', end: true },
  { to: '/content', label: 'Items', subtitle: 'Search & inspect items' },
  { to: '/problems', label: 'Problems', subtitle: 'What needs me?' },
  { to: '/sharing', label: 'Sharing', subtitle: 'Who can see what?' },
  { to: '/settings', label: 'Settings', subtitle: 'Connection & checks' },
]

const MORE_TOOLS = [
  { to: '/health', label: 'Health' },
  { to: '/monitoring', label: 'Monitoring' },
  { to: '/performance', label: 'Performance' },
  { to: '/access', label: 'Access investigation' },
  { to: '/dependencies', label: 'Dependencies' },
  { to: '/users', label: 'Users & groups' },
  { to: '/services', label: 'Servers & services' },
  { to: '/datastores', label: 'Data stores' },
  { to: '/machines', label: 'Machines' },
  { to: '/gateways', label: 'Gateways' },
  { to: '/certificates', label: 'Certificates' },
  { to: '/platform', label: 'Portal platform' },
  { to: '/traces', label: 'Operation history' },
  { to: '/logs', label: 'Logs Center' },
  { to: '/alerts', label: 'Alerts & incidents' },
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
  const [menuOpen, setMenuOpen] = useState(false)
  const username = session.status?.identity?.username ?? ''
  const portalHost = data ? data.portal_url.replace(/^https?:\/\//, '') : 'portal.example.com/portal'
  const problemCount = data
    ? data.checks.filter((check) => check.status === 'down' || check.status === 'degraded').length
    : 0

  function search(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const term = query.trim()
    navigate(term ? `/content?q=${encodeURIComponent(term)}` : '/content')
    setMenuOpen(false)
  }

  return (
    <div className="easy-shell">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <aside
        className={`easy-sidebar ${menuOpen ? 'easy-sidebar-open' : ''}`}
        aria-label="Console sections"
      >
        <div className="easy-brand">
          <GatewayEmblem />
          <div>
            <strong>Portal Console</strong>
            <span>ArcGIS 11.4 · Unified Gateway</span>
          </div>
          <button
            className="icon-button easy-mobile-close"
            type="button"
            aria-label="Close navigation"
            onClick={() => setMenuOpen(false)}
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
              onClick={() => setMenuOpen(false)}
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
          <Link to="/investigate" className="easy-investigate" onClick={() => setMenuOpen(false)}>
            <span className="easy-nav-label">Investigate a Report</span>
            <span className="easy-nav-sub">Someone reported an issue?</span>
          </Link>
        </nav>
        <div className="easy-sidebar-foot">
          <details className="easy-more">
            <summary>More tools</summary>
            {MORE_TOOLS.map((entry) => (
              <Link key={entry.to} to={entry.to} onClick={() => setMenuOpen(false)}>
                {entry.label}
              </Link>
            ))}
          </details>
          <div className="easy-gateway">
            <span className="easy-gateway-eyebrow">Unified Spatial Gateway</span>
            <strong>Survey &amp; Spatial Data</strong>
            <span className="easy-gateway-url">{portalHost}</span>
            <Link className="easy-gateway-button" to="/settings">
              Switch Gateway Service ▾
            </Link>
          </div>
        </div>
      </aside>
      {menuOpen ? (
        <button
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={() => setMenuOpen(false)}
          tabIndex={-1}
        />
      ) : null}
      <div className="easy-workspace">
        <header className="easy-topbar">
          <button
            className="icon-button easy-menu-toggle"
            type="button"
            aria-label="Open navigation"
            aria-expanded={menuOpen}
            onClick={() => setMenuOpen(true)}
          >
            ☰
          </button>
          <form className="easy-search" onSubmit={search} role="search">
            <input
              aria-label="Search an item, group or user"
              value={query}
              onChange={(event) => setQuery(event.currentTarget.value)}
              placeholder="Search an item, group or user… (e.g. Sample Web Map)"
            />
          </form>
          {data ? (
            <span className="easy-portal-pill">
              <StatusPill
                status={healthToEasy(data.status)}
                label={`●  Portal ${data.status === 'healthy' ? 'OK' : data.status} · portal.example.com`}
              />
            </span>
          ) : (
            <span className="easy-portal-pill">
              <StatusPill status="unknown" label="○  Portal — checking…" />
            </span>
          )}
          <Link to="/settings" className="easy-user-pill">
            <span className="easy-avatar" aria-hidden="true">
              {(username || 'J').slice(0, 1).toUpperCase()}
            </span>
            <span>
              <strong>{username || 'Not signed in'}</strong>
              <span>{username ? 'Portal Administrator' : 'Sign in to Portal'}</span>
            </span>
          </Link>
        </header>
        <main id="main-content" className="easy-main" tabIndex={-1}>
          <Outlet />
        </main>
        <nav className="easy-bottom-nav" aria-label="Console sections">
          <Link to="/">Home</Link>
          <Link to="/content">Items</Link>
          <Link to="/problems">Problems{problemCount > 0 ? ` (${problemCount})` : ''}</Link>
          <Link to="/sharing">Sharing</Link>
          <Link to="/settings">Settings</Link>
        </nav>
      </div>
    </div>
  )
}
