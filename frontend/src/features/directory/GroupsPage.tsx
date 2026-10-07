import { useSearchParams } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { directoryApi } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { DirectorySearch } from './DirectorySearch'
import { DirectoryScope } from './DirectoryScope'
import { DirectoryPagination } from './DirectoryPagination'
import { GroupsTable } from './GroupsTable'
import { useDirectoryQuery } from './useDirectoryQuery'

export function GroupsPage() {
  const [params, setParams] = useSearchParams()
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
        key={params.get('q') ?? ''}
        query={params.get('q') ?? ''}
        label="Group title or keywords"
        help="Search groups visible to the signed-in account. A blank search lists visible groups."
        busy={query.isFetching}
        onSearch={(q) => setParams(q ? { q } : {})}
      />
      <div className="section-heading directory-heading">
        <h2>Visible groups</h2>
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
          <GroupsTable groups={query.data.groups} />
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
