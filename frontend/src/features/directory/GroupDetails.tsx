import { Link } from 'react-router-dom'
import type { PortalGroup } from '../../api/directory-types'
import { userDetailUrl } from '../../api/directory'
import { reportedDate } from './format'

function reportedBoolean(value: boolean | null) {
  return value === null ? 'Not reported' : value ? 'Yes' : 'No'
}

export function GroupDetails({ group }: { group: PortalGroup }) {
  return (
    <section className="directory-detail" aria-label="Group details">
      <h2>{group.title}</h2>
      {group.snippet ? <p className="directory-message">{group.snippet}</p> : null}
      <dl className="directory-facts">
        <div>
          <dt>Owner</dt>
          <dd>
            <Link to={userDetailUrl(group.owner)}>{group.owner}</Link>
          </dd>
        </div>
        <div>
          <dt>Group ID</dt>
          <dd>
            <code>{group.id}</code>
          </dd>
        </div>
        <div>
          <dt>Organization ID</dt>
          <dd>{group.org_id ?? 'Not reported'}</dd>
        </div>
        <div>
          <dt>Visibility</dt>
          <dd>{group.access}</dd>
        </div>
        <div>
          <dt>Invitation only</dt>
          <dd>{reportedBoolean(group.is_invitation_only)}</dd>
        </div>
        <div>
          <dt>Only owners and managers may share</dt>
          <dd>{reportedBoolean(group.is_view_only)}</dd>
        </div>
        <div>
          <dt>Created</dt>
          <dd>{reportedDate(group.created_ms)}</dd>
        </div>
        <div>
          <dt>Modified</dt>
          <dd>{reportedDate(group.modified_ms)}</dd>
        </div>
      </dl>
    </section>
  )
}
