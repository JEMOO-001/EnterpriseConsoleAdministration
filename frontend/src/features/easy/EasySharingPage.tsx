import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { contentApi, validItemId } from '../../api/content'
import type { PortalItem } from '../../api/content-types'
import { directoryApi } from '../../api/directory'
import type { PortalGroup } from '../../api/directory-types'
import { groupSharingApi } from '../../api/group-sharing'
import { dependencySharingApi } from '../../api/group-sharing-dependencies'
import { itemSharingApi } from '../../api/item-sharing'
import { useConsoleSession } from '../auth/session-context'
import { RequestState } from '../../components/RequestState'
import { CopyId, TypeBadge } from './easy-kit'
import { SharingApprovals } from './SharingApprovals'
import { SharingDependencies } from './SharingDependencies'
import { SharingLookup } from './SharingLookup'
import { SharingOutcome } from './SharingOutcome'
import { useSharingWorkflow } from './useSharingWorkflow'
import { useDebouncedQuery } from './useDebouncedQuery'
import { fetchAllGroups, mergeGroupLists } from './group-search'
import { dependencyShareTargets } from './dependency-sharing'
import { ItemKindFilter, kindTypes, type ItemKindId } from '../jean/ItemKindFilter'
import { usePairedMapLayer } from './pair-layer'
import { additivePreviewSentence, UNSHARE_SCOPE_NOTE } from './sharing-preview-words'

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
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const csrfToken = session.status?.csrf_token ?? ''
  const username = session.status?.identity?.username ?? ''
  const [searchParams] = useSearchParams()
  const preselectedItemId = searchParams.get('item') ?? ''
  const [itemQuery, setItemQuery] = useState('')
  const [kindId, setKindId] = useState<ItemKindId>('all')
  const [moreItems, setMoreItems] = useState(false)
  const [moreGroups, setMoreGroups] = useState(false)
  const [groupQuery, setGroupQuery] = useState('')
  const [pickedItem, setPickedItem] = useState<PortalItem | null>(null)
  const [group, setGroup] = useState<PortalGroup | null>(null)
  const [operation, setOperation] = useState<'share' | 'unshare'>('share')
  const itemSearchTerm = useDebouncedQuery(itemQuery)
  const groupSearchTerm = useDebouncedQuery(groupQuery)

  const itemParams = new URLSearchParams()
  if (itemSearchTerm) itemParams.set('q', itemSearchTerm)
  if (kindTypes(kindId)) itemParams.set('item_type', kindTypes(kindId))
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
  if (groupSearchTerm) groupParams.set('q', groupSearchTerm)
  const groupSearch = useQuery({
    queryKey: ['easy-share-groups', session.status?.context_id, groupParams.toString()],
    queryFn: async ({ signal }) => {
      // "Mine" first: the groups the signed-in user owns or belongs to.
      // The old picker showed only this list's first page, then only its
      // first 8 rows, with no count — so most groups never appeared.
      const mine = await fetchAllGroups(groupParams, signal)
      if (!groupSearchTerm) return { groups: mine, total: mine.length }
      // A search also asks Portal's global group search, so a group the
      // signed-in user does not belong to (e.g. one another user belongs
      // to) is found instead of silently returning nothing. Sharing to it
      // is still decided by the preview, not by this list.
      const visibleParams = new URLSearchParams()
      visibleParams.set('q', groupSearchTerm)
      const visible = await fetchAllGroups(visibleParams, signal)
      const groups = mergeGroupLists(mine, visible)
      return { groups, total: groups.length }
    },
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

  const pairQuery = usePairedMapLayer(item, session.status?.context_id, signedIn)
  const pair = pairQuery.data ?? null
  const {
    record,
    pairRecord,
    pairOutcome,
    outcome,
    confirmed,
    setConfirmed,
    busy,
    error,
    withDependencies,
    batchResults,
    batchConfirmed,
    setBatchConfirmed,
    approvePair,
    setApprovePair,
    revokeBusy,
    preview,
    apply,
    recovery,
    applyWithDependencies,
    revokeApproval,
    toggleDependencies,
    resetSelection,
  } = useSharingWorkflow({
    item,
    pair,
    group,
    username,
    csrfToken,
    operation,
    setOperation,
    dependencyPlan,
    itemSharing,
    approvals,
  })

  const knownGroups = [
    ...(itemSharing.data?.groups ?? []),
    ...(group ? [{ id: group.id, title: group.title }] : []),
  ]
  const dependencyTargets =
    dependencyPlan.data && item ? dependencyShareTargets(dependencyPlan.data, item.id) : []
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
      <SharingLookup
        signedIn={signedIn}
        item={item}
        group={group}
        itemSharing={itemSharing}
        groupDetail={groupDetail}
      />

      <section className="easy-card" aria-label="Change sharing">
        <div className="easy-card-head">
          <h2>Change sharing</h2>
          <div className="easy-action-toggle" role="group" aria-label="Action">
            <button
              type="button"
              className={operation === 'share' ? 'easy-toggle-active' : 'easy-toggle'}
              aria-pressed={operation === 'share'}
              disabled={working}
              onClick={() => {
                setOperation('share')
                resetSelection()
              }}
            >
              Share
            </button>
            <button
              type="button"
              className={operation === 'unshare' ? 'easy-toggle-active' : 'easy-toggle'}
              aria-pressed={operation === 'unshare'}
              disabled={working}
              onClick={() => {
                setOperation('unshare')
                resetSelection()
              }}
            >
              Unshare
            </button>
          </div>
        </div>
        <div className="easy-steps">
          <section className="easy-step" aria-label="Step 1: Choose item">
            <span className="easy-step-badge">Step 1</span>
            <h3>Which item?</h3>
            <ItemKindFilter value={kindId} onChange={(id) => { setKindId(id); setMoreItems(false) }} disabled={working} />
            <input
              aria-label="Search items by name"
              value={itemQuery}
              onChange={(event) => setItemQuery(event.currentTarget.value)}
              placeholder="Search by name…"
              disabled={working}
            />
            <ul className="easy-pick-list">
              {(itemSearch.data?.items ?? []).filter((row) => row.item_type !== 'Map Service').slice(0, moreItems ? 20 : 5).map((entry) => (
                <li key={entry.id}>
                  <button
                    type="button"
                    className={item?.id === entry.id ? 'easy-pick-selected' : ''}
                    disabled={working}
                    onClick={() => {
                      setPickedItem(entry)
                      resetSelection()
                    }}
                  >
                    <span className="easy-item-name">
                      <strong>{entry.title}</strong>
                      <TypeBadge type={entry.item_type} />
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {(itemSearch.data?.items.length ?? 0) > 5 && !moreItems ? (
              <button type="button" className="j-link" onClick={() => setMoreItems(true)}>Show more</button>
            ) : null}
            <RequestState
              loading={itemSearch.isPending}
              error={itemSearch.error}
              hasData={Boolean(itemSearch.data)}
              onRetry={() => void itemSearch.refetch()}
            />
            {!pickedItem && preselectedItem.error ? (
              <RequestState
                loading={false}
                error={preselectedItem.error}
                onRetry={() => void preselectedItem.refetch()}
              />
            ) : null}
            {item ? (
              <div className="easy-selected-card">
                <span className="easy-selected-label">Selected Item:</span>
                <span className="easy-item-name">
                  <strong>{item.title}</strong>
                  <TypeBadge type={item.item_type} />
                </span>
                {item.item_type === 'Feature Service' ? (
                  <span className={pair ? 'easy-muted' : 'j-pair-none'}>
                    {pairQuery.isPending
                      ? 'Looking for its map image layer…'
                      : pair
                        ? `Changes together with ${pair.title} (map image layer).`
                        : 'No paired map image layer found; only this layer will change.'}
                  </span>
                ) : null}
              </div>
            ) : null}
          </section>

          <section className="easy-step" aria-label="Step 2: Choose group">
            <span className="easy-step-badge">Step 2</span>
            <h3>Which group?</h3>
            <input
              aria-label="Search your groups by name"
              value={groupQuery}
              onChange={(event) => setGroupQuery(event.currentTarget.value)}
              placeholder="Search your groups by name…"
              disabled={working || !signedIn}
            />
            {!signedIn ? <p className="easy-muted">Sign in to Portal to pick a group.</p> : null}
            {groupSearch.data ? (
              <p className="easy-muted">
                {groupSearch.data.groups.length} group
                {groupSearch.data.groups.length === 1 ? '' : 's'}
                {groupSearchTerm ? ' found' : ' you own or belong to'}.
              </p>
            ) : null}
            <ul className="easy-pick-list">
              {(groupSearch.data?.groups ?? []).slice(0, moreGroups ? 200 : 5).map((entry) => (
                <li key={entry.id}>
                  <button
                    type="button"
                    className={group?.id === entry.id ? 'easy-pick-selected' : ''}
                    disabled={working}
                    onClick={() => {
                      setGroup(entry)
                      resetSelection()
                    }}
                  >
                    <strong>{entry.title}</strong>
                    <span className="easy-muted">
                      {entry.owner} · {entry.access}
                      {entry.member_type &&
                      entry.member_type !== 'unknown' &&
                      entry.member_type !== 'none'
                        ? ` · ${entry.member_type}`
                        : ''}
                      {entry.member_count !== null ? ` · ${entry.member_count} members` : ''}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {(groupSearch.data?.groups.length ?? 0) > 5 && !moreGroups ? (
              <button type="button" className="j-link" onClick={() => setMoreGroups(true)}>Show all {groupSearch.data?.groups.length}</button>
            ) : null}
            <RequestState
              loading={signedIn && groupSearch.isPending}
              error={signedIn ? groupSearch.error : null}
              hasData={Boolean(groupSearch.data)}
              onRetry={() => void groupSearch.refetch()}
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
            <h3>Check and confirm</h3>
            {record && item && group ? (
              <>
                <p>
                  This will {record.operation} {record.item_title} with {record.group_title}.
                </p>
                <p>{additivePreviewSentence(record, (ids) => groupTitles(ids, knownGroups))}</p>
                {record.admin_note ? (
                  <p>{record.admin_note}</p>
                ) : record.is_admin && record.username !== item.owner ? (
                  <p>Acting as Portal Administrator on behalf of {item.owner}.</p>
                ) : null}
                {record.operation === 'unshare' ? (
                  <p>{UNSHARE_SCOPE_NOTE}</p>
                ) : withDependencies && dependencyTargets.length > 0 ? (
                  <p>
                    Also sharing with {record.group_title}:{' '}
                    {dependencyTargets.map((target) => target.title).join(', ')}.
                  </p>
                ) : null}
                <div className="easy-before-after">
                  <p className="easy-before">
                    <strong>Before:</strong> {groupTitles(record.before_groups, knownGroups)}
                  </p>
                  <p className="easy-after">
                    <strong>After:</strong> {groupTitles(record.requested_groups, knownGroups)}
                  </p>
                </div>
                {pairRecord ? (
                  <>
                    <p className="j-pair-head">Also changed together: {pairRecord.item_title} (map image layer)</p>
                    <div className="easy-before-after">
                      <p className="easy-before">
                        <strong>Before:</strong> {groupTitles(pairRecord.before_groups, knownGroups)}
                      </p>
                      <p className="easy-after">
                        <strong>After:</strong> {groupTitles(pairRecord.requested_groups, knownGroups)}
                      </p>
                    </div>
                  </>
                ) : item.item_type === 'Feature Service' && !pairQuery.isPending ? (
                  <p className="j-pair-none">No paired map image layer found. Only this feature layer is in this preview.</p>
                ) : null}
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
                      I confirm this exact change{pairRecord ? ' to both layers' : ''} once. It cannot be repeated or undone from here.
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
                change. Sharing adds the selected group and keeps the groups the item is already
                shared with; unsharing removes only the selected group.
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
        <SharingApprovals
          approvals={approvals}
          working={working}
          revokeBusy={revokeBusy}
          revokeApproval={revokeApproval}
        />
      ) : null}
      {operation === 'share' && item && group && signedIn ? (
        <SharingDependencies
          dependencyPlan={dependencyPlan}
          item={item}
          group={group}
          working={working}
          applying={busy === 'batch'}
          withDependencies={withDependencies}
          toggleDependencies={toggleDependencies}
          batchConfirmed={batchConfirmed}
          setBatchConfirmed={setBatchConfirmed}
          batchResults={batchResults}
          applyWithDependencies={applyWithDependencies}
        />
      ) : null}

      {outcome && item ? (
        <SharingOutcome
          outcome={outcome}
          item={item}
          working={working}
          recovering={busy === 'recovery'}
          recover={recovery}
        />
      ) : null}

      {pairOutcome && pairRecord ? (
        <p className={pairOutcome.native_receipt === 'accepted' ? 'easy-muted' : 'j-pair-none'}>
          {pairRecord.item_title} (map image layer): Portal replied{' '}
          {pairOutcome.native_receipt ?? 'unknown'}
          {pairOutcome.recheck === 'verified' ? ', recheck confirmed.' : ', recheck unverified.'}
        </p>
      ) : null}
    </div>
  )
}
