import { Link, NavLink, Outlet } from 'react-router-dom'
import { PageHeading } from '../../components/PageHeading'
import { useConsoleSession } from '../auth/session-context'

export function InventoryLayout() {
  const session = useConsoleSession()
  return (
    <>
      <PageHeading
        title="Enterprise inventory"
        description="Inspect configured infrastructure and visible catalogs, with a separate health observation for each resource."
      />
      <nav className="directory-navigation" aria-label="Enterprise inventory sections">
        <NavLink to="/services">Servers & services</NavLink>
        <NavLink to="/machines">Machines</NavLink>
        <NavLink to="/datastores">Data stores</NavLink>
        <NavLink to="/gateways">Gateways</NavLink>
        <NavLink to="/certificates">Certificates</NavLink>
        <NavLink to="/platform">Portal platform</NavLink>
      </nav>
      {session.status?.state === 'authenticated' ? (
        <Outlet />
      ) : (
        <section className="empty-state">
          <h2>Sign in to inspect Enterprise inventory</h2>
          <p>
            Discovery uses your verified Portal account and the targets configured on the Console
            backend. Saved observations are private to your account.
          </p>
          <div className="detail-actions">
            <Link className="button button-primary" to="/signin">
              Sign in to Portal
            </Link>
          </div>
        </section>
      )}
    </>
  )
}
