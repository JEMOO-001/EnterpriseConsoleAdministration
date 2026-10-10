import { useId, useState } from 'react'
import { directoryApi } from '../../api/directory'
import { RequestState } from '../../components/RequestState'
import { useConsoleSession } from '../auth/session-context'
import { DirectorySearch } from '../directory/DirectorySearch'
import { DirectoryPagination } from '../directory/DirectoryPagination'
import { useDirectoryQuery } from '../directory/useDirectoryQuery'

export function UserPicker({
  username,
  publicSelected,
  onSelect,
  onSelectPublic,
  busy,
}: {
  username: string
  publicSelected: boolean
  onSelect: (username: string) => void
  onSelectPublic: () => void
  busy: boolean
}) {
  const heading = useId()
  const session = useConsoleSession()
  const ownUsername =
    session.status?.state === 'authenticated'
      ? (session.status.identity?.username.trim() ?? '')
      : ''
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
      <h2 id={heading}>Choose a user</h2>
      <p className="browse-help">
        Selected user:{' '}
        <strong>
          <bdi>
            {username || (publicSelected ? 'Public audience (advanced)' : 'No user selected')}
          </bdi>
        </strong>
      </p>
      {session.status?.state === 'authenticated' ? (
        <>
          {ownUsername ? (
            <button
              type="button"
              className="button button-secondary"
              aria-pressed={username === ownUsername}
              disabled={busy}
              onClick={() => onSelect(ownUsername)}
            >
              Use my account: <bdi>{ownUsername}</bdi>
            </button>
          ) : null}
          <DirectorySearch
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
      <details className="picker-disclosure">
        <summary>Advanced: check the public audience</summary>
        <p className="browse-help">
          Inspect sharing for an anonymous audience instead of a named user. This does not test a
          visitor’s session or service access.
        </p>
        <button
          type="button"
          className="button button-secondary"
          aria-pressed={publicSelected}
          disabled={busy}
          onClick={onSelectPublic}
        >
          Check public audience
        </button>
      </details>
    </section>
  )
}
