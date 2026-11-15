import { useState, type FormEvent } from 'react'
import {
  groupSharingApi,
  validIdentifier,
  validUsername,
  type SharingApplyView,
  type SharingRequestView,
} from '../../api/group-sharing'
import { useConsoleSession } from '../auth/session-context'

function groupList(groups: string[]): string {
  return groups.length ? groups.join(', ') : 'none'
}

export function GroupSharingActionsPanel({
  itemId,
  itemOwner,
}: {
  itemId: string
  itemOwner: string
}) {
  const session = useConsoleSession()
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const csrfToken = session.status?.csrf_token ?? ''
  const [groupId, setGroupId] = useState('')
  const [username, setUsername] = useState(itemOwner)
  const [operation, setOperation] = useState<'share' | 'unshare'>('share')
  const [record, setRecord] = useState<SharingRequestView | null>(null)
  const [outcome, setOutcome] = useState<SharingApplyView | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState<'preview' | 'apply' | 'recovery' | 'refresh' | null>(null)
  const [error, setError] = useState<string | null>(null)

  function failureMessage(failure: unknown): string {
    return failure instanceof Error
      ? failure.message
      : 'The sharing action could not be completed. Try again.'
  }
  async function preview(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!validIdentifier(groupId)) {
      setError('Enter a valid 32-character group ID.')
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
    try {
      setRecord(await groupSharingApi.status(record.id, new AbortController().signal))
    } catch (failure) {
      setError(failureMessage(failure))
    } finally {
      setBusy(null)
    }
  }
  const working = busy !== null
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
            <p>
              The exact group and the Portal username the change is recorded for. Saving a preview
              sends no change. Share needs a private item with no groups yet; unshare needs the
              item shared with exactly this group.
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
                {record.operation === 'share' ? 'Share' : 'Unshare'} {record.item_title} (
                {record.item_type}) with {record.group_title} for {record.username}. Membership:{' '}
                {record.membership.replaceAll('_', ' ')}. Before: {groupList(record.before_groups)};
                after: {groupList(record.requested_groups)}. Saved until{' '}
                {new Date(record.expires_at).toLocaleString()}.
              </p>
              <ul className="inspection-notes">
                {record.limitations.map((note) => (
                  <li key={note}>{note}</li>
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
                    {outcome.limitations.map((note) => (
                      <li key={note}>{note}</li>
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
