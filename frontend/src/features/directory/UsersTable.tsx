import { Link } from 'react-router-dom'
import type { PortalUser } from '../../api/directory-types'
import { userDetailUrl } from '../../api/directory'
import { SharingBadge } from '../content/SharingBadge'
import { accountStatus, reportedDate } from './format'

export function UsersTable({ users }: { users: PortalUser[] }) {
  if (!users.length)
    return (
      <div className="empty-state">
        <h2>No visible users match</h2>
        <p>
          Clear the search, inspect an exact username, or review the signed-in account. This result
          does not establish that the account is absent from Portal.
        </p>
      </div>
    )
  return (
    <div className="table-scroll">
      <table className="probe-table directory-table">
        <caption className="sr-only">Portal users visible to the signed-in account</caption>
        <thead>
          <tr>
            <th scope="col">Account</th>
            <th scope="col">Portal role</th>
            <th scope="col">Profile visibility</th>
            <th scope="col">Account status</th>
            <th scope="col">Last login reported</th>
          </tr>
        </thead>
        <tbody>
          {users.map((user) => (
            <tr key={user.username}>
              <td>
                <Link className="item-title" to={userDetailUrl(user.username)}>
                  {user.full_name || user.username}
                </Link>
                <span className="table-secondary">{user.username}</span>
              </td>
              <td>{user.role ?? 'Not reported'}</td>
              <td>
                <SharingBadge sharing={user.access} />
              </td>
              <td>{accountStatus(user.disabled)}</td>
              <td>{reportedDate(user.last_login_ms)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
