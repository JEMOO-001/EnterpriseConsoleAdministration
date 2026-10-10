import { useId, useState } from 'react'
import { directoryApi } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { useConsoleSession } from '../auth/session-context'
import { DirectorySearch } from '../directory/DirectorySearch'
import { DirectoryPagination } from '../directory/DirectoryPagination'
import { useDirectoryQuery } from '../directory/useDirectoryQuery'

export function UserPicker({
  username,
  onSelect,
  busy,
}: {
  username: string
  onSelect: (username: string) => void
  busy: boolean
}) {
  const heading = useId()
  const session = useConsoleSession()
  const [params, setParams] = useState(() => new URLSearchParams())
  const query = useDirectoryQuery('users', [params.toString()], (signal) =>
    directoryApi.users(params, signal),
  )
  function move(start: number) {
    const next = new URLSearchParams(params)
    next.set('start', String(start))
    setParams(next)
  }
  return (
    <section className="resource-picker" aria-labelledby={heading}>
      <h2 id={heading}>Choose the audience</h2>
      <p className="browse-help">
        Selected: <strong>{username || 'Public / anonymous'}</strong>
      </p>
      <button
        type="button"
        className="button button-secondary"
        aria-pressed={!username}
        disabled={busy}
        onClick={() => onSelect('')}
      >
        Public audience
      </button>
      {session.status?.state === 'authenticated' ? (
        <>
          <DirectorySearch
            key={params.toString()}
            query={params.get('q') ?? ''}
            label="Filter users by name"
            help="Select a visible account. This compares observed sharing and memberships; it does not sign in as that user."
            busy={query.isFetching}
            onSearch={(q) => setParams(new URLSearchParams(q ? { q } : {}))}
          />
          <RequestState
            loading={query.isPending}
            error={query.error}
            hasData={Boolean(query.data)}
          />
          {query.data ? (
            <>
              {!query.data.users.length ? <p>No visible users match these filters.</p> : null}
              <ul className="audience-options" aria-label="Visible user choices">
                {query.data.users.map((user) => (
                  <li key={user.username}>
                    <button
                      type="button"
                      className="button button-secondary"
                      aria-pressed={username === user.username}
                      disabled={busy}
                      onClick={() => onSelect(user.username)}
                    >
                      <span>
                        {user.full_name || user.username}
                        <small>
                          {user.username} · {user.role ?? 'Role not reported'}
                        </small>
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              <DirectoryPagination
                page={query.data}
                count={query.data.users.length}
                busy={query.isFetching}
                label="Audience user pages"
                onMove={move}
              />
            </>
          ) : null}
        </>
      ) : (
        <p className="muted browse-help">Sign in to choose a named Portal user.</p>
      )}
    </section>
  )
}
