import { useNavigate, useSearchParams } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { directoryApi, userDetailUrl } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { DirectorySearch } from './DirectorySearch'
import { DirectoryScope } from './DirectoryScope'
import { DirectoryPagination } from './DirectoryPagination'
import { UsersTable } from './UsersTable'
import { useDirectoryQuery } from './useDirectoryQuery'

export function UsersPage() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const query = useDirectoryQuery('users', [params.toString()], (signal) =>
    directoryApi.users(params, signal),
  )
  function move(start: number) {
    const next = new URLSearchParams(params)
    next.set('start', String(start))
    setParams(next)
  }
  return (
    <>
      <DirectorySearch
        key={params.get('q') ?? ''}
        query={params.get('q') ?? ''}
        label="Username or full name"
        help="Search visible indexed accounts, or inspect a known exact username directly. A blank search lists visible accounts."
        busy={query.isFetching}
        onSearch={(q) => setParams(q ? { q } : {})}
        onInspect={(username) => navigate(userDetailUrl(username))}
      />
      <div className="section-heading directory-heading">
        <h2>Visible users</h2>
        <button
          className="button button-secondary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={16} />
          Refresh users
        </button>
      </div>
      <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      {query.data ? (
        <>
          <DirectoryScope evidence={query.data}>
            Results follow this account’s Portal visibility and search index. A missing user may be
            private, outside your visibility, or not indexed yet.
          </DirectoryScope>
          <UsersTable users={query.data.users} />
          <DirectoryPagination
            page={query.data}
            count={query.data.users.length}
            busy={query.isFetching}
            label="User pages"
            onMove={move}
          />
        </>
      ) : null}
    </>
  )
}
