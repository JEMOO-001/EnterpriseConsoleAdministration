import { ExternalLink, Menu, Shield } from 'lucide-react'
import { Outlet } from 'react-router-dom'
import { useHealthOverview } from '../features/health/useHealthOverview'
import { Sidebar } from './Sidebar'
import { useNavigation } from './useNavigation'
import { AccountAction } from '../features/auth/AccountAction'
import { SectionRecoveryBoundary } from './SectionRecoveryBoundary'

export function ConsoleLayout() {
  const { open, isMobile, panel, close, menuButton, toggle } = useNavigation()
  const { data } = useHealthOverview()
  return (
    <div className="console-shell">
      <a className="skip-link" href="#main-content">
        Skip to content
      </a>
      <Sidebar open={open} isMobile={isMobile} panel={panel} onClose={close} />
      {open ? (
        <button
          className="sidebar-backdrop"
          aria-label="Close navigation"
          onClick={close}
          tabIndex={-1}
        />
      ) : null}
      <div className="workspace" inert={open}>
        <header className="environment-bar">
          <div className="environment-name">
            <button
              ref={menuButton}
              className="icon-button menu-toggle"
              aria-label="Open navigation"
              aria-expanded={open}
              aria-controls="console-navigation"
              onClick={toggle}
            >
              <Menu size={20} />
            </button>
            <span className="environment-indicator" aria-hidden="true" />
            <strong>Enterprise environment</strong>
            <span className="environment-version">
              {data
                ? `Configured ${data.expected_arcgis_version} · ${data.target_os}`
                : 'Connecting to Console'}
            </span>
          </div>
          <div className="environment-actions">
            <AccountAction />
            <span className="read-only-label">
              <Shield size={14} />
              Read only
            </span>
            {data ? (
              <a className="portal-link" href={data.portal_url} target="_blank" rel="noreferrer">
                Open Portal
                <ExternalLink size={14} />
              </a>
            ) : null}
          </div>
        </header>
        <main id="main-content" className="main-content" tabIndex={-1}>
          <SectionRecoveryBoundary>
            <Outlet />
          </SectionRecoveryBoundary>
        </main>
        <footer className="workspace-footer">
          <span>Enterprise Console · Read-only workspace 0.4</span>
          <span>Results are observed from the Console host</span>
        </footer>
      </div>
    </div>
  )
}
