import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { contentApi, validItemId } from '../../api/content'
import type { PortalItem } from '../../api/content-types'
import { directoryApi } from '../../api/directory'
import type { PortalGroup } from '../../api/directory-types'
import {
  groupSharingApi,
  type SharingApproval,
  type SharingRequestView,
} from '../../api/group-sharing'
import { useConsoleSession } from '../auth/session-context'
import { RequestState } from '../../components/RequestState'
import { Card } from '../jean/kit'
import { TypeBadge } from './easy-kit'
import { SharingApprovals } from './SharingApprovals'
import { useDebouncedQuery } from './useDebouncedQuery'
import { fetchAllGroups, mergeGroupLists } from './group-search'
import { findPairedMapLayer } from './pair-layer'
import { ItemKindFilter, kindTypes, type ItemKindId } from '../jean/ItemKindFilter'
import { UNSHARE_SCOPE_NOTE } from './sharing-preview-words'

/**
 * Give access: two questions and one confirm.
 *
 * 1. Who gets it? — one group.
 * 2. What do they get? — tick as many items as they should be able to open.
 *
 * Review and confirm saves one preview per item (and per paired map image layer) and shows the
 * Before/After for each of them; the confirm tick covers exactly that list and nothing else.
 * Nothing is written until the confirm button is pressed.
 */

interface PlanRow {
  item: PortalItem
  record: SharingRequestView
  pair: { item: PortalItem; record: SharingRequestView } | null
}
interface Skipped {
  title: string
  reason: string
}
interface Applied {
  title: string
  receipt: string
  recheck: string
}

function groupNames(ids: string[], group: PortalGroup | null): string {
  if (ids.length === 0) return 'none'
  if (group && ids.length === 1 && ids[0] === group.id) return group.title
  return `${ids.length} group${ids.length === 1 ? '' : 's'}`
}

function failureText(failure: unknown): string {
  return failure instanceof Error
    ? failure.message
    : 'The Console received an unexpected sharing error.'
}

