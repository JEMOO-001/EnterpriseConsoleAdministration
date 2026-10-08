import { NavLink, Outlet } from 'react-router-dom'
import { PageHeading } from '../../components/PageHeading'

export function MonitoringLayout() {
  return (
    <>
      <PageHeading
        title="Monitoring & logs"
        description="Inspect existing service statistics and bounded diagnostic events using your current Portal account."
      />
      <nav className="directory-navigation monitoring-navigation" aria-label="Monitoring sections">
        <NavLink to="/monitoring" end>
          Service statistics
        </NavLink>
        <NavLink to="/monitoring/databases">Database metrics</NavLink>
        <NavLink to="/monitoring/history">Retained history</NavLink>
        <NavLink to="/monitoring/hosts">Windows & IIS</NavLink>
        <NavLink to="/logs">Logs Center</NavLink>
        <NavLink to="/traces">Console operations</NavLink>
      </nav>
      <Outlet />
    </>
  )
}
