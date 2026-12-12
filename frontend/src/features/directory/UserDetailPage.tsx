import { Link, useSearchParams } from 'react-router-dom'
import { ArrowLeft, RefreshCw } from 'lucide-react'
import { directoryApi } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { DirectoryScope } from './DirectoryScope'
import { UserAccountDetails } from './UserAccountDetails'
import { UserMemberships } from './UserMemberships'
import { PrivilegeList } from './PrivilegeList'
import { useDirectoryQuery } from './useDirectoryQuery'

export function UserDetailPage() {
  const [params] = useSearchParams()
  const username = params.get('username') ?? ''
  const valid = Boolean(username) && username.length <= 128
  const query = useDirectoryQuery(
    'user',
    [username],
    (signal) => directoryApi.user(username, signal),
    valid,
  )
  return (
    <>
      <Link to="/users" className="back-link">
        <ArrowLeft size={15} />
        Back to users
      </Link>
      {!valid ? (
        <div className="empty-state">
          <h2>Select an account</h2>
          <p>Search the user directory or enter an exact username to inspect its profile.</p>
        </div>
      ) : (
        <>
          <div className="section-heading directory-heading">
            <h2>Account inspection</h2>
            <button
              className="button button-secondary"
              disabled={query.isFetching}
              onClick={() => void query.refetch()}
            >
              <RefreshCw size={16} />
              Refresh account
            </button>
          </div>
          <RequestState
            loading={query.isPending}
            error={query.error}
            hasData={Boolean(query.data)}
          />
          {query.data ? (
            <>
              <DirectoryScope evidence={query.data}>
                This profile was read directly by username. Portal decides which fields this
                identity can see; missing fields are not a complete account or access assessment.
              </DirectoryScope>
              <UserAccountDetails user={query.data.user} />
              <UserMemberships groups={query.data.groups} truncated={query.data.groups_truncated} />
              <section className="directory-section" aria-labelledby="user-privileges-title">
                <h2 id="user-privileges-title">Portal privileges</h2>
                <p className="muted">
                  Reported privilege codes describe this profile. They do not establish Console
                  administration permissions or effective service access.
                </p>
                <PrivilegeList
                  privileges={query.data.privileges}
                  truncated={query.data.privileges_truncated}
                />
              </section>
              <ul className="inspection-notes">
                {query.data.notes.map((note, index) => (
                  <li key={`${index}-${note}`}>{note}</li>
                ))}
              </ul>
            </>
          ) : null}
        </>
      )}
    </>
  )
}
