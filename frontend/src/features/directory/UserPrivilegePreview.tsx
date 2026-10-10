import { Link } from 'react-router-dom'
import { directoryApi, userDetailUrl } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { useDirectoryQuery } from './useDirectoryQuery'

export function UserPrivilegePreview({ username }: { username: string }) {
  const query = useDirectoryQuery('user', [username], (signal) =>
    directoryApi.user(username, signal),
  )
  const detail = query.data
  return (
    <div className="browse-privileges">
      <RequestState loading={query.isPending} error={query.error} hasData={Boolean(detail)} />
      {detail ? (
        <>
          {detail.privileges === null ? (
            <p>Portal did not report this account’s privileges.</p>
          ) : detail.privileges.length ? (
            <>
              <p>
                {detail.privileges.length} reported privilege codes
                {detail.privileges_truncated ? ' (limited)' : ''}.
              </p>
              <ul>
                {detail.privileges.slice(0, 5).map((privilege) => (
                  <li key={privilege}>
                    <code>{privilege}</code>
                  </li>
                ))}
              </ul>
              {detail.privileges.length > 5 ? <p>Showing the first five codes.</p> : null}
            </>
          ) : (
            <p>No privileges were returned in this observation.</p>
          )}
          <p>Privileges do not establish access to a particular feature layer.</p>
          <Link to={userDetailUrl(username)}>All reported privileges and memberships</Link>
        </>
      ) : null}
    </div>
  )
}
