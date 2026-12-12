import { Link, useParams, useSearchParams } from 'react-router-dom'
import { ArrowLeft, RefreshCw } from 'lucide-react'
import { directoryApi } from '../../api/directory'
import { validItemId } from '../../api/content'
import { RequestState } from '../../components/RequestState'
import { DirectoryScope } from './DirectoryScope'
import { DirectoryPagination } from './DirectoryPagination'
import { GroupDetails } from './GroupDetails'
import { GroupMembers } from './GroupMembers'
import { useDirectoryQuery } from './useDirectoryQuery'

export function GroupDetailPage() {
  const id = useParams().groupId ?? ''
  const [params, setParams] = useSearchParams()
  const valid = validItemId(id)
  const detail = useDirectoryQuery('group', [id], (signal) => directoryApi.group(id, signal), valid)
  const members = useDirectoryQuery(
    'group-members',
    [id, params.toString()],
    (signal) => directoryApi.members(id, params, signal),
    valid && Boolean(detail.data),
  )
  function move(start: number) {
    setParams({ start: String(start) })
  }
  return (
    <>
      <Link to="/groups" className="back-link">
        <ArrowLeft size={15} />
        Back to groups
      </Link>
      {!valid ? (
        <div className="empty-state">
          <h2>Select a valid group</h2>
          <p>Open a group from the visible group directory.</p>
        </div>
      ) : (
        <>
          <div className="section-heading directory-heading">
            <h2>Group inspection</h2>
            <button
              className="button button-secondary"
              disabled={detail.isFetching}
              onClick={() => void detail.refetch()}
            >
              <RefreshCw size={16} />
              Refresh group
            </button>
          </div>
          <RequestState
            loading={detail.isPending}
            error={detail.error}
            hasData={Boolean(detail.data)}
          />
          {detail.data ? (
            <>
              <DirectoryScope evidence={detail.data}>
                Group metadata and member-list visibility are checked separately. Membership does
                not establish effective access to an application or service.
              </DirectoryScope>
              <GroupDetails group={detail.data.group} />
              <section className="directory-section" aria-labelledby="group-members-title">
                <div className="section-heading directory-heading">
                  <h2 id="group-members-title">Reported members</h2>
                  <button
                    className="button button-secondary"
                    disabled={members.isFetching}
                    onClick={() => void members.refetch()}
                  >
                    <RefreshCw size={16} />
                    Refresh members
                  </button>
                </div>
                <RequestState
                  loading={members.isPending}
                  error={members.error}
                  hasData={Boolean(members.data)}
                />
                {members.data ? (
                  <>
                    <GroupMembers page={members.data} />
                    <DirectoryPagination
                      page={members.data}
                      count={members.data.members.length}
                      busy={members.isFetching}
                      label="Group member pages"
                      onMove={move}
                    />
                    <p className="check-meta">
                      Member list read {new Date(members.data.checked_at).toLocaleString()}
                    </p>
                  </>
                ) : null}
              </section>
              <ul className="inspection-notes">
                {detail.data.notes.map((note, index) => (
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
