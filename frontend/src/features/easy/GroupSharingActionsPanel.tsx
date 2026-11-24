import { useEffect, useRef, useState, type FormEvent } from 'react'
import { directoryApi } from '../../api/directory'
import type { PortalGroup, PortalUser } from '../../api/directory-types'
import {
  groupSharingApi,
  validIdentifier,
  validUsername,
  type SharingApplyView,
  type SharingRequestView,
} from '../../api/group-sharing'
import { useConsoleSession } from '../auth/session-context'
import { TypeBadge } from './easy-kit'
import { fetchAllGroups } from './group-search'
import { additivePreviewSentence, UNSHARE_SCOPE_NOTE } from './sharing-preview-words'
import { groupOptionLabel, userOptionLabel } from './sharing-pickers'

/** Titles for a list of group ids, from the groups this panel knows; an id
    with no known title is shown as itself, so the preview never hides a
    group it cannot name. */
function groupTitles(ids: string[], known: { id: string; title: string }[]): string {
  if (ids.length === 0) return 'none'
  return ids.map((id) => known.find((entry) => entry.id === id)?.title ?? id).join(', ')
}

interface GroupSharingActionsProps {
  itemId: string
  itemOwner: string
}

export function GroupSharingActionsPanel(props: GroupSharingActionsProps) {
  const session = useConsoleSession()
  return (
    <SharingActions
      key={`${session.status?.context_id ?? ''}:${props.itemId}`}
      session={session}
      {...props}
    />
  )
}

