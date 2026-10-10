import { Link } from 'react-router-dom'
import type { PortalGroup } from '../../api/directory-types'
import { userDetailUrl } from '../../api/directory'
import { BrowseCard } from '../../components/BrowseCard'
import { reportedDate } from './format'

export function GroupsCards({ groups }: { groups: PortalGroup[] }) {
  if (!groups.length)
    return (
      <div className="empty-state">
        <h2>No visible groups match</h2>
        <p>Clear the filters or check the signed-in account’s visibility.</p>
      </div>
    )
  return (
    <ul className="browse-grid" aria-label="Visible groups">
      {groups.map((group) => (
        <BrowseCard
          key={group.id}
          title={<Link to={`/groups/${group.id}`}>{group.title}</Link>}
          subtitle="Portal group"
          actions={<Link to={`/groups/${group.id}`}>Metadata & members</Link>}
        >
          {group.snippet ? <p className="browse-card-description">{group.snippet}</p> : null}
          <dl className="browse-card-facts">
            <div>
              <dt>Owner</dt>
              <dd>
                <Link to={userDetailUrl(group.owner)}>{group.owner}</Link>
              </dd>
            </div>
            <div>
              <dt>Visibility</dt>
              <dd>{group.access}</dd>
            </div>
            <div>
              <dt>Invitation only</dt>
              <dd>
                {group.is_invitation_only === null
                  ? 'Not reported'
                  : group.is_invitation_only
                    ? 'Yes'
                    : 'No'}
              </dd>
            </div>
            <div>
              <dt>Modified</dt>
              <dd>{reportedDate(group.modified_ms)}</dd>
            </div>
          </dl>
        </BrowseCard>
      ))}
    </ul>
  )
}
