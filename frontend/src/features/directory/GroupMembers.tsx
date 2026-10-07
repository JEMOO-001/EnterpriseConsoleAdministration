import { Link } from 'react-router-dom'
import type { GroupMembersPage } from '../../api/directory-types'
import { userDetailUrl } from '../../api/directory'
import { membershipLabel, reportedDate } from './format'

export function GroupMembers({ page }: { page: GroupMembersPage }) {
  return (
    <>
      {page.owner ? (
        <p className="directory-message">
          Reported owner:{' '}
          <Link to={userDetailUrl(page.owner.username)}>
            {page.owner.full_name || page.owner.username}
          </Link>{' '}
          ({page.owner.username}). The owner is reported separately from the member pages.
        </p>
      ) : (
        <p className="directory-message">Portal did not report an owner in this member response.</p>
      )}
      {!page.members.length ? (
        <div className="empty-state">
          <h2>No members were returned on this page</h2>
          <p>This result is limited to the member list Portal returned to the signed-in account.</p>
        </div>
      ) : (
        <div className="table-scroll">
          <table className="probe-table directory-table">
            <caption className="sr-only">Group member page reported by Portal</caption>
            <thead>
              <tr>
                <th scope="col">Account</th>
                <th scope="col">Group role</th>
                <th scope="col">Joined</th>
              </tr>
            </thead>
            <tbody>
              {page.members.map((member) => (
                <tr key={member.username}>
                  <td>
                    <Link className="item-title" to={userDetailUrl(member.username)}>
                      {member.full_name || member.username}
                    </Link>
                    <span className="table-secondary">{member.username}</span>
                  </td>
                  <td>{membershipLabel(member.member_type)}</td>
                  <td>{reportedDate(member.joined_ms)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  )
}
