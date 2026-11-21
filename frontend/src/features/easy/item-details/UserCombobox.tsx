import { useEffect, useId, useRef, useState } from 'react'
import { directoryApi } from '../../../api/directory'
import type { PortalUser } from '../../../api/directory-types'
import { useConsoleSession } from '../../auth/session-context'
import { userOptionLabel } from '../sharing-pickers'
import { filterUsers } from './user-filter'

/**
 * Searchable user picker (WAI-APG combobox, list autocomplete). The user is
 * picked from Portal's user list by name — never typed as an ID or username.
 * Focus stays in the input; the highlighted option is announced through
 * aria-activedescendant. Server search runs while typing (debounced); the
 * client-side filter covers a list the server did not narrow.
 */
export function UserCombobox({
  selectedUsername,
  onSelect,
  disabled,
}: {
  selectedUsername: string
  onSelect: (username: string) => void
  disabled?: boolean
}) {
  const session = useConsoleSession()
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const ownUsername =
    session.status?.state === 'authenticated'
      ? (session.status.identity?.username.trim() ?? '')
      : ''
  const listId = useId()
  const inputRef = useRef<HTMLInputElement>(null)
  const [users, setUsers] = useState<PortalUser[] | null>(null)
  const [total, setTotal] = useState<number | null>(null)
  const [loadingUsers, setLoadingUsers] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [searchAttempt, setSearchAttempt] = useState(0)
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)

  useEffect(() => {
    if (!signedIn) return
    let cancelled = false
    const controller = new AbortController()
    const params = new URLSearchParams()
    if (query.trim() !== '') params.set('q', query.trim())
    const handle = window.setTimeout(
      () => {
        setLoadingUsers(true)
        // A new search starts: a previous failure no longer applies.
        setLoadError(null)
        void directoryApi
          .users(params, controller.signal)
          .then((page) => {
            if (cancelled) return
            setUsers(page.users)
            setTotal(page.total)
            setLoadError(null)
          })
          .catch((failure: unknown) => {
            // A search superseded by typing (or unmount) aborts its
            // request — that is cancellation, not a failure, and the
            // cleanup below already marked it cancelled.
            if (!cancelled)
              setLoadError(
                failure instanceof Error ? failure.message : 'Portal did not return a user list.',
              )
          })
          .finally(() => {
            if (!cancelled) setLoadingUsers(false)
          })
      },
      query.trim() === '' ? 0 : 250,
    )
    return () => {
      cancelled = true
      window.clearTimeout(handle)
      controller.abort()
    }
  }, [signedIn, query, searchAttempt])

  const visible = filterUsers(users ?? [], query)
  const selected = users?.find((user) => user.username === selectedUsername) ?? null
  const selectedLabel = selected ? userOptionLabel(selected) : selectedUsername
  const countText =
    users === null
      ? ''
      : visible.length === 0
        ? 'No matches'
        : `${visible.length} ${visible.length === 1 ? 'user' : 'users'}`

  function choose(user: PortalUser) {
    setQuery('')
    setOpen(false)
    setActive(-1)
    onSelect(user.username)
    inputRef.current?.focus()
  }

  function clear() {
    setQuery('')
    setOpen(false)
    setActive(-1)
    onSelect('')
    inputRef.current?.focus()
  }

  function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      if (!open) {
        setOpen(true)
        setActive(visible.length > 0 ? 0 : -1)
      } else if (visible.length > 0) {
        setActive((current) => (current + 1) % visible.length)
      }
      return
    }
    if (event.key === 'ArrowUp') {
      event.preventDefault()
      if (open && visible.length > 0) {
        setActive((current) => (current <= 0 ? visible.length - 1 : current - 1))
      }
      return
    }
    if (event.key === 'Home' && open && visible.length > 0) {
      event.preventDefault()
      setActive(0)
      return
    }
    if (event.key === 'End' && open && visible.length > 0) {
      event.preventDefault()
      setActive(visible.length - 1)
      return
    }
    if (event.key === 'Enter') {
      event.preventDefault()
      if (open && active >= 0 && visible[active]) choose(visible[active])
      else if (open && visible.length === 1) choose(visible[0])
      return
    }
    if (event.key === 'Escape') {
      event.preventDefault()
      if (open) {
        setOpen(false)
        setActive(-1)
      } else {
        clear()
      }
    }
  }

  const activeId =
    open && active >= 0 && visible[active]
      ? `user-option-${visible[active].username.replace(/[^a-zA-Z0-9_-]/g, '-')}`
      : undefined

  return (
    <div className="easy-combobox">
      <label htmlFor={`${listId}-input`}>Search user by name</label>
      <input
        ref={inputRef}
        id={`${listId}-input`}
        type="text"
        role="combobox"
        aria-expanded={open}
        aria-controls={listId}
        aria-activedescendant={activeId}
        aria-autocomplete="list"
        autoComplete="off"
        placeholder="Type a Portal username…"
        value={query}
        disabled={disabled}
        onChange={(event) => {
          setQuery(event.currentTarget.value)
          setOpen(true)
          setActive(-1)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setOpen(false)}
        onKeyDown={onKeyDown}
      />
      {open && (visible.length > 0 || loadingUsers) ? (
        <ul className="easy-combobox-list" role="listbox" id={listId}>
          {visible.map((user, index) => (
            <li
              key={user.username}
              id={`user-option-${user.username.replace(/[^a-zA-Z0-9_-]/g, '-')}`}
              role="option"
              aria-selected={index === active}
              className={index === active ? 'easy-combobox-active' : undefined}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => choose(user)}
            >
              {userOptionLabel(user)}
            </li>
          ))}
          {loadingUsers ? <li className="easy-combobox-note">Loading…</li> : null}
        </ul>
      ) : null}
      <p aria-live="polite" className="easy-visually-hidden">
        {open ? countText : ''}
      </p>
      {open && visible.length === 0 && !loadingUsers && users !== null ? <p>No matches.</p> : null}
      {loadError ? (
        <p className="easy-error">
          The user list could not be loaded. {loadError}{' '}
          <button
            type="button"
            className="easy-button easy-button-secondary"
            onClick={() => setSearchAttempt((attempt) => attempt + 1)}
          >
            Try again
          </button>
        </p>
      ) : null}
      <p>
        {selectedUsername ? (
          <>
            Selected user: <strong>{selectedLabel}</strong>
            {selectedUsername === ownUsername ? ' (signed-in user)' : ''}{' '}
            <button
              type="button"
              className="easy-button easy-button-secondary"
              disabled={disabled}
              onClick={clear}
            >
              Clear
            </button>
          </>
        ) : (
          'No user selected.'
        )}
      </p>
      {ownUsername && selectedUsername !== ownUsername ? (
        <p>
          <button
            type="button"
            className="easy-button easy-button-secondary"
            disabled={disabled}
            onClick={() => onSelect(ownUsername)}
          >
            Use my account: {ownUsername}
          </button>
        </p>
      ) : null}
      {total !== null && users !== null && total > users.length ? (
        <p>
          Showing {users.length} of {total} users.
        </p>
      ) : null}
    </div>
  )
}
