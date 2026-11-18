import { useEffect, useState } from 'react'
import { directoryApi } from '../../api/directory'
import type { PortalUser } from '../../api/directory-types'
import { useConsoleSession } from '../auth/session-context'
import { userOptionLabel } from './sharing-pickers'

/**
 * Selection-first user picker for the Easy Console (replaces the deleted
 * features/access UserPicker, which depended on the removed directory
 * feature). The user is picked from the visible-user list, never typed as
 * an ID; a failed list load falls back to typing the username.
 */
export function EasyUserPicker({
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
  const session = useConsoleSession()
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const ownUsername =
    session.status?.state === 'authenticated'
      ? (session.status.identity?.username.trim() ?? '')
      : ''
  const [users, setUsers] = useState<PortalUser[] | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [manual, setManual] = useState(false)

  useEffect(() => {
    if (!signedIn) return
    const controller = new AbortController()
    void directoryApi
      .users(new URLSearchParams(), controller.signal)
      .then((page) => {
        if (controller.signal.aborted) return
        setUsers(page.users)
        setLoadError(null)
      })
      .catch((failure: unknown) => {
        if (controller.signal.aborted) return
        setUsers(null)
        setLoadError(
          failure instanceof Error ? failure.message : 'Portal did not return a user list.',
        )
      })
    return () => controller.abort()
  }, [signedIn])

  return (
    <div className="easy-user-picker">
      {loadError ? (
        <p className="easy-error" role="alert">
          Could not load users. {loadError}
        </p>
      ) : null}
      <p className="easy-muted">
        Selected user:{' '}
        <strong>
          <bdi>{username || (publicSelected ? 'Public audience' : 'No user selected')}</bdi>
        </strong>
      </p>
      {ownUsername ? (
        <p>
          <button
            type="button"
            className="easy-button easy-button-secondary"
            aria-pressed={username === ownUsername}
            disabled={busy}
            onClick={() => onSelect(ownUsername)}
          >
            Use my account: <bdi>{ownUsername}</bdi>
          </button>
        </p>
      ) : null}
      {users !== null && users.length > 0 && !manual ? (
        <>
          <label htmlFor="easy-user-trace-user">
            Choose a user
            <select
              id="easy-user-trace-user"
              name="user"
              value={username}
              onChange={(event) => onSelect(event.currentTarget.value)}
              disabled={busy}
            >
              <option value="">Choose a user…</option>
              {users.map((user) => (
                <option key={user.username} value={user.username}>
                  {userOptionLabel(user)}
                </option>
              ))}
            </select>
          </label>
          <p>
            <button
              type="button"
              className="easy-button easy-button-secondary"
              disabled={busy}
              onClick={() => setManual(true)}
            >
              Enter a username instead
            </button>
          </p>
        </>
      ) : (
        <>
          <label htmlFor="easy-user-trace-username">
            Username
            <input
              id="easy-user-trace-username"
              name="username"
              value={username}
              onChange={(event) => onSelect(event.currentTarget.value)}
              maxLength={128}
              disabled={busy}
            />
          </label>
          {users !== null && users.length > 0 ? (
            <p>
              <button
                type="button"
                className="easy-button easy-button-secondary"
                disabled={busy}
                onClick={() => setManual(false)}
              >
                Choose from the list
              </button>
            </p>
          ) : null}
        </>
      )}
      <p>
        <button
          type="button"
          className="easy-button easy-button-secondary"
          aria-pressed={publicSelected}
          disabled={busy}
          onClick={onSelectPublic}
        >
          Public audience
        </button>
      </p>
    </div>
  )
}
