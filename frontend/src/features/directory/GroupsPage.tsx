import { useSearchParams } from 'react-router-dom'
import { lazy, Suspense, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import { directoryApi } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { DirectorySearch } from './DirectorySearch'
import { DirectoryScope } from './DirectoryScope'
import { DirectoryPagination } from './DirectoryPagination'
import { GroupsTable } from './GroupsTable'
import { BrowseViewToggle, type BrowseView } from '../../components/BrowseViewToggle'
import { useDirectoryQuery } from './useDirectoryQuery'

const GroupsCards = lazy(() =>
  import('./GroupsCards').then((module) => ({ default: module.GroupsCards })),
)

export function GroupsPage() {
  const [params, setParams] = useSearchParams()
  const [view, setView] = useState<BrowseView>('cards')
  const query = useDirectoryQuery('groups', [params.toString()], (signal) =>
    directoryApi.groups(params, signal),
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
        label="Filter by group title or keywords"
        help="Visible groups load automatically, sorted by title. Open a card to inspect metadata and members."
        sort={params.get('sort') ?? 'title'}
        order={params.get('order') ?? 'asc'}
        sortOptions={[
          { value: 'title', label: 'Title' },
          { value: 'owner', label: 'Owner' },
          { value: 'created', label: 'Created' },
          { value: 'modified', label: 'Modified' },
        ]}
        busy={query.isFetching}
        onSearch={(q, sort, order) => setParams({ ...(q ? { q } : {}), sort, order })}
      />
      <div className="section-heading directory-heading">
        <h2>Visible groups</h2>
        <BrowseViewToggle view={view} onChange={setView} />
        <button
          className="button button-secondary"
          disabled={query.isFetching}
          onClick={() => void query.refetch()}
        >
          <RefreshCw size={16} />
          Refresh groups
        </button>
      </div>
      <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      {query.data ? (
        <>
          <DirectoryScope evidence={query.data}>
            Only indexed groups visible to this account are returned. Group visibility and
            membership-list permission are separate observations.
          </DirectoryScope>
          {view === 'cards' ? (
            <Suspense fallback={<p role="status">Loading group cards…</p>}>
              <GroupsCards groups={query.data.groups} />
            </Suspense>
          ) : (
            <GroupsTable groups={query.data.groups} />
          )}
          <DirectoryPagination
            page={query.data}
            count={query.data.groups.length}
            busy={query.isFetching}
            label="Group pages"
            onMove={move}
          />
        </>
      ) : null}
    </>
  )
}
