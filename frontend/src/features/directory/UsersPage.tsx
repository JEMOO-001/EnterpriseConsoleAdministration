import { useNavigate, useSearchParams } from 'react-router-dom'
import { lazy, Suspense, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { directoryApi, userDetailUrl } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { DirectorySearch } from './DirectorySearch'
import { DirectoryScope } from './DirectoryScope'
import { DirectoryPagination } from './DirectoryPagination'
import { UsersTable } from './UsersTable'
import { BrowseViewToggle, type BrowseView } from '../../components/BrowseViewToggle'
import { useDirectoryQuery } from './useDirectoryQuery'

const UsersCards = lazy(() =>
  import('./UsersCards').then((module) => ({ default: module.UsersCards })),
)

export function UsersPage() {
  const [params, setParams] = useSearchParams()
  const navigate = useNavigate()
  const [view, setView] = useState<BrowseView>('cards')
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
        key={params.toString()}
        query={params.get('q') ?? ''}
        label="Filter by username or full name"
        help="Visible accounts load automatically, sorted by username. Filter the directory or expand a card to read reported privileges."
        sort={params.get('sort') ?? 'username'}
        order={params.get('order') ?? 'asc'}
        sortOptions={[
          { value: 'username', label: 'Username' },
          { value: 'fullname', label: 'Full name' },
          { value: 'created', label: 'Created' },
        ]}
        busy={query.isFetching}
        onSearch={(q, sort, order) => setParams({ ...(q ? { q } : {}), sort, order })}
        onInspect={(username) => navigate(userDetailUrl(username))}
      />
      <div className="section-heading directory-heading">
        <h2>Visible users</h2>
        <BrowseViewToggle view={view} onChange={setView} />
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
          <p className="muted browse-help">
            Open an account, inspect privileges, or choose it for an access investigation. Portal
            account changes are not available in this Console yet.
          </p>
          {view === 'cards' ? (
            <Suspense fallback={<p role="status">Loading user cards…</p>}>
              <UsersCards users={query.data.users} />
            </Suspense>
          ) : (
            <UsersTable users={query.data.users} />
          )}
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
