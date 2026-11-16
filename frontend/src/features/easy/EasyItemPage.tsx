import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import { directoryApi } from '../../api/directory'
import { itemSharingApi } from '../../api/item-sharing'
import { userTraceApi } from '../../api/user-trace'
import { useConsoleSession } from '../auth/session-context'
import { EasyUserPicker } from './EasyUserPicker'
import { RequestState } from '../../components/RequestState'
import { GroupSharingActionsPanel } from './GroupSharingActionsPanel'
import { ItemSharingPanel } from './ItemSharingPanel'
import {
  buildInvestigate,
  buildUserTrace,
  relativeTime,
  sharingWords,
  type UserTraceView,
} from './easy-builders'
import { CopyId, StatusPill, TypeBadge } from './easy-kit'

type DepChip = {
  key: string
  name: string
  typeLine: string
  statusLine: string
  status: 'ok' | 'broken' | 'check'
  to: string | null
  actionLabel: string | null
  // Portal item type for the badge; undefined means this chip is not an item
  // (a group), null means it is an item whose type the Console does not know.
  itemType?: string | null
}

export function EasyItemPage() {
  const { itemId = '' } = useParams()
  const session = useConsoleSession()
  const queryClient = useQueryClient()
  const [tab, setTab] = useState<'sharing' | 'history'>('sharing')
  const [traceUser, setTraceUser] = useState('')
  const userTrace = useQuery({
    queryKey: ['user-trace', session.status?.context_id, itemId, traceUser],
    queryFn: ({ signal }) => userTraceApi.read(itemId, traceUser, signal),
    enabled: session.canRead && itemId.length === 32 && traceUser.length > 0,
    retry: false,
    staleTime: 30_000,
  })
  const detail = useQuery({
    queryKey: ['content-detail', session.status?.context_id, itemId],
    queryFn: ({ signal }) => contentApi.detail(itemId, signal),
    enabled: session.canRead && itemId.length === 32,
    retry: false,
    staleTime: 30_000,
  })
  const dependencies = useQuery({
    queryKey: ['dependencies', session.status?.context_id, itemId],
    queryFn: ({ signal }) => contentApi.dependencies(itemId, signal),
    enabled: session.canRead && itemId.length === 32,
    retry: false,
    staleTime: 30_000,
  })
  const sharing = useQuery({
    queryKey: ['item-sharing', session.status?.context_id, itemId],
    queryFn: ({ signal }) => itemSharingApi.read(itemId, signal),
    enabled: session.canRead && itemId.length === 32,
    retry: false,
    staleTime: 30_000,
  })
  const firstGroupId = sharing.data?.groups[0]?.id ?? ''
  const firstGroup = useQuery({
    queryKey: ['group-detail', session.status?.context_id, firstGroupId],
    queryFn: ({ signal }) => directoryApi.group(firstGroupId, signal),
    enabled: session.canRead && firstGroupId.length === 32,
    retry: false,
    staleTime: 30_000,
  })

  const item = detail.data?.item
  const nodes = (dependencies.data?.nodes ?? []).filter((node) => node.key !== itemId)
  const broken = nodes.filter((node) => node.state !== 'observed')
  const groups = sharing.data?.groups ?? []
  const memberCount = firstGroup.data?.group.member_count ?? null

  const leftChips: DepChip[] = nodes
    .filter((node) => node.state === 'observed')
    .map((node) => ({
      key: node.key,
      name: node.item?.title ?? node.target,
      typeLine: `${node.kind === 'item' ? (node.item?.item_type ?? 'Item') : 'Service'} · ${node.target}`,
      statusLine: 'Responding normally',
      status: 'ok' as const,
      to: node.kind === 'item' ? `/items/${node.key}` : null,
      actionLabel: null,
      itemType: node.kind === 'item' ? (node.item?.item_type ?? null) : undefined,
    }))
  const rightChips: DepChip[] = [
    ...broken.map((node) => ({
      key: node.key,
      name: node.item?.title ?? node.target,
      typeLine: `${node.kind === 'item' ? (node.item?.item_type ?? 'Item') : 'Service'} · ${node.message || 'Unreachable'}`,
      statusLine: node.message || 'Service unreachable',
      status: 'broken' as const,
      to: node.kind === 'item' ? `/items/${node.key}` : null,
      actionLabel: 'Check layer again',
      itemType: node.kind === 'item' ? (node.item?.item_type ?? null) : undefined,
    })),
    ...groups.map((group) => ({
      key: group.id,
      name: `Group: ${group.title}`,
      typeLine: 'Portal Group',
      statusLine:
        memberCount === 0 ? 'Warning: This group currently has 0 members' : 'Shared with this item',
      status: memberCount === 0 ? ('check' as const) : ('ok' as const),
      // No group page exists in the Easy Console, so the chip is not a link.
      to: null,
      actionLabel: null,
    })),
  ]

  function checkAgain() {
    void queryClient.invalidateQueries({ queryKey: ['content-detail'] })
    void queryClient.invalidateQueries({ queryKey: ['dependencies'] })
    void queryClient.invalidateQueries({ queryKey: ['item-sharing'] })
    void queryClient.invalidateQueries({ queryKey: ['user-trace'] })
  }

  const loading = detail.isPending || dependencies.isPending || sharing.isPending
  const error = detail.error ?? dependencies.error ?? sharing.error

  return (
    <div className="easy-page">
      <RequestState loading={loading} error={error} hasData={Boolean(detail.data)} />
      {item ? (
        <>
          <section className="easy-card easy-item-head" aria-label={item.title}>
            <Link className="easy-back" to="/items">
              ← Back to Items
            </Link>
            <div className="easy-item-head-main">
              <h1>{item.title}</h1>
              <TypeBadge type={item.item_type} />
              {broken.length > 0 ? (
                <StatusPill
                  status="broken"
                  label={`✕  Broken (${broken.length} ${broken.length === 1 ? 'layer' : 'layers'} failed)`}
                />
              ) : null}
              {sharing.data ? (
                <StatusPill
                  status="ok"
                  label={
                    sharing.data.groups.length === 0
                      ? '●  Private'
                      : `●  Shared with ${sharing.data.groups.length} ${sharing.data.groups.length === 1 ? 'group' : 'groups'}`
                  }
                />
              ) : null}
            </div>
            <p className="easy-muted">
              Type: {item.item_type} · Owner: {item.owner} · Last checked:{' '}
              {detail.data ? relativeTime(detail.data.checked_at) : '…'}
            </p>
            <div className="easy-item-head-actions">
              <CopyId id={item.id} />
              <button type="button" className="easy-button easy-button-navy" onClick={checkAgain}>
                Check again ↻
              </button>
              <button
                type="button"
                className="easy-button easy-button-secondary"
                onClick={() => setTab('history')}
              >
                Show what changed
              </button>
            </div>
          </section>

          <section className="easy-card" aria-label="Dependency map">
            <h2>Dependency Map — What does &lsquo;{item.title}&rsquo; depend on?</h2>
            <p className="easy-muted">
              Red chip = broken connection causing the item issue. Click any chip to inspect it.
            </p>
            <div className="easy-depmap">
              <div className="easy-dep-column easy-dep-left">
                {leftChips.map((chip) => (
                  <DepChipCard key={chip.key} chip={chip} onCheck={checkAgain} />
                ))}
                {leftChips.length === 0 ? (
                  <p className="easy-muted">No healthy dependency recorded.</p>
                ) : null}
              </div>
              <div className="easy-dep-centre" aria-label="This item">
                <span className="easy-dep-centre-label">This item (center)</span>
                <strong>{item.title}</strong>
                <TypeBadge type={item.item_type} />
                <span>
                  {item.item_type} · {nodes.length}{' '}
                  {nodes.length === 1 ? 'dependency' : 'dependencies'} · {groups.length}{' '}
                  {groups.length === 1 ? 'group' : 'groups'}
                </span>
                {broken.length > 0 ? (
                  <StatusPill
                    status="broken"
                    label={`✕  ${broken.length} ${broken.length === 1 ? 'Layer' : 'Layers'} Broken`}
                  />
                ) : (
                  <StatusPill status="ok" />
                )}
              </div>
              <div className="easy-dep-column easy-dep-right">
                {rightChips.map((chip) => (
                  <DepChipCard key={chip.key} chip={chip} onCheck={checkAgain} />
                ))}
                {rightChips.length === 0 ? (
                  <p className="easy-muted">Nothing shared or broken here.</p>
                ) : null}
              </div>
            </div>
            {dependencies.data?.warnings.map((warning) => (
              <p key={warning} className="easy-muted">
                {warning}
              </p>
            ))}
          </section>

          <section className="easy-card" aria-label="Investigate sharing for a user">
            <h2>Investigate sharing for a user</h2>
            <p className="easy-muted">
              Someone says they open the app but cannot reach the data? Pick them below and the
              Console traces sharing for them through this item and every dependency — and shows
              exactly where the flow cuts. This only looks; it changes nothing.
            </p>
            <EasyUserPicker
              username={traceUser}
              publicSelected={false}
              onSelect={setTraceUser}
              onSelectPublic={() => setTraceUser('')}
              busy={userTrace.isFetching}
            />
            {traceUser ? (
              <RequestState
                loading={userTrace.isPending}
                error={userTrace.error}
                hasData={Boolean(userTrace.data)}
              />
            ) : (
              <p className="easy-muted">Pick a user to trace sharing for them.</p>
            )}
            {userTrace.data ? <UserTraceCard view={buildUserTrace(userTrace.data)} /> : null}
          </section>

          <section className="easy-card" aria-label="Sharing and history">
            <div className="easy-tabs" role="tablist" aria-label="Sharing and history">
              <button
                type="button"
                role="tab"
                aria-selected={tab === 'sharing'}
                className={tab === 'sharing' ? 'easy-tab-active' : 'easy-tab'}
                onClick={() => setTab('sharing')}
              >
                1. Sharing (Active)
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={tab === 'history'}
                className={tab === 'history' ? 'easy-tab-active' : 'easy-tab'}
                onClick={() => setTab('history')}
              >
                2. History (Last 10)
              </button>
            </div>
            {tab === 'sharing' ? (
              <div className="easy-tab-panel">
                <h2>Who can see this item right now?</h2>
                {sharing.data ? (
                  <p className="easy-sharing-line">
                    {sharingWords(sharing.data.sharing, sharing.data.groups)} · Owner: {item.owner}
                  </p>
                ) : null}
                <p className="easy-muted">
                  Change access safely (always previews Before &amp; After before applying).
                </p>
                <ItemSharingPanel itemId={item.id} />
                <GroupSharingActionsPanel itemId={item.id} itemOwner={item.owner} />
              </div>
            ) : (
              <div className="easy-tab-panel">
                <h2>Recent history for &lsquo;{item.title}&rsquo; (newest first)</h2>
                <p className="easy-muted">
                  The Console has no endpoint for an item&apos;s change history, so there is no list
                  of who shared, unshared, or changed this item and when. What exists is the
                  Console&apos;s own operation history, which has no page in the new Console yet.
                </p>
                {detail.data && dependencies.data && sharing.data ? (
                  <p className="easy-muted">
                    Last known facts:{' '}
                    {
                      buildInvestigate(detail.data, dependencies.data, sharing.data, null)
                        .changedLast
                    }
                  </p>
                ) : null}
              </div>
            )}
          </section>
        </>
      ) : null}
    </div>
  )
}

