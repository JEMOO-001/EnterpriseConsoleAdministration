import { useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { contentApi, validItemId } from '../../api/content'
import type { PortalItem } from '../../api/content-types'
import { directoryApi } from '../../api/directory'
import type { PortalGroup } from '../../api/directory-types'
import {
  groupSharingApi,
  type SharingApplyView,
  type SharingApproval,
  type SharingRequestView,
} from '../../api/group-sharing'
import { dependencySharingApi } from '../../api/group-sharing-dependencies'
import { itemSharingApi } from '../../api/item-sharing'
import { useConsoleSession } from '../auth/session-context'
import { RequestState } from '../../components/RequestState'
import { sharingWords } from './easy-builders'
import {
  approvableTargets,
  dependencyPlanReasonText,
  groupSharingWords,
  planCounts,
  runDependencyShare,
  type DependencyShareResult,
} from './dependency-sharing'
import { CopyId, StatusPill, TypeBadge } from './easy-kit'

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
  const [searchParams] = useSearchParams()
  const preselectedItemId = searchParams.get('item') ?? ''
  const [itemQuery, setItemQuery] = useState('')
  const [groupQuery, setGroupQuery] = useState('')
  const [pickedItem, setPickedItem] = useState<PortalItem | null>(null)
  const [group, setGroup] = useState<PortalGroup | null>(null)
  const [operation, setOperation] = useState<'share' | 'unshare'>('share')
  const [record, setRecord] = useState<SharingRequestView | null>(null)
  const [outcome, setOutcome] = useState<SharingApplyView | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState<'preview' | 'apply' | 'recovery' | 'batch' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [withDependencies, setWithDependencies] = useState(false)
  const [batchResults, setBatchResults] = useState<DependencyShareResult[] | null>(null)
  const [batchConfirmed, setBatchConfirmed] = useState(false)
  const [approvePair, setApprovePair] = useState(false)
  const [revokeBusy, setRevokeBusy] = useState<string | null>(null)

  const itemParams = new URLSearchParams()
  if (itemQuery.trim()) itemParams.set('q', itemQuery.trim())
  const itemSearch = useQuery({
    queryKey: ['easy-share-items', session.status?.context_id, itemParams.toString()],
    queryFn: ({ signal }) => contentApi.search(itemParams, signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  // Deep link from an investigation (e.g. a user trace): pre-select the item
  // named by ?item= so the fix starts with Step 1 already done. The picked
  // item wins once the operator chooses one; until then the deep link is the
  // selection, derived during render rather than copied into state.
  const preselectedItem = useQuery({
    queryKey: ['easy-share-preselected', session.status?.context_id, preselectedItemId],
    queryFn: ({ signal }) => contentApi.detail(preselectedItemId, signal),
    enabled: session.canRead && validItemId(preselectedItemId) && !pickedItem,
    retry: false,
    staleTime: 30_000,
  })
  const item = pickedItem ?? preselectedItem.data?.item ?? null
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
    enabled: signedIn && Boolean(item),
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
  const dependencyPlan = useQuery({
    queryKey: ['easy-share-dependencies', session.status?.context_id, item?.id, group?.id],
    queryFn: ({ signal }) =>
      dependencySharingApi.plan(item?.id ?? '', group?.id ?? '', username, signal),
    enabled: signedIn && operation === 'share' && Boolean(item) && Boolean(group),
    retry: false,
    staleTime: 30_000,
  })
  const approvals = useQuery({
    queryKey: ['easy-share-approvals', session.status?.context_id],
    queryFn: ({ signal }) => groupSharingApi.listApprovals(signal),
    enabled: signedIn,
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
      // The confirm tick IS the approval: ticking it records the share AND
      // unshare approvals for this exact item and group (a preview has always
      // required both legs), so the preview can be saved with no .env edit
      // and no restart. Without the tick, the preview relies on a .env grant.
      if (approvePair) {
        await groupSharingApi.recordApprovalPair(
          item.id,
          group.id,
          username,
          csrfToken,
          item.title,
          group.title,
        )
        setApprovePair(false)
        void approvals.refetch()
      }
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
      void itemSharing.refetch()
      if (operation === 'share') void dependencyPlan.refetch()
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
  async function applyWithDependencies() {
    if (!group || !username || !batchConfirmed) return
    const targets = dependencyPlan.data ? approvableTargets(dependencyPlan.data) : []
    if (targets.length === 0) return
    setError(null)
    setBatchResults(null)
    setBusy('batch')
    try {
      // The combined confirm records one approval per item first — the root
      // approval never covers a layer — then each item runs its own preview →
      // confirm → apply → recheck. An item whose approval fails is reported
      // per item by the batch run below.
      for (const target of targets) {
        try {
          await groupSharingApi.recordApprovalPair(
            target.itemId,
            group.id,
            username,
            csrfToken,
            target.title,
            group.title,
          )
        } catch (failure) {
          setError(failureMessage(failure))
        }
      }
      void approvals.refetch()
      setBatchResults(
        await runDependencyShare(targets, group.id, username, csrfToken, groupSharingApi),
      )
      setBatchConfirmed(false)
      void itemSharing.refetch()
      void dependencyPlan.refetch()
    } catch (failure) {
      setError(failureMessage(failure))
    } finally {
      setBusy(null)
    }
  }
  async function revokeApproval(approval: SharingApproval) {
    setError(null)
    setRevokeBusy(approval.id)
    try {
      await groupSharingApi.revokeApproval(approval.id, csrfToken)
      void approvals.refetch()
      void dependencyPlan.refetch()
    } catch (failure) {
      setError(failureMessage(failure))
    } finally {
      setRevokeBusy(null)
    }
  }
  function resetBatch() {
    setWithDependencies(false)
    setBatchResults(null)
    setBatchConfirmed(false)
  }

  const knownGroups = [
    ...(itemSharing.data?.groups ?? []),
    ...(group ? [{ id: group.id, title: group.title }] : []),
  ]
  const working = busy !== null
  const targets = dependencyPlan.data ? approvableTargets(dependencyPlan.data) : []
  const counts = dependencyPlan.data ? planCounts(dependencyPlan.data) : null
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
          <span className="easy-item-name">
            <strong>{item ? item.title : 'No item picked yet'}</strong>
            {item ? <TypeBadge type={item.item_type} /> : null}
          </span>
          {!item ? (
            <p className="easy-muted">Pick an item in Step 1 below.</p>
          ) : !signedIn ? (
            <p>
              <Link to="/signin">Sign in to inspect sharing</Link>.
            </p>
          ) : (
            <>
              <RequestState
                loading={itemSharing.isPending}
                error={itemSharing.error}
                onRetry={() => void itemSharing.refetch()}
              />
              {itemSharing.data && !itemSharing.isError ? (
                <>
                  <StatusPill
                    status={itemSharing.data.sharing === 'unknown' ? 'unknown' : 'ok'}
                    label={sharingWords(itemSharing.data.sharing, itemSharing.data.groups)}
                  />
                  {itemSharing.data.group_evidence === 'unavailable' ? (
                    <p className="easy-muted">Portal did not report the item’s groups.</p>
                  ) : null}
                </>
              ) : null}
            </>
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
              of a group&apos;s shared items — open the group in Portal to inspect it.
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
              onClick={() => {
                setOperation('share')
                resetBatch()
              }}
            >
              Action: Share
            </button>
            <button
              type="button"
              className={operation === 'unshare' ? 'easy-toggle-active' : 'easy-toggle'}
              aria-pressed={operation === 'unshare'}
              disabled={working}
              onClick={() => {
                setOperation('unshare')
                resetBatch()
              }}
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
                      setPickedItem(entry)
                      setRecord(null)
                      setOutcome(null)
                      resetBatch()
                    }}
                  >
                    <span className="easy-item-name">
                      <strong>{entry.title}</strong>
                      <TypeBadge type={entry.item_type} />
                    </span>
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
                <span className="easy-item-name">
                  <strong>{item.title}</strong>
                  <TypeBadge type={item.item_type} />
                </span>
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
                      resetBatch()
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
            {item && group && !record ? (
              <>
                <label className="easy-confirm">
                  <input
                    type="checkbox"
                    checked={approvePair}
                    onChange={(event) => setApprovePair(event.currentTarget.checked)}
                    disabled={working}
                  />{' '}
                  I approve {operation === 'share' ? 'sharing' : 'unsharing'} {item.title} with{' '}
                  {group.title}, and {operation === 'share' ? 'unsharing' : 'sharing'} it again if
                  needed.
                </label>
                <p className="easy-muted">
                  Approving records this in the Console — no .env edit, no restart. It covers only
                  this item, this group, and you. Without the tick, saving a preview needs a .env
                  grant for the same change.
                </p>
              </>
            ) : null}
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

      {signedIn ? (
        <section className="easy-card" aria-label="Approved sharing">
          <div className="easy-card-head">
            <h2>Approved sharing — in the Console, no .env edit</h2>
          </div>
          <p className="easy-muted">
            Each approval covers one item, one group, one operation, and you. Approving is what lets
            a preview be saved; revoking blocks further previews and applies for that change at
            once. Revoking never changes anything in Portal itself.
          </p>
          <RequestState
            loading={approvals.isPending}
            error={approvals.error}
            hasData={Boolean(approvals.data)}
          />
          {(approvals.data?.approvals ?? []).length === 0 && approvals.data ? (
            <p className="easy-muted">
              No approvals recorded yet. Tick the approval box in Step 3 above, or approve when
              sharing with dependencies below.
            </p>
          ) : null}
          <ul className="easy-dep-tree">
            {(approvals.data?.approvals ?? []).map((approval) => (
              <li key={approval.id} className="easy-dep-row">
                <div>
                  <strong>
                    {approval.item_title ?? 'Item'} — {approval.operation}
                  </strong>
                  <span className="easy-muted">
                    {approval.group_title ?? 'Group'} · by {approval.username} ·{' '}
                    {new Date(approval.created_at).toLocaleString()}
                    {approval.revoked
                      ? ` · revoked ${approval.revoked_at ? new Date(approval.revoked_at).toLocaleString() : ''}`
                      : ''}
                  </span>
                  {approval.item_title ? <CopyId id={approval.item_id} /> : null}
                  {!approval.revoked ? (
                    <button
                      type="button"
                      className="easy-button easy-button-secondary"
                      disabled={working || revokeBusy !== null}
                      onClick={() => void revokeApproval(approval)}
                    >
                      {revokeBusy === approval.id ? 'Revoking…' : 'Revoke'}
                    </button>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      {operation === 'share' && item && group && signedIn ? (
        <section className="easy-card" aria-label="Share with dependencies">
          <div className="easy-card-head">
            <h2>Share with dependencies — so it actually works</h2>
          </div>
          <p className="easy-muted">
            Portal shares items one by one: sharing {item.title} does not share its layers, and
            sharing an app does not share its maps or layers. This list shows every dependency and
            whether {group.title} can already reach it.
          </p>
          <RequestState
            loading={dependencyPlan.isPending}
            error={dependencyPlan.error}
            hasData={Boolean(dependencyPlan.data)}
          />
          {dependencyPlan.data ? (
            <>
              <p className="easy-muted">
                {counts?.share ?? 0} to share · {counts?.none ?? 0} already work ·{' '}
                {counts?.blocked ?? 0} blocked
                {dependencyPlan.data.dependencies_truncated
                  ? ' · Only the first 24 dependencies are shown.'
                  : ''}
              </p>
              <ul className="easy-dep-tree">
                {[dependencyPlan.data.root, ...dependencyPlan.data.dependencies].map((entry) => (
                  <li
                    key={entry.key}
                    className="easy-dep-row"
                    style={{ paddingLeft: `${entry.depth * 16}px` }}
                  >
                    <div>
                      <span className="easy-item-name">
                        <strong>{entry.title ?? 'External service address'}</strong>
                        {entry.kind === 'item' ? <TypeBadge type={entry.item_type} /> : null}
                      </span>
                      <span className="easy-muted">
                        {entry.kind === 'url'
                          ? 'Service address'
                          : `${entry.item_type ?? 'Item'}${entry.depth === 0 ? ' · This item' : ''}`}
                      </span>
                      <StatusPill
                        status={
                          entry.group_sharing === 'shared'
                            ? 'ok'
                            : entry.group_sharing === 'not_shared'
                              ? 'check'
                              : 'unknown'
                        }
                        label={
                          entry.group_sharing === 'shared'
                            ? `●  ${groupSharingWords(entry.group_sharing)}`
                            : entry.group_sharing === 'not_shared'
                              ? `○  ${groupSharingWords(entry.group_sharing)}`
                              : `?  ${groupSharingWords(entry.group_sharing)}`
                        }
                      />
                      <p className="easy-muted">
                        {entry.plan === 'share'
                          ? `Will share with ${group.title}.`
                          : entry.plan === 'none'
                            ? dependencyPlanReasonText[entry.plan_reason ?? 'already_shared']
                            : `Blocked — ${entry.plan_reason ? dependencyPlanReasonText[entry.plan_reason] : entry.note}`}
                      </p>
                      {entry.plan_reason === 'not_owned' ||
                      entry.plan_reason === 'unsupported_type' ? (
                        <p className="easy-muted">{entry.note}</p>
                      ) : null}
                      {entry.item_id ? <CopyId id={entry.item_id} /> : null}
                    </div>
                  </li>
                ))}
              </ul>
              {targets.length > 0 ? (
                <>
                  <label className="easy-confirm">
                    <input
                      type="checkbox"
                      checked={withDependencies}
                      onChange={(event) => {
                        setWithDependencies(event.currentTarget.checked)
                        setBatchResults(null)
                        setBatchConfirmed(false)
                      }}
                      disabled={working}
                    />{' '}
                    Share with dependencies — share {item.title} and the {targets.length} item
                    {targets.length === 1 ? '' : 's'} above that still need it, in one go.
                  </label>
                  {withDependencies ? (
                    <>
                      <div className="easy-before-after">
                        <p className="easy-before">
                          <strong>Before:</strong> none of these are shared with {group.title} yet.
                        </p>
                        <p className="easy-after">
                          <strong>After:</strong> {targets.map((target) => target.title).join(', ')}{' '}
                          shared with {group.title}.
                        </p>
                      </div>
                      <p className="easy-muted">
                        Confirming records one approval per item above (share and unshare for each)
                        — the root approval never covers a layer. Each item still gets its own
                        preview, apply, and recheck.
                      </p>
                      {counts && counts.blocked > 0 ? (
                        <p className="easy-muted">
                          {counts.blocked} blocked item{counts.blocked === 1 ? '' : 's'}{' '}
                          {counts.blocked === 1 ? 'is' : 'are'} not attempted — see the reasons
                          above.
                        </p>
                      ) : null}
                      <ul className="easy-limitations">
                        {dependencyPlan.data.limitations.map((note) => (
                          <li key={note}>{note}</li>
                        ))}
                      </ul>
                      <form
                        onSubmit={(event) => {
                          event.preventDefault()
                          void applyWithDependencies()
                        }}
                      >
                        <label className="easy-confirm">
                          <input
                            type="checkbox"
                            checked={batchConfirmed}
                            onChange={(event) => setBatchConfirmed(event.currentTarget.checked)}
                            disabled={working}
                          />{' '}
                          I confirm each of these exact changes once. They cannot be repeated or
                          undone from here.
                        </label>
                        <button
                          type="submit"
                          className="easy-button easy-button-navy easy-confirm-button"
                          disabled={!batchConfirmed || working}
                        >
                          {busy === 'batch'
                            ? 'Sharing…'
                            : `Share ${targets.length} item${targets.length === 1 ? '' : 's'} with ${group.title}`}
                        </button>
                      </form>
                    </>
                  ) : null}
                </>
              ) : (
                <p className="easy-muted">
                  Nothing here still needs sharing — every dependency is already shared with{' '}
                  {group.title} or open to the group another way.
                </p>
              )}
              {batchResults ? (
                <div className="easy-batch-results" aria-label="Share results">
                  <h3>Share results</h3>
                  <ul className="easy-dep-tree">
                    {batchResults.map((result) => (
                      <li key={result.itemId} className="easy-dep-row">
                        <div>
                          <span className="easy-item-name">
                            <strong>{result.title}</strong>
                            <TypeBadge type={result.itemType} />
                          </span>
                          <StatusPill
                            status={
                              result.status === 'accepted_verified'
                                ? 'ok'
                                : result.status === 'accepted_unverified'
                                  ? 'check'
                                  : 'broken'
                            }
                            label={
                              result.status === 'accepted_verified'
                                ? '●  Shared and verified'
                                : result.status === 'accepted_unverified'
                                  ? '●  Accepted — recheck could not confirm'
                                  : result.status === 'refused'
                                    ? '○  Portal refused'
                                    : '○  Failed'
                            }
                          />
                          <p className="easy-muted">{result.detail}</p>
                          <Link to={`/items/${result.itemId}`}>Open {result.title}</Link>
                        </div>
                      </li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </>
          ) : null}
        </section>
      ) : null}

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
            <Link className="easy-button easy-button-check" to={`/items/${item.id}`}>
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
