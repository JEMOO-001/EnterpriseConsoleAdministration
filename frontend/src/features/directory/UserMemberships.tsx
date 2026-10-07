import { Link } from 'react-router-dom'
import type { UserMembership } from '../../api/directory-types'
import { SharingBadge } from '../content/SharingBadge'
import { membershipLabel } from './format'

export function UserMemberships({
  groups,
  truncated,
}: {
  groups: UserMembership[] | null
  truncated: boolean
}) {
  return (
    <section className="directory-section" aria-labelledby="user-memberships-title">
      <h2 id="user-memberships-title">Reported group memberships</h2>
      <p className="muted">
        Groups returned with this account’s profile. Missing membership details stay unconfirmed.
      </p>
      {groups === null ? (
        <p className="directory-message">Portal did not report memberships in this response.</p>
      ) : !groups.length ? (
        <p className="directory-message">
          No groups were returned. This observation does not establish effective access to content.
        </p>
      ) : (
        <div className="table-scroll">
          <table className="probe-table directory-table">
            <caption className="sr-only">Group memberships reported for the inspected user</caption>
            <thead>
              <tr>
                <th scope="col">Group</th>
                <th scope="col">Owner</th>
                <th scope="col">Visibility</th>
                <th scope="col">Reported membership</th>
              </tr>
            </thead>
            <tbody>
              {groups.map(({ group, member_type }) => (
                <tr key={group.id}>
                  <td>
                    <Link className="item-title" to={`/groups/${group.id}`}>
                      {group.title}
                    </Link>
                  </td>
                  <td>{group.owner}</td>
                  <td>
                    <SharingBadge sharing={group.access} />
                  </td>
                  <td>{membershipLabel(member_type)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {truncated ? (
        <p className="inspection-warning" role="status">
          Showing the first 100 returned groups. Additional memberships exceed this inspection
          limit.
        </p>
      ) : null}
    </section>
  )
}
