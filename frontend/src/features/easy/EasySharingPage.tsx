import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import type { PortalItem } from '../../api/content-types'
import { directoryApi } from '../../api/directory'
import type { PortalGroup } from '../../api/directory-types'
import {
  groupSharingApi,
  type SharingApplyView,
  type SharingRequestView,
} from '../../api/group-sharing'
import { itemSharingApi } from '../../api/item-sharing'
import { useConsoleSession } from '../auth/session-context'
import { RequestState } from '../../components/RequestState'
import { sharingWords } from './easy-builders'
import { CopyId, StatusPill } from './easy-kit'

function groupTitles(ids: string[], known: { id: string; title: string }[]): string {
  if (ids.length === 0) return 'none'
  return ids
    .map(
      (id) =>
        known.find((entry) => entry.id === id)?.title ??
        `${ids.length} group${ids.length === 1 ? '' : 's'}`,
    )
    .join(', ')
}

export function EasySharingPage() {
  const session = useConsoleSession()
  const signedIn = session.status?.state === 'authenticated'
  const csrfToken = session.status?.csrf_token ?? ''
  const username = session.status?.identity?.username ?? ''
  const [itemQuery, setItemQuery] = useState('')
  const [groupQuery, setGroupQuery] = useState('')
  const [item, setItem] = useState<PortalItem | null>(null)
  const [group, setGroup] = useState<PortalGroup | null>(null)
  const [operation, setOperation] = useState<'share' | 'unshare'>('share')
  const [record, setRecord] = useState<SharingRequestView | null>(null)
  const [outcome, setOutcome] = useState<SharingApplyView | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState<'preview' | 'apply' | 'recovery' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const itemParams = new URLSearchParams()
  if (itemQuery.trim()) itemParams.set('q', itemQuery.trim())
  const itemSearch = useQuery({
    queryKey: ['easy-share-items', session.status?.context_id, itemParams.toString()],
    queryFn: ({ signal }) => contentApi.search(itemParams, signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  const groupParams = new URLSearchParams({ mine: 'true' })
  if (groupQuery.trim()) groupParams.set('q', groupQuery.trim())
  const groupSearch = useQuery({
    queryKey: ['easy-share-groups', session.status?.context_id, groupParams.toString()],
    queryFn: ({ signal }) => directoryApi.groups(groupParams, signal),
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })
  const itemSharing = useQuery({
    queryKey: ['item-sharing', session.status?.context_id, item?.id],
    queryFn: ({ signal }) => itemSharingApi.read(item?.id ?? '', signal),
    enabled: session.canRead && Boolean(item),
    retry: false,
    staleTime: 30_000,
  })
  const groupDetail = useQuery({
    queryKey: ['group-detail', session.status?.context_id, group?.id],
    queryFn: ({ signal }) => directoryApi.group(group?.id ?? '', signal),
    enabled: signedIn && Boolean(group),
    retry: false,
    staleTime: 30_000,
  })

  function failureMessage(failure: unknown): string {
    return failure instanceof Error
      ? failure.message
      : 'The sharing action could not be completed. Try again.'
  }
  async function preview() {
    if (!item || !group || !username) return
    setError(null)
    setOutcome(null)
    setConfirmed(false)
    setBusy('preview')
    try {
      setRecord(await groupSharingApi.preview(item.id, group.id, username, csrfToken, operation))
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
      const next = await groupSharingApi.recovery(record.id, csrfToken)
      setRecord(next)
      setOperation('unshare')
    } catch (failure) {
      setError(failureMessage(failure))
    } finally {
      setBusy(null)
    }
  }

  const knownGroups = [
    ...(itemSharing.data?.groups ?? []),
    ...(group ? [{ id: group.id, title: group.title }] : []),
  ]
  const working = busy !== null
  const confirmVerb =
    operation === 'share'
      ? `Share with ${group?.title ?? '…'}`
      : `Unshare from ${group?.title ?? '…'}`

  return (
    <div className="easy-page">
      <header className="easy-page-head">
        <div>
          <h1>Sharing — Who can see what?</h1>
          <p className="easy-muted">
            Pick an item to see its sharing in one line, or use the 3-step safe flow below to Share
            or Unshare with a Before / After preview.
          </p>
        </div>
      </header>
      <section className="easy-card easy-lookup" aria-label="Quick lookup">
        <div className="easy-lookup-panel">
          <span className="easy-muted">Inspect an item&apos;s current sharing:</span>
          <strong>{item ? item.title : 'No item picked yet'}</strong>
          {item && itemSharing.data ? (
            <>
              <StatusPill
                status={itemSharing.data.groups.length > 0 ? 'ok' : 'unknown'}
                label={
                  itemSharing.data.groups.length > 0
                    ? `●  Shared with ${itemSharing.data.groups.length} ${itemSharing.data.groups.length === 1 ? 'group' : 'groups'} (${itemSharing.data.groups.map((entry) => entry.title).join(', ')})`
                    : '○  Private'
                }
              />
              <p className="easy-muted">
                Plain answer: {sharingWords(itemSharing.data.sharing, itemSharing.data.groups)}.
              </p>
            </>
          ) : (
            <p className="easy-muted">Pick an item in Step 1 below.</p>
          )}
        </div>
        <div className="easy-lookup-panel">
          <span className="easy-muted">Inspect a group:</span>
          <strong>{group ? `Group: ${group.title}` : 'No group picked yet'}</strong>
          {group ? (
            <p className="easy-muted">
              Owner: {group.owner} · Access: {group.access} · Members:{' '}
              {groupDetail.data?.group.member_count ?? group.member_count ?? 'unknown'}
              {group.member_type ? ` · You are ${group.member_type}` : ''}. The Console has no list
              of a group&apos;s shared items, so open the group to inspect it:{' '}
              <Link to={`/groups/${group.id}`}>Open group →</Link>
            </p>
          ) : (
            <p className="easy-muted">Pick a group in Step 2 below.</p>
          )}
        </div>
      </section>

      <section className="easy-card" aria-label="Change sharing">
        <div className="easy-card-head">
          <h2>Change Sharing — Safe 3-Step Flow (Always Previews Before &amp; After)</h2>
          <div className="easy-action-toggle" role="group" aria-label="Action">
            <button
              type="button"
              className={operation === 'share' ? 'easy-toggle-active' : 'easy-toggle'}
              aria-pressed={operation === 'share'}
              disabled={working}
              onClick={() => setOperation('share')}
            >
              Action: Share
            </button>
            <button
              type="button"
              className={operation === 'unshare' ? 'easy-toggle-active' : 'easy-toggle'}
              aria-pressed={operation === 'unshare'}
              disabled={working}
              onClick={() => setOperation('unshare')}
            >
              Action: Unshare
            </button>
          </div>
        </div>
        <div className="easy-steps">
          <section className="easy-step" aria-label="Step 1: Choose item">
            <span className="easy-step-badge">Step 1</span>
            <h3>Choose item</h3>
            <input
              aria-label="Search items by name"
              value={itemQuery}
              onChange={(event) => setItemQuery(event.currentTarget.value)}
              placeholder="Search by name…"
              disabled={working}
            />
            <ul className="easy-pick-list">
              {(itemSearch.data?.items ?? []).slice(0, 8).map((entry) => (
                <li key={entry.id}>
                  <button
                    type="button"
                    className={item?.id === entry.id ? 'easy-pick-selected' : ''}
                    disabled={working}
                    onClick={() => {
                      setItem(entry)
                      setRecord(null)
                      setOutcome(null)
                    }}
                  >
                    <strong>{entry.title}</strong>
                    <span className="easy-muted">
                      {entry.item_type} · Owner: {entry.owner}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            <RequestState
              loading={itemSearch.isPending}
              error={itemSearch.error}
              hasData={Boolean(itemSearch.data)}
            />
            {item ? (
              <div className="easy-selected-card">
                <span className="easy-selected-label">Selected Item:</span>
                <strong>{item.title}</strong>
                <span className="easy-muted">
                  Type: {item.item_type} · Owner: {item.owner}
                </span>
                <span className="easy-muted">
                  Current access:{' '}
                  {itemSharing.data
                    ? sharingWords(itemSharing.data.sharing, itemSharing.data.groups)
                    : '…'}
                </span>
                <CopyId id={item.id} />
              </div>
            ) : null}
          </section>

          <section className="easy-step" aria-label="Step 2: Choose group">
            <span className="easy-step-badge">Step 2</span>
            <h3>Choose group</h3>
            <input
              aria-label="Search your groups by name"
              value={groupQuery}
              onChange={(event) => setGroupQuery(event.currentTarget.value)}
              placeholder="Search your groups by name…"
              disabled={working || !signedIn}
            />
            {!signedIn ? <p className="easy-muted">Sign in to Portal to pick a group.</p> : null}
            <ul className="easy-pick-list">
              {(groupSearch.data?.groups ?? []).slice(0, 8).map((entry) => (
                <li key={entry.id}>
                  <button
                    type="button"
                    className={group?.id === entry.id ? 'easy-pick-selected' : ''}
                    disabled={working}
                    onClick={() => {
                      setGroup(entry)
                      setRecord(null)
                      setOutcome(null)
                    }}
                  >
                    <strong>{entry.title}</strong>
                    <span className="easy-muted">
                      {entry.owner} · {entry.access}
                      {entry.member_count !== null ? ` · ${entry.member_count} members` : ''}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            <RequestState
              loading={groupSearch.isPending}
              error={groupSearch.error}
              hasData={Boolean(groupSearch.data)}
            />
            {group ? (
              <div className="easy-selected-card">
                <span className="easy-selected-label">Selected Target Group:</span>
                <strong>{group.title}</strong>
                <span className="easy-muted">Portal Group · Owner: {group.owner}</span>
                <span className="easy-muted">
                  Action:{' '}
                  {operation === 'share'
                    ? 'Share item with this group'
                    : 'Unshare item from this group'}
                </span>
                <CopyId id={group.id} />
              </div>
            ) : null}
          </section>

          <section className="easy-step easy-step-preview" aria-label="Step 3: Preview and Confirm">
            <span className="easy-step-badge easy-step-badge-blue">Step 3</span>
            <h3>Preview &amp; Confirm</h3>
            {record && item && group ? (
              <>
                <p>
                  This will {record.operation} {record.item_title} with {record.group_title}.
                </p>
                <div className="easy-before-after">
                  <p className="easy-before">
                    <strong>Before:</strong> {groupTitles(record.before_groups, knownGroups)}
                  </p>
                  <p className="easy-after">
                    <strong>After:</strong> {groupTitles(record.requested_groups, knownGroups)}
                  </p>
                </div>
                <ul className="easy-limitations">
                  {record.limitations.map((note) => (
                    <li key={note}>{note}</li>
                  ))}
                </ul>
                <p className="easy-muted">
                  Saved until {new Date(record.expires_at).toLocaleString()}. The change is recorded
                  for {record.username} (the signed-in operator).
                </p>
                {record.apply_available ? (
                  <form
                    onSubmit={(event) => {
                      event.preventDefault()
                      void apply()
                    }}
                  >
                    <label className="easy-confirm">
                      <input
                        type="checkbox"
                        checked={confirmed}
                        onChange={(event) => setConfirmed(event.currentTarget.checked)}
                        disabled={working}
                      />{' '}
                      I confirm this exact change once. It cannot be repeated or undone from here.
                    </label>
                    <button
                      type="submit"
                      className="easy-button easy-button-navy easy-confirm-button"
                      disabled={!confirmed || working}
                    >
                      {busy === 'apply' ? 'Applying…' : confirmVerb}
                    </button>
                  </form>
                ) : (
                  <p className="easy-muted">
                    This saved record can no longer be applied
                    {record.state === 'receipt_observed'
                      ? `; Portal replied ${record.native_receipt ?? 'unknown'}.`
                      : '.'}
                  </p>
                )}
              </>
            ) : (
              <p className="easy-muted">
                Pick an item and a group first, then save a preview. Saving a preview sends no
                change. Share needs a private item with no groups yet; unshare needs the item shared
                with exactly this group.
              </p>
            )}
            <button
              type="button"
              className="easy-button easy-button-navy"
              disabled={!item || !group || working || !signedIn}
              onClick={() => void preview()}
            >
              {busy === 'preview'
                ? 'Saving preview…'
                : operation === 'share'
                  ? 'Save share preview'
                  : 'Save unshare preview'}
            </button>
            {error ? (
              <p className="easy-error" role="alert">
                {error}
              </p>
            ) : null}
          </section>
        </div>
      </section>

      {outcome && item ? (
        <section className="easy-card easy-verified" aria-label="Verification">
          <StatusPill status="ok" label="●  Verified in Portal" />
          <h2>
            Done. Portal {outcome.native_receipt === 'accepted' ? 'accepted' : 'replied'} it
            {outcome.recheck_checked_at
              ? ` at ${new Date(outcome.recheck_checked_at).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}`
              : ''}
            . Checked again:{' '}
            {outcome.recheck === 'verified'
              ? 'sharing matches what you asked for.'
              : 'the recheck could not confirm it — open the item to check.'}
          </h2>
          <p className="easy-muted">
            Portal Console automatically re-queried the item after applying the share so you know
            for sure it worked.
          </p>
          <div className="easy-verified-actions">
            <Link className="easy-button easy-button-check" to={`/content/${item.id}`}>
              Open {item.title}
            </Link>
            {record?.operation === 'share' &&
            record.state === 'receipt_observed' &&
            record.native_receipt === 'accepted' ? (
              <button
                type="button"
                className="easy-button easy-button-secondary"
                disabled={working}
                onClick={() => void recovery()}
              >
                {busy === 'recovery' ? 'Preparing recovery…' : 'Undo (Unshare)'}
              </button>
            ) : null}
          </div>
        </section>
      ) : null}
    </div>
  )
}
