import { Link } from 'react-router-dom'
import type { PortalGroup } from '../../api/directory-types'
import { userDetailUrl } from '../../api/directory'
import { SharingBadge } from '../content/SharingBadge'
import { reportedDate } from './format'

export function GroupsTable({ groups }: { groups: PortalGroup[] }) {
  if (!groups.length)
    return (
      <div className="empty-state">
        <h2>No visible groups match</h2>
        <p>
          Clear the search or review the signed-in account. Private groups may be outside its
          visibility.
        </p>
      </div>
    )
  return (
    <div className="table-scroll">
      <table className="probe-table directory-table">
        <caption className="sr-only">Groups visible to the signed-in Portal account</caption>
        <thead>
          <tr>
            <th scope="col">Group</th>
            <th scope="col">Owner</th>
            <th scope="col">Visibility</th>
            <th scope="col">Modified</th>
          </tr>
        </thead>
        <tbody>
          {groups.map((group) => (
            <tr key={group.id}>
              <td>
                <Link className="item-title" to={`/groups/${group.id}`}>
                  {group.title}
                </Link>
                {group.snippet ? <span className="table-secondary">{group.snippet}</span> : null}
              </td>
              <td>
                <Link to={userDetailUrl(group.owner)}>{group.owner}</Link>
              </td>
              <td>
                <SharingBadge sharing={group.access} />
              </td>
              <td>{reportedDate(group.modified_ms)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