export function EasySharingPage() {
  const session = useConsoleSession()
  const signedIn = session.canRead && session.status?.state === 'authenticated'
  const csrfToken = session.status?.csrf_token ?? ''
  const username = session.status?.identity?.username ?? ''
  const [searchParams] = useSearchParams()
  const preselectedItemId = searchParams.get('item') ?? ''

  const [operation, setOperation] = useState<'share' | 'unshare'>('share')
  const [group, setGroup] = useState<PortalGroup | null>(null)
  const [picked, setPicked] = useState<PortalItem[]>([])
  const [groupQuery, setGroupQuery] = useState('')
  const [itemQuery, setItemQuery] = useState('')
  const [kindId, setKindId] = useState<ItemKindId>('all')
  const [moreItems, setMoreItems] = useState(false)
  const [phase, setPhase] = useState<'pick' | 'review'>('pick')
  const [rows, setRows] = useState<PlanRow[] | null>(null)
  const [skipped, setSkipped] = useState<Skipped[]>([])
  const [applied, setApplied] = useState<Applied[] | null>(null)
  const [confirmed, setConfirmed] = useState(false)
  const [busy, setBusy] = useState<'review' | 'apply' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [revokeBusy, setRevokeBusy] = useState<string | null>(null)

  const groupSearchTerm = useDebouncedQuery(groupQuery)
  const itemSearchTerm = useDebouncedQuery(itemQuery)

  const groupParams = new URLSearchParams({ mine: 'true' })
  if (groupSearchTerm) groupParams.set('q', groupSearchTerm)
  const groupSearch = useQuery({
    queryKey: ['easy-share-groups', session.status?.context_id, groupParams.toString()],
    queryFn: async ({ signal }) => {
      const mine = await fetchAllGroups(groupParams, signal)
      if (!groupSearchTerm) return { groups: mine, total: mine.length }
      const visible = await fetchAllGroups(new URLSearchParams({ q: groupSearchTerm }), signal)
      const groups = mergeGroupLists(mine, visible)
      return { groups, total: groups.length }
    },
    enabled: signedIn,
    retry: false,
    staleTime: 30_000,
  })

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
  const preselected = useQuery({
    queryKey: ['easy-share-preselected', session.status?.context_id, preselectedItemId],
    queryFn: ({ signal }) => contentApi.detail(preselectedItemId, signal),
    enabled: signedIn && validItemId(preselectedItemId) && picked.length === 0,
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
  const groupDetail = useQuery({
    queryKey: ['group-detail', session.status?.context_id, group?.id],
    queryFn: ({ signal }) => directoryApi.group(group?.id ?? '', signal),
    enabled: signedIn && Boolean(group),
    retry: false,
    staleTime: 30_000,
  })

  const deepLinked = preselected.data?.item ?? null
  const chosen =
    deepLinked && !picked.some((entry) => entry.id === deepLinked.id)
      ? [deepLinked, ...picked]
      : picked
  const featureCount = chosen.filter((entry) => entry.item_type === 'Feature Service').length
  const working = busy !== null

  function toggleItem(entry: PortalItem) {
    setPhase('pick')
    setRows(null)
    setSkipped([])
    setConfirmed(false)
    setError(null)
    setApplied(null)
    setPicked((current) =>
      current.some((row) => row.id === entry.id)
        ? current.filter((row) => row.id !== entry.id)
        : [...current, entry],
    )
  }

  function chooseGroup(entry: PortalGroup) {
    setGroup(entry)
    setPhase('pick')
    setRows(null)
    setSkipped([])
    setConfirmed(false)
    setError(null)
    setApplied(null)
  }

  async function review() {
    if (!group || chosen.length === 0 || working) return
    setBusy('review')
    setError(null)
    setApplied(null)
    try {
      const plan: PlanRow[] = []
      const misses: Skipped[] = []
      for (const entry of chosen) {
        let record: SharingRequestView
        try {
          record = await groupSharingApi.preview(entry.id, group.id, username, csrfToken, operation)
        } catch (failure) {
          misses.push({ title: entry.title, reason: failureText(failure) })
          continue
        }
        let pair: PlanRow['pair'] = null
        if (entry.item_type === 'Feature Service') {
          try {
            const pairItem = await findPairedMapLayer(entry, new AbortController().signal)
            if (pairItem) {
              pair = {
                item: pairItem,
                record: await groupSharingApi.preview(
                  pairItem.id,
                  group.id,
                  username,
                  csrfToken,
                  operation,
                ),
              }
            }
          } catch (failure) {
            misses.push({
              title: entry.title,
              reason: `its map image layer could not be previewed, so neither layer is included. ${failureText(failure)}`,
            })
            continue
          }
        }
        plan.push({ item: entry, record, pair })
      }
      setRows(plan)
      setSkipped(misses)
      setConfirmed(false)
      setPhase('review')
      if (plan.length === 0) {
        setError('Nothing could be previewed, so there is nothing to confirm. Nothing was changed.')
      }
    } finally {
      setBusy(null)
    }
  }

  async function apply() {
    if (!group || !rows || !confirmed || working) return
    if (rows.some((row) => !row.record.apply_available)) return
    setBusy('apply')
    setError(null)
    const done: Applied[] = []
    try {
      for (const row of rows) {
        const first = await groupSharingApi.apply(row.record.id, csrfToken)
        done.push({
          title: row.item.title,
          receipt: first.native_receipt ?? 'unknown',
          recheck: first.recheck,
        })
        if (row.pair) {
          try {
            const second = await groupSharingApi.apply(row.pair.record.id, csrfToken)
            done.push({
              title: row.pair.item.title,
              receipt: second.native_receipt ?? 'unknown',
              recheck: second.recheck,
            })
          } catch (failure) {
            setApplied(done)
            throw new Error(
              `${row.item.title} was changed but its map image layer "${row.pair.item.title}" was NOT. Review and apply that pair again right away so both match. ${failureText(failure)}`,
            )
          }
        }
      }
      setApplied(done)
      setRows(null)
      setSkipped([])
      setConfirmed(false)
      setPhase('pick')
      setPicked([])
      void approvals.refetch()
    } catch (failure) {
      setError(failureText(failure))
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
    } catch (failure) {
      setError(failureText(failure))
    } finally {
      setRevokeBusy(null)
    }
  }

  const confirmable = Boolean(
    rows && rows.length > 0 && rows.every((row) => row.record.apply_available),
  )
  const pairCount = rows?.filter((row) => row.pair).length ?? 0

  return (
    <div className="j-share2">
      <div className="j-share2-head">
        <div>
          <h2 className="j-share2-title">
            {operation === 'share' ? 'Give access' : 'Take access away'}
          </h2>
          <p className="j-muted" style={{ margin: '4px 0 0' }}>
            Two questions, then one confirm. Nothing changes until you press the button at the
            bottom.
          </p>
        </div>
        <div className="j-sub" role="group" aria-label="Operation">
          <button
            type="button"
            className={operation === 'share' ? 'j-btn' : 'j-btn2'}
            aria-pressed={operation === 'share'}
            onClick={() => {
              setOperation('share')
              setPhase('pick')
              setRows(null)
              setApplied(null)
            }}
          >
            Share
          </button>
          <button
            type="button"
            className={operation === 'unshare' ? 'j-btn' : 'j-btn2'}
            aria-pressed={operation === 'unshare'}
            onClick={() => {
              setOperation('unshare')
              setPhase('pick')
              setRows(null)
              setApplied(null)
            }}
          >
            Unshare
          </button>
        </div>
      </div>

      <div className="j-share2-grid">
        <Card tone="peach">
          <h2 className="j-share2-h">1. Who gets it?</h2>
          <p className="j-muted j-share2-hint">
            One group. Portal gives people access through a group, so a single person needs a group
            of their own.
          </p>
          <input
            className="j-input"
            aria-label="Search groups by name"
            placeholder="Search groups by name…"
            value={groupQuery}
            onChange={(event) => setGroupQuery(event.currentTarget.value)}
            disabled={working}
          />
          {groupSearch.data ? (
            <p className="j-muted j-share2-count">
              {groupSearch.data.groups.length} group
              {groupSearch.data.groups.length === 1 ? '' : 's'}
              {groupSearchTerm ? ' found' : ' you own or belong to'}
            </p>
          ) : null}
          <ul className="j-pick-list">
            {(groupSearch.data?.groups ?? []).slice(0, 8).map((entry) => (
              <li key={entry.id}>
                <button
                  type="button"
                  className={group?.id === entry.id ? 'j-pick j-pick-on' : 'j-pick'}
                  aria-pressed={group?.id === entry.id}
                  disabled={working}
                  onClick={() => chooseGroup(entry)}
                >
                  <span className="j-pick-name">{entry.title}</span>
                  <span
                    className={
                      group?.id === entry.id ? 'j-pick-tick j-pick-tick-on' : 'j-pick-tick'
                    }
                  >
                    {group?.id === entry.id ? '✓' : ''}
                  </span>
                </button>
              </li>
            ))}
          </ul>
          <RequestState
            loading={signedIn && groupSearch.isPending}
            error={signedIn ? groupSearch.error : null}
            hasData={Boolean(groupSearch.data)}
            onRetry={() => void groupSearch.refetch()}
          />
          {!signedIn ? <p className="j-muted">Sign in to Portal to pick a group.</p> : null}
        </Card>

        <Card tone="mint">
          <h2 className="j-share2-h">2. What do they get?</h2>
          <p className="j-muted j-share2-hint">
            Tick everything they should be able to open. A feature layer brings its map image layer
            with it.
          </p>
          <input
            className="j-input"
            aria-label="Search items by name"
            placeholder="Search items by name…"
            value={itemQuery}
            onChange={(event) => setItemQuery(event.currentTarget.value)}
            disabled={working}
          />
          <div style={{ margin: '10px 0 6px' }}>
            <ItemKindFilter
              value={kindId}
              onChange={(id) => {
                setKindId(id)
                setMoreItems(false)
              }}
              disabled={working}
            />
          </div>
          <ul className="j-pick-list">
            {(itemSearch.data?.items ?? [])
              .filter((row) => row.item_type !== 'Map Service')
              .slice(0, moreItems ? 20 : 5)
              .map((entry) => {
                const on = chosen.some((row) => row.id === entry.id)
                return (
                  <li key={entry.id}>
                    <button
                      type="button"
                      className={on ? 'j-pick j-pick-on' : 'j-pick'}
                      aria-pressed={on}
                      disabled={working}
                      onClick={() => toggleItem(entry)}
                    >
                      <span className="j-pick-body">
                        <span className="j-pick-name">
                          <bdi>{entry.title}</bdi>
                        </span>
                        <TypeBadge type={entry.item_type} />
                      </span>
                      <span className={on ? 'j-pick-tick j-pick-tick-on' : 'j-pick-tick'}>
                        {on ? '✓' : ''}
                      </span>
                    </button>
                  </li>
                )
              })}
          </ul>
          {(itemSearch.data?.items.length ?? 0) > 5 && !moreItems ? (
            <button type="button" className="j-link" onClick={() => setMoreItems(true)}>
              Show more
            </button>
          ) : null}
          <RequestState
            loading={itemSearch.isPending}
            error={itemSearch.error}
            hasData={Boolean(itemSearch.data)}
            onRetry={() => void itemSearch.refetch()}
          />
          {preselected.error ? (
            <RequestState
              loading={false}
              error={preselected.error}
              onRetry={() => void preselected.refetch()}
            />
          ) : null}
        </Card>
      </div>

      {phase === 'review' && rows ? (
        <Card>
          <h2 className="j-share2-h">What will change</h2>
          <p className="j-muted j-share2-hint">
            {rows.length} item{rows.length === 1 ? '' : 's'} for {group?.title ?? 'the group'}.
            Saving this preview changed nothing.
          </p>
          <ul className="j-share2-lines">
            {rows.map((row) => (
              <li key={row.item.id} className="j-share2-line">
                <div className="j-pick-body">
                  <span className="j-pick-name">
                    <bdi>{row.item.title}</bdi>
                  </span>
                  <TypeBadge type={row.item.item_type} />
                </div>
                <div className="j-before-after">
                  <span className="j-before">
                    <strong>Before:</strong> {groupNames(row.record.before_groups, group)}
                  </span>
                  <span className="j-after">
                    <strong>After:</strong> {groupNames(row.record.requested_groups, group)}
                  </span>
                </div>
                {row.pair ? (
                  <>
                    <p className="j-muted j-share2-pair">
                      Also changed together: <bdi>{row.pair.item.title}</bdi> (map image layer)
                    </p>
                    <div className="j-before-after">
                      <span className="j-before">
                        <strong>Before:</strong> {groupNames(row.pair.record.before_groups, group)}
                      </span>
                      <span className="j-after">
                        <strong>After:</strong>{' '}
                        {groupNames(row.pair.record.requested_groups, group)}
                      </span>
                    </div>
                  </>
                ) : null}
                {!row.record.apply_available ? (
                  <p className="j-muted">
                    This saved preview can no longer be applied. Save the preview again.
                  </p>
                ) : null}
              </li>
            ))}
          </ul>
          {skipped.length > 0 ? (
            <div className="j-share2-skip">
              <p>
                <strong>Not included:</strong>
              </p>
              <ul>
                {skipped.map((entry) => (
                  <li key={entry.title}>
                    <bdi>{entry.title}</bdi> — {entry.reason}
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
          {operation === 'unshare' ? <p className="j-muted">{UNSHARE_SCOPE_NOTE}</p> : null}
          <label className="j-confirm-line">
            <input
              type="checkbox"
              checked={confirmed}
              onChange={(event) => setConfirmed(event.currentTarget.checked)}
              disabled={working || !confirmable}
            />{' '}
            I confirm this exact change to {rows.length} item{rows.length === 1 ? '' : 's'}
            {pairCount > 0 ? ' and their map image layers' : ''} once. It cannot be repeated or
            undone from here.
          </label>
        </Card>
      ) : null}

      {applied ? (
        <Card tone="sand">
          <h2 className="j-share2-h">Done</h2>
          <ul className="j-share2-lines">
            {applied.map((entry) => (
              <li key={entry.title} className="j-share2-line">
                <bdi>{entry.title}</bdi> — Portal replied {entry.receipt}, recheck{' '}
                {entry.recheck === 'verified' ? 'confirmed' : 'unverified'}.
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      {error ? (
        <p className="j-error" role="alert">
          {error}
        </p>
      ) : null}

      <div className="j-share2-bar">
        <span className="j-share2-sum">
          {group
            ? `${group.title} ${operation === 'share' ? 'gets' : 'loses'} ${chosen.length} thing${chosen.length === 1 ? '' : 's'}`
            : 'Pick a group and what they should get'}
        </span>
        <span className="j-muted j-share2-note">
          {chosen.length === 0
            ? 'Nothing selected yet.'
            : `${chosen.length} item${chosen.length === 1 ? '' : 's'}${featureCount > 0 ? ` · ${featureCount} feature layer${featureCount === 1 ? '' : 's'} with their map image layers` : ''}`}
        </span>
        <span style={{ flex: 1 }} />
        {phase === 'review' ? (
          <button
            type="button"
            className="j-btn2"
            onClick={() => {
              setPhase('pick')
              setRows(null)
              setConfirmed(false)
              setError(null)
            }}
            disabled={working}
          >
            Back
          </button>
        ) : (
          <button
            type="button"
            className="j-btn2"
            onClick={() => void review()}
            disabled={!group || chosen.length === 0 || working || !signedIn}
          >
            {busy === 'review' ? 'Saving preview…' : 'Review and confirm'}
          </button>
        )}
        {phase === 'review' ? (
          <button
            type="button"
            className="j-btn"
            onClick={() => void apply()}
            disabled={!confirmed || working || !confirmable}
          >
            {busy === 'apply'
              ? 'Applying…'
              : `${operation === 'share' ? 'Share' : 'Unshare'} ${rows?.length ?? 0} item${(rows?.length ?? 0) === 1 ? '' : 's'}`}
          </button>
        ) : null}
      </div>

      {group ? (
        <p className="j-muted">
          Group: {group.title}
          {groupDetail.data?.group.member_count != null
            ? ` · ${groupDetail.data.group.member_count} members`
            : ''}
        </p>
      ) : null}

      <details className="j-approvals">
        <summary>
          Approved sharing
          {approvals.data ? ` · ${approvals.data.approvals.length}` : ''}
        </summary>
        <p className="j-muted">
          Each approval lets a preview be saved for one item and one group without a .env grant.
          Revoking one blocks that change from being previewed again. This is the Console’s own
          record; nothing here changes Portal by itself.
        </p>
        <SharingApprovals
          approvals={approvals}
          working={working}
          revokeBusy={revokeBusy}
          revokeApproval={revokeApproval}
        />
      </details>
    </div>
  )
}
