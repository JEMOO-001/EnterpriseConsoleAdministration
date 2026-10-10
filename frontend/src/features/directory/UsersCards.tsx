import { useState } from 'react'
import { Link } from 'react-router-dom'
import type { PortalUser } from '../../api/directory-types'
import { userDetailUrl } from '../../api/directory'
import { BrowseCard } from '../../components/BrowseCard'
import { accountStatus, reportedDate } from './format'
import { UserPrivilegePreview } from './UserPrivilegePreview'

function UserCard({ user }: { user: PortalUser }) {
  const [expanded, setExpanded] = useState(false)
  return (
    <BrowseCard
      title={<Link to={userDetailUrl(user.username)}>{user.full_name || user.username}</Link>}
      subtitle={user.username}
      actions={
        <>
          <Link to={userDetailUrl(user.username)}>Account & memberships</Link>
          <Link to={`/access?${new URLSearchParams({ username: user.username })}`}>
            Investigate access
          </Link>
        </>
      }
    >
      <dl className="browse-card-facts">
        <div>
          <dt>Portal role</dt>
          <dd>{user.role ?? 'Not reported'}</dd>
        </div>
        <div>
          <dt>Account</dt>
          <dd>{accountStatus(user.disabled)}</dd>
        </div>
        <div>
          <dt>Profile visibility</dt>
          <dd>{user.access}</dd>
        </div>
        <div>
          <dt>Last sign-in</dt>
          <dd>{reportedDate(user.last_login_ms)}</dd>
        </div>
      </dl>
      <details
        className="browse-card-expansion"
        onToggle={(event) => setExpanded(event.currentTarget.open)}
      >
        <summary>Inspect reported privileges</summary>
        {expanded ? <UserPrivilegePreview username={user.username} /> : null}
      </details>
    </BrowseCard>
  )
}

export function UsersCards({ users }: { users: PortalUser[] }) {
  if (!users.length)
    return (
      <div className="empty-state">
        <h2>No visible users match</h2>
        <p>Clear the filters or check the signed-in account’s visibility.</p>
      </div>
    )
  return (
    <ul className="browse-grid" aria-label="Visible users">
      {users.map((user) => (
        <UserCard key={user.username} user={user} />
      ))}
    </ul>
  )
}
