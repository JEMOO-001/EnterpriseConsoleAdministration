import { useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import { useConsoleSession } from '../auth/session-context'
import { Card, PageTitle, Tag } from './kit'
import { TypeBadge } from '../easy/easy-kit'

const FILTERS = [
  { id: 'all', label: 'All', params: {} },
  { id: 'maps', label: 'Maps', params: { item_type: 'Web Map' } },
  { id: 'layers', label: 'Layers', params: { item_type: 'Feature Service' } },
  { id: 'apps', label: 'Apps', params: { item_type: 'Web Experience' } },
  { id: 'public', label: 'Public', params: { sharing: 'public' } },
  { id: 'private', label: 'Private', params: { sharing: 'private' } },
] as const

const SHARE_WORD = {
  public: 'Public',
  org: 'Organization',
  shared: 'Groups',
  private: 'Private',
  unknown: 'Unknown',
} as const
const SHARE_TONE = {
  public: 'ok',
  org: 'info',
  shared: 'info',
  private: '',
  unknown: 'warn',
} as const
const PER_VIEW = 8

export function JeanItemsPage() {
  const session = useConsoleSession()
  const [text, setText] = useState('')
  const [sent, setSent] = useState('')
  const [filter, setFilter] = useState<(typeof FILTERS)[number]['id']>('all')
  const [start, setStart] = useState(0)
  const [slice, setSlice] = useState(0)
  const [jump, setJump] = useState('')
  const params = new URLSearchParams(FILTERS.find((f) => f.id === filter)?.params ?? {})
  if (sent) params.set('q', sent)
  if (start) params.set('start', String(start))
  const search = useQuery({
    queryKey: ['jean-items', session.status?.context_id, params.toString()],
    queryFn: ({ signal }) => contentApi.search(params, signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  const all = search.data?.items ?? []
  const shown = all.slice(slice * PER_VIEW, slice * PER_VIEW + PER_VIEW)
  const hasMoreHere = (slice + 1) * PER_VIEW < all.length
  const hasMoreServer = Boolean(search.data && search.data.next_start > start)
  return (
    <>
      <PageTitle>Items</PageTitle>
      <form
        onSubmit={(e) => {
          e.preventDefault()
          setSent(text.trim())
          setStart(0)
          setSlice(0)
        }}
        style={{ display: 'flex', gap: 10, flexWrap: 'wrap', marginBottom: 16 }}
      >
        <input
          className="j-input"
          style={{ flex: 1, minWidth: 220 }}
          aria-label="Search name, owner or type"
          placeholder="Search name, owner or type"
          value={text}
          onChange={(e) => setText(e.currentTarget.value)}
        />
        <div role="group" aria-label="Filter" style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              className={f.id === filter ? 'j-btn' : 'j-btn2'}
              aria-pressed={f.id === filter}
              onClick={() => {
                setFilter(f.id)
                setStart(0)
                setSlice(0)
              }}
            >
              {f.label}
            </button>
          ))}
        </div>
      </form>
      {search.isPending && session.canRead ? <p role="status">Reading from Portal…</p> : null}
      {search.isError ? <p role="alert">Could not read items from Portal.</p> : null}
      {search.data && all.length === 0 ? (
        <Card tone="sand">
          <p>No items match. Try a shorter word or another filter.</p>
        </Card>
      ) : null}
      <div
        className="j-grid"
        style={{ gridTemplateColumns: 'repeat(auto-fill,minmax(300px,1fr))' }}
      >
        {shown.map((item) => (
          <Card key={item.id}>
            <h2 style={{ fontSize: 20, margin: '0 0 6px' }}>
              <bdi>{item.title}</bdi>
            </h2>
            <TypeBadge type={item.item_type} />
            <div className="j-muted">Owner {item.owner}</div>
            <p>
              <Tag tone={SHARE_TONE[item.sharing]}>{SHARE_WORD[item.sharing]}</Tag>
            </p>
            <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
              <Link className="j-btn" to={`/items/${item.id}`}>
                Open
              </Link>
              <Link className="j-btn2" to={`/items/${item.id}/access`}>
                Who can open it?
              </Link>
            </div>
          </Card>
        ))}
      </div>
      {search.data && search.data.total > 200 ? (
        <p className="j-muted">
          {search.data.total.toLocaleString()} items. Search or pick a filter to narrow it down, or
          jump to a view number.
        </p>
      ) : null}
      {search.data ? (
        <div
          style={{
            display: 'flex',
            gap: 10,
            alignItems: 'center',
            justifyContent: 'flex-end',
            marginTop: 16,
          }}
        >
          <span className="j-muted">
            {all.length
              ? `${start + slice * PER_VIEW + 1}-${start + slice * PER_VIEW + shown.length}`
              : '0'}{' '}
            of {search.data.total.toLocaleString()}
          </span>
          <form
            style={{ display: 'flex', gap: 6 }}
            onSubmit={(e) => {
              e.preventDefault()
              const n = Math.max(1, Math.floor(Number(jump)))
              if (!Number.isFinite(n)) return
              const index = (n - 1) * PER_VIEW
              setStart(Math.floor(index / 20) * 20)
              setSlice(Math.floor((index % 20) / PER_VIEW))
            }}
          >
            <input
              className="j-input"
              style={{ width: 90 }}
              type="number"
              min={1}
              aria-label="Go to view number"
              placeholder="Go to #"
              value={jump}
              onChange={(e) => setJump(e.currentTarget.value)}
            />
            <button type="submit" className="j-btn2">
              Go
            </button>
          </form>
          <button
            type="button"
            className="j-btn2"
            disabled={slice === 0 && start === 0}
            onClick={() =>
              slice > 0 ? setSlice(slice - 1) : (setStart(Math.max(0, start - 20)), setSlice(2))
            }
          >
            Back
          </button>
          <button
            type="button"
            className="j-btn2"
            disabled={!hasMoreHere && !hasMoreServer}
            onClick={() =>
              hasMoreHere ? setSlice(slice + 1) : (setStart(search.data!.next_start), setSlice(0))
            }
          >
            Next
          </button>
        </div>
      ) : null}
    </>
  )
}