function SharingActions({
  itemId,
  itemOwner,
  session,
}: GroupSharingActionsProps & { session: ReturnType<typeof useConsoleSession> }) {
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const sessionContextId = session.status?.context_id
  const csrfToken = session.status?.csrf_token ?? ''
  const signedInUsername = session.status?.identity?.username ?? ''
  const [groupId, setGroupId] = useState('')
  const [username, setUsername] = useState(signedInUsername || itemOwner)
  const [operation, setOperation] = useState<'share' | 'unshare'>('share')
  const [groups, setGroups] = useState<PortalGroup[] | null>(null)
  const [users, setUsers] = useState<PortalUser[] | null>(null)
  const [listsError, setListsError] = useState<string | null>(null)
  const [manualGroupId, setManualGroupId] = useState(false)
  const [copied, setCopied] = useState(false)
  // Selection-first: the group and the subject user are picked from lists, never typed
  // as an ID. The lists load once after sign-in; a failed load falls back to typing.
  useEffect(() => {
    if (!signedIn) return
    const controller = new AbortController()
    // Same source as the Sharing page: every page of the signed-in user's
    // groups, not just the first 20, so a group past page one is pickable.
    void Promise.all([
      fetchAllGroups(new URLSearchParams({ mine: 'true' }), controller.signal),
      directoryApi.users(new URLSearchParams(), controller.signal),
    ])
      .then(([mine, directoryUsers]) => {
        if (controller.signal.aborted) return
        setGroups(mine)
        setUsers(directoryUsers.users)
      })
      .catch((failure: unknown) => {
        if (!controller.signal.aborted)
          setListsError(`The group and user lists could not be loaded. ${failureMessage(failure)}`)
      })
    return () => controller.abort()
  }, [signedIn, sessionContextId])
  async function copyGroupId() {
    if (!groupId) return
    try {
      await navigator.clipboard.writeText(groupId)
      setCopied(true)
    } catch {
      setCopied(false)
      setError('The browser denied access to the clipboard. Select and copy the group ID manually.')
    }
  }
  const [record, setRecord] = useState<SharingRequestView | null>(null)
  const [outcome, setOutcome] = useState<SharingApplyView | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState<'preview' | 'apply' | 'recovery' | 'refresh' | null>(null)
  const [error, setError] = useState<string | null>(null)
  // The in-flight status refresh, so a newer refresh (or unmount) can abort it
  // instead of discarding a controller nobody can reach.
  const refreshController = useRef<AbortController | null>(null)

  useEffect(() => {
    return () => refreshController.current?.abort()
  }, [])

  function failureMessage(failure: unknown): string {
    return failure instanceof Error
      ? failure.message
      : 'The sharing action could not be completed. Try again.'
  }
  async function preview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!validIdentifier(groupId)) {
      setError(groups ? 'Choose a group.' : 'Enter a valid 32-character group ID.')
      return
    }
    if (!validUsername(username)) {
      setError('Enter a valid Portal username.')
      return
    }
    setError(null)
    setOutcome(null)
    setConfirmed(false)
    setBusy('preview')
    try {
      setRecord(await groupSharingApi.preview(itemId, groupId, username, csrfToken, operation))
    } catch (failure) {
      setError(failureMessage(failure))
    } finally {
      setBusy(null)
    }
  }
  async function apply() {
    if (!record || !confirmed) return
    setError(null)
    setBusy('apply')
    try {
      const result = await groupSharingApi.apply(record.id, csrfToken)
      setOutcome(result)
      setRecord(result.request)
      setConfirmed(false)
    } catch (failure) {
      setError(failureMessage(failure))
    } finally {
      setBusy(null)
    }
  }
  async function recovery() {
    if (!record) return
    setError(null)
    setOutcome(null)
    setConfirmed(false)
    setBusy('recovery')
    try {
      setRecord(await groupSharingApi.recovery(record.id, csrfToken))
    } catch (failure) {
      setError(failureMessage(failure))
    } finally {
      setBusy(null)
    }
  }
  async function refresh() {
    if (!record) return
    setError(null)
    setBusy('refresh')
    refreshController.current?.abort()
    const controller = new AbortController()
    refreshController.current = controller
    try {
      setRecord(await groupSharingApi.status(record.id, controller.signal))
    } catch (failure) {
      if (!controller.signal.aborted) setError(failureMessage(failure))
    } finally {
      if (refreshController.current === controller) refreshController.current = null
      setBusy(null)
    }
  }
  const working = busy !== null
  const knownGroups = [
    ...(groups ?? []),
    ...(record ? [{ id: record.group_id, title: record.group_title }] : []),
  ]
  return (
    <section className="settings-section" aria-labelledby="group-sharing-actions-title">
      <h2 id="group-sharing-actions-title">Sharing actions</h2>
      <p className="muted">
        Save a preview, confirm it once, and apply a single share or unshare. The Console never
        retries an apply.
      </p>
      {signedIn ? (
        <>
          <form className="inspection-form" onSubmit={(event) => void preview(event)}>
            {listsError ? <p className="muted">{listsError}</p> : null}
            {groups !== null && groups.length > 0 && !manualGroupId ? (
              <>
                <label htmlFor="group-sharing-group">
                  Group
                  <select
                    id="group-sharing-group"
                    name="group"
                    value={groupId}
                    onChange={(event) => {
                      setGroupId(event.currentTarget.value)
                      setCopied(false)
                    }}
                    required
                    disabled={working}
                  >
                    <option value="">Choose a group…</option>
                    {groups.map((group) => (
                      <option key={group.id} value={group.id}>
                        {groupOptionLabel(group)}
                      </option>
                    ))}
                  </select>
                </label>
                {groupId ? (
                  <p className="muted">
                    <span style={{ color: 'grey' }}>{groupId}</span>{' '}
                    <button
                      className="button button-secondary"
                      type="button"
                      disabled={working}
                      onClick={() => void copyGroupId()}
                    >
                      {copied ? 'Copied' : 'Copy ID'}
                    </button>
                  </p>
                ) : null}
                <p>
                  <button
                    className="button button-secondary"
                    type="button"
                    disabled={working}
                    onClick={() => setManualGroupId(true)}
                  >
                    Enter a group ID instead
                  </button>
                </p>
              </>
            ) : (
              <>
                <label htmlFor="group-sharing-group-id">
                  Group ID
                  <input
                    id="group-sharing-group-id"
                    name="group-id"
                    value={groupId}
                    onChange={(event) => setGroupId(event.currentTarget.value.trim())}
                    placeholder="32-character group ID"
                    maxLength={32}
                    required
                    disabled={working}
                  />
                </label>
                {groups !== null && groups.length > 0 ? (
                  <p>
                    <button
                      className="button button-secondary"
                      type="button"
                      disabled={working}
                      onClick={() => {
                        setManualGroupId(false)
                        setGroupId('')
                        setCopied(false)
                      }}
                    >
                      Choose from my groups
                    </button>
                  </p>
                ) : null}
              </>
            )}
            {users !== null && users.length > 0 ? (
              <label htmlFor="group-sharing-username">
                Subject user
                <select
                  id="group-sharing-username"
                  name="username"
                  value={username}
                  onChange={(event) => setUsername(event.currentTarget.value)}
                  required
                  disabled={working}
                >
                  {users.some((user) => user.username === itemOwner) ? null : (
                    <option value={itemOwner}>{itemOwner}</option>
                  )}
                  {users.map((user) => (
                    <option key={user.username} value={user.username}>
                      {userOptionLabel(user)}
                    </option>
                  ))}
                </select>
              </label>
            ) : (
              <label htmlFor="group-sharing-username">
                Subject username
                <input
                  id="group-sharing-username"
                  name="username"
                  value={username}
                  onChange={(event) => setUsername(event.currentTarget.value)}
                  maxLength={128}
                  required
                  disabled={working}
                />
              </label>
            )}
            <p>
              The exact group and the Portal username the change is recorded for — always the
              signed-in operator. Saving a preview sends no change. Sharing adds the selected group
              and keeps the groups the item is already shared with; unsharing removes only the
              selected group.
            </p>
            <fieldset>
              <legend>Operation</legend>
              <label>
                <input
                  type="radio"
                  name="group-sharing-operation"
                  value="share"
                  checked={operation === 'share'}
                  onChange={() => setOperation('share')}
                  disabled={working}
                />{' '}
                Share
              </label>
              <label>
                <input
                  type="radio"
                  name="group-sharing-operation"
                  value="unshare"
                  checked={operation === 'unshare'}
                  onChange={() => setOperation('unshare')}
                  disabled={working}
                />{' '}
                Unshare
              </label>
            </fieldset>
            <button className="button button-primary" type="submit" disabled={working}>
              {busy === 'preview'
                ? 'Saving preview…'
                : operation === 'share'
                  ? 'Save share preview'
                  : 'Save unshare preview'}
            </button>
          </form>
          {error ? (
            <p className="auth-error" role="alert">
              {error}
            </p>
          ) : null}
          {record ? (
            <>
              <p>
                {record.operation === 'share' ? 'Share' : 'Unshare'} {record.item_title}{' '}
                <TypeBadge type={record.item_type} /> with {record.group_title} for{' '}
                {record.username}. Membership: {record.membership.replaceAll('_', ' ')}. Before:{' '}
                {groupTitles(record.before_groups, knownGroups)}; after:{' '}
                {groupTitles(record.requested_groups, knownGroups)}. Saved until{' '}
                {new Date(record.expires_at).toLocaleString()}.
              </p>
              <p>{additivePreviewSentence(record, (ids) => groupTitles(ids, knownGroups))}</p>
              {record.admin_note ? (
                <p>{record.admin_note}</p>
              ) : record.is_admin && record.username !== itemOwner ? (
                <p>Acting as Portal Administrator on behalf of {itemOwner}.</p>
              ) : null}
              {record.operation === 'unshare' ? <p>{UNSHARE_SCOPE_NOTE}</p> : null}
              <ul className="inspection-notes">
                {record.limitations.map((note, index) => (
                  <li key={`${index}-${note}`}>{note}</li>
                ))}
              </ul>
              {record.apply_available ? (
                <form
                  onSubmit={(event) => {
                    event.preventDefault()
                    void apply()
                  }}
                >
                  <label>
                    <input
                      type="checkbox"
                      checked={confirmed}
                      onChange={(event) => setConfirmed(event.currentTarget.checked)}
                      disabled={working}
                    />{' '}
                    I confirm this exact change once. It cannot be repeated or undone from here.
                  </label>
                  <button
                    className="button button-primary"
                    type="submit"
                    disabled={!confirmed || working}
                  >
                    {busy === 'apply'
                      ? 'Applying…'
                      : record.operation === 'share'
                        ? 'Apply share'
                        : 'Apply unshare'}
                  </button>
                </form>
              ) : (
                <p className="muted">
                  This saved record can no longer be applied
                  {record.state === 'receipt_observed'
                    ? `; Portal replied ${record.native_receipt ?? 'unknown'}.`
                    : '.'}
                </p>
              )}
              {outcome ? (
                <>
                  <p>
                    Portal replied: {outcome.native_receipt}. Recheck: {outcome.recheck}
                    {outcome.recheck_checked_at
                      ? ` at ${new Date(outcome.recheck_checked_at).toLocaleString()}`
                      : ''}
                    .
                  </p>
                  <ul className="inspection-notes">
                    {outcome.limitations.map((note, index) => (
                      <li key={`${index}-${note}`}>{note}</li>
                    ))}
                  </ul>
                </>
              ) : null}
              {record.operation === 'share' &&
              record.state === 'receipt_observed' &&
              record.native_receipt === 'accepted' ? (
                <>
                  <p className="muted">
                    Supported recovery creates a new explicit unshare preview for this share. It is
                    not guaranteed rollback after external edits.
                  </p>
                  <button
                    className="button button-secondary"
                    type="button"
                    disabled={working}
                    onClick={() => void recovery()}
                  >
                    {busy === 'recovery' ? 'Preparing recovery…' : 'Prepare supported recovery'}
                  </button>
                </>
              ) : null}
              <button
                className="button button-secondary"
                type="button"
                disabled={working}
                onClick={() => void refresh()}
              >
                {busy === 'refresh' ? 'Refreshing…' : 'Refresh saved request'}
              </button>
            </>
          ) : null}
        </>
      ) : (
        <p>Sign in to Portal to change group sharing.</p>
      )}
    </section>
  )
}