function UserTraceCard({ view }: { view: UserTraceView }) {
  return (
    <div>
      {view.verdict === 'blocked' ? (
        <div className="easy-cause" aria-label="Where the flow cuts">
          <span className="easy-cause-text">✕&nbsp; {view.headline}</span>
          <span className="easy-cause-changed">
            {view.cutTitle ? `First cut: ${view.cutTitle}. ` : ''}
            The steps below show every item in order — the red one is where {view.username} loses
            access.
          </span>
          <span className="easy-cause-actions">
            <Link className="easy-button easy-button-check" to={view.fixTo}>
              Fix sharing for this item →
            </Link>
          </span>
        </div>
      ) : (
        <p>
          <StatusPill status={view.verdict === 'can_reach' ? 'ok' : 'unknown'} /> {view.headline}
        </p>
      )}
      <ol className="easy-timeline">
        {view.rows.map((row) => (
          <li
            key={row.key}
            className={row.isCut ? 'easy-timeline-step easy-timeline-broken' : 'easy-timeline-step'}
          >
            <StatusPill status={row.status} />
            <div>
              <span className="easy-item-name">
                <strong>
                  {row.isCut ? '✕  First cut: ' : ''}
                  {row.to ? <Link to={row.to}>{row.title}</Link> : row.title}
                </strong>
                {row.kind === 'item' ? <TypeBadge type={row.itemType} /> : null}
              </span>
              <p>{row.sentence}</p>
              <p>
                How: {row.howDetail} · Next step: {row.nextStep}
              </p>
            </div>
          </li>
        ))}
      </ol>
      {view.verdict === 'blocked' ? (
        <p>
          <Link className="easy-button easy-button-navy" to={view.fixTo}>
            Fix sharing for this item →
          </Link>
        </p>
      ) : null}
      <ul className="easy-limitations">
        {view.limitations.map((note) => (
          <li key={note}>{note}</li>
        ))}
      </ul>
    </div>
  )
}

function DepChipCard({ chip, onCheck }: { chip: DepChip; onCheck: () => void }) {
  const body = (
    <>
      <span className="easy-dep-chip-head">
        <span className="easy-item-name">
          <strong>{chip.name}</strong>
          {chip.itemType !== undefined ? <TypeBadge type={chip.itemType} /> : null}
        </span>
        <StatusPill status={chip.status} />
      </span>
      <span className="easy-dep-chip-type">{chip.typeLine}</span>
      <span className="easy-dep-chip-status">{chip.statusLine}</span>
      {chip.actionLabel ? (
        <button
          type="button"
          className="easy-button easy-button-danger"
          onClick={(event) => {
            event.preventDefault()
            onCheck()
          }}
        >
          {chip.actionLabel}
        </button>
      ) : null}
    </>
  )
  return chip.to ? (
    <Link to={chip.to} className={`easy-dep-chip easy-dep-${chip.status}`}>
      {body}
    </Link>
  ) : (
    <div className={`easy-dep-chip easy-dep-${chip.status}`}>{body}</div>
  )
}
