import { NavLink, Outlet } from 'react-router-dom'
import { PageHeading } from '../../components/PageHeading'

export function OperationsLayout() {
  return (
    <>
      <PageHeading
        title="Operation history"
        description="Inspect recorded Console steps and manage your health, inventory and monitoring collectors."
      />
      <nav className="directory-navigation" aria-label="Operation sections">
        <NavLink to="/traces">History</NavLink>
        <NavLink to="/jobs">Collectors</NavLink>
      </nav>
      <Outlet />
    </>
  )
}
