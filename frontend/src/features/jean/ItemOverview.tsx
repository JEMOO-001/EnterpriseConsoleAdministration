import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import { itemSharingApi } from '../../api/item-sharing'
import { useConsoleSession } from '../auth/session-context'
import { EasySharingPage } from '../easy/EasySharingPage'
import { Card, Popup, Tag } from './kit'
import { TypeBadge } from '../easy/easy-kit'

const WORD = {
  public: 'Public',
  org: 'Organization',
  shared: 'Shared with groups',
  private: 'Private',
  unknown: 'Sharing unknown',
} as const

function fmt(ms: number | null) {
  return ms ? new Date(ms).toLocaleDateString() : 'not reported'
}

/** The agreed Overview: three soft cards (Facts, Connections, Who can open it) and a person check. */
export function ItemOverview({ itemId }: { itemId: string }) {
  const session = useConsoleSession()
  const ctx = session.status?.context_id
  const on = session.canRead
  const [sharing, setSharing] = useState(false)
  const detail = useQuery({
    queryKey: ['content-detail', ctx, itemId],
    queryFn: ({ signal }) => contentApi.detail(itemId, signal),
    enabled: on,
    retry: false,
    staleTime: 30_000,
  })
  const deps = useQuery({
    queryKey: ['jean-conn-deps', ctx, itemId],
    queryFn: ({ signal }) => contentApi.dependencies(itemId, signal),
    enabled: on,
    retry: false,
    staleTime: 30_000,
  })
  const groups = useQuery({
    queryKey: ['jean-conn-groups', ctx, itemId],
    queryFn: ({ signal }) => itemSharingApi.read(itemId, signal),
    enabled: on,
    retry: false,
    staleTime: 30_000,
  })
  const item = detail.data?.item
  const uses = (deps.data?.nodes ?? []).filter((node) => node.depth > 0)
  return (
    <>
      {detail.isError ? <p role="alert">Could not read this item from Portal.</p> : null}
      <div className="j-grid" style={{ gridTemplateColumns: 'repeat(auto-fit,minmax(280px,1fr))' }}>
        <Card>
          <div className="j-muted" style={{ fontWeight: 700 }}>
            FACTS
          </div>
          {item ? (
            <>
              <p style={{ margin: '8px 0' }}>
                <TypeBadge type={item.item_type} />
                <br />
                Owner {item.owner}
                <br />
                Changed {fmt(item.modified_ms)}
              </p>
              <p>
                <Tag tone="info">{WORD[item.sharing]}</Tag>
              </p>
              <a className="j-btn2" href={item.portal_item_url} target="_blank" rel="noreferrer">
                Open in Portal ↗
              </a>
            </>
          ) : (
            <p role="status">Reading…</p>
          )}
        </Card>
        <Card tone="mint">
          <div className="j-muted" style={{ fontWeight: 700 }}>
            CONNECTIONS
          </div>
          {deps.isPending ? <p role="status">Reading…</p> : null}
          {deps.isError ? <p>Could not read connections.</p> : null}
          {deps.data ? (
            <>
              <p style={{ fontSize: 22, fontWeight: 800, margin: '8px 0' }}>
                Uses {uses.length} {uses.length === 1 ? 'item' : 'items'}
              </p>
              {uses.slice(0, 3).map((node) => (
                <div className="j-row" key={node.key}>
                  {node.item?.title ?? node.target}
                </div>
              ))}
              {deps.data.truncated ? (
                <p className="j-muted">May be incomplete: the check hit its limit.</p>
              ) : null}
              <Link className="j-btn2" to={`/items/${itemId}/connections`}>
                See the map of connections
              </Link>
            </>
          ) : null}
        </Card>
        <Card tone="lav">
          <div className="j-muted" style={{ fontWeight: 700 }}>
            WHO CAN OPEN IT
          </div>
          {groups.isPending ? <p role="status">Reading…</p> : null}
          {groups.data ? (
            <>
              {groups.data.group_evidence === 'unavailable' ? (
                <p>Groups could not be read.</p>
              ) : null}
              {groups.data.groups.slice(0, 4).map((g) => (
                <div className="j-row" key={g.id}>
                  {g.title}
                </div>
              ))}
              {groups.data.group_evidence === 'observed' && groups.data.groups.length === 0 ? (
                <p className="j-muted">No shared groups reported to your account.</p>
              ) : null}
              {groups.data.groups.length > 4 ? (
                <p className="j-muted">{groups.data.groups.length - 4} more groups</p>
              ) : null}
            </>
          ) : null}
          <button type="button" className="j-btn2" onClick={() => setSharing(true)}>
            Change sharing
          </button>
        </Card>
      </div>
      <div style={{ height: 18 }} />
      <Card tone="peach">
        <div className="j-muted" style={{ fontWeight: 700 }}>
          CAN A SPECIFIC PERSON OPEN IT?
        </div>
        <p>Pick a person and see what they can and cannot reach.</p>
        <Link className="j-btn" to={`/items/${itemId}/connections`}>
          Check access
        </Link>{' '}
        <Link className="j-btn2" to="/people/users">
          Pick from People
        </Link>
      </Card>
      <p>
        <Link to={`/items/${itemId}/technical`}>
          Full technical check (dependency health, per-user trace)
        </Link>
      </p>
      {sharing ? (
        <Popup title="Change sharing" onClose={() => setSharing(false)}>
          <p className="j-muted">
            Before and After are shown first and you must tick confirm. Writes are off by default.
          </p>
          <EasySharingPage />
        </Popup>
      ) : null}
    </>
  )
}
