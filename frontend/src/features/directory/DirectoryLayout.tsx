import { NavLink, Outlet } from 'react-router-dom'
import { PageHeading } from '../../components/PageHeading'

export function DirectoryLayout() {
  return (
    <>
      <PageHeading
        title="Users & groups"
        description="Find accounts, inspect visible memberships, and review the roles reported by Portal."
      />
      <nav className="directory-navigation" aria-label="Users and groups sections">
        <NavLink to="/users">Users</NavLink>
        <NavLink to="/groups">Groups</NavLink>
        <NavLink to="/roles">Roles</NavLink>
      </nav>
      <Outlet />
    </>
  )
}
