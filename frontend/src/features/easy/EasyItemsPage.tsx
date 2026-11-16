import { useCallback, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import type { PortalItem } from '../../api/content-types'
import { useConsoleSession } from '../auth/session-context'
import { RequestState } from '../../components/RequestState'
import { sharingWords } from './easy-builders'
import { StatusPill, TypeBadge } from './easy-kit'

function sharingPill(item: PortalItem) {
  if (item.sharing === 'private') return <StatusPill status="unknown" label="○  Private" />
  if (item.sharing === 'public' || item.sharing === 'org')
    return <StatusPill status="ok" label="●  Shared with Everyone" />
  if (item.sharing === 'shared') return <StatusPill status="ok" label="●  Shared with groups" />
  return <StatusPill status="unknown" label="○  Sharing unknown" />
}

export function EasyItemsPage() {
  const session = useConsoleSession()
  const queryClient = useQueryClient()
  const [searchParams, setSearchParams] = useSearchParams()
  const initialQ = searchParams.get('q') ?? ''
  const [query, setQuery] = useState(initialQ)
  const [start, setStart] = useState(0)
  // Warm the details page's cache when the user hovers or focuses an item,
  // so opening it usually hits warm data instead of a cold load.
  const prefetchItem = useCallback(
    (itemId: string) => {
      if (!session.canRead) return
      const contextId = session.status?.context_id
      void queryClient.prefetchQuery({
        queryKey: ['content-detail', contextId, itemId],
        queryFn: ({ signal }) => contentApi.detail(itemId, signal),
        staleTime: 30_000,
      })
      void queryClient.prefetchQuery({
        queryKey: ['dependencies', contextId, itemId],
        queryFn: ({ signal }) => contentApi.dependencies(itemId, signal),
        staleTime: 30_000,
      })
    },
    [queryClient, session.canRead, session.status?.context_id],
  )
  const params = new URLSearchParams()
  if (initialQ) params.set('q', initialQ)
  if (start > 0) params.set('start', String(start))
  const search = useQuery({
    queryKey: ['content', session.status?.context_id, params.toString()],
    queryFn: ({ signal }) => contentApi.search(params, signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  const items = search.data?.items ?? []
  const total = search.data?.total ?? 0

  return (
    <div className="easy-page">
      <header className="easy-page-head">
        <div>
          <h1>Items — Search-First List ({total.toLocaleString()} items)</h1>
          <p className="easy-muted">
            Search by name, owner, or type — then tap an item to open it. Pick from the list; never
            type an ID.
          </p>
        </div>
      </header>
      <form
        className="easy-items-search"
        role="search"
        onSubmit={(event) => {
          event.preventDefault()
          setStart(0)
          setSearchParams(query.trim() ? { q: query.trim() } : {})
        }}
      >
        <input
          aria-label="Search by name, owner, or type"
          value={query}
          onChange={(event) => setQuery(event.currentTarget.value)}
          placeholder="Search by name, owner, or type…"
        />
        <button type="submit" className="easy-button easy-button-navy">
          Search
        </button>
      </form>
      <RequestState
        loading={search.isPending}
        error={search.error}
        hasData={Boolean(search.data)}
      />
      {search.data && items.length === 0 ? (
        <p className="easy-muted">
          No items match that search. Try a shorter name, or clear the search to see everything.
        </p>
      ) : null}
      <ul className="easy-items-list">
        {items.map((item) => (
          <li key={item.id} className="easy-card easy-item-row">
            <div className="easy-item-row-main">
              <div>
                <div className="easy-item-name">
                  <h2>{item.title}</h2>
                  <TypeBadge type={item.item_type} />
                </div>
                <p className="easy-muted">
                  {item.item_type} · Owner: {item.owner}
                </p>
                <p className="easy-sharing-words">{sharingWords(item.sharing, [])}</p>
              </div>
              <div className="easy-item-row-side">
                {sharingPill(item)}
                <Link
                  className="easy-button easy-button-secondary"
                  to={`/items/${item.id}`}
                  onMouseEnter={() => prefetchItem(item.id)}
                  onFocus={() => prefetchItem(item.id)}
                >
                  Open item →
                </Link>
              </div>
            </div>
          </li>
        ))}
      </ul>
      {search.data ? (
        <div className="easy-pagination">
          <button
            type="button"
            className="easy-button easy-button-secondary"
            disabled={start === 0 || search.isFetching}
            onClick={() => setStart(Math.max(0, start - 20))}
          >
            ← Previous
          </button>
          <span className="easy-muted">
            Showing {start + 1}–{start + items.length} of {total.toLocaleString()}
          </span>
          <button
            type="button"
            className="easy-button easy-button-secondary"
            disabled={search.data.next_start <= start || search.isFetching}
            onClick={() => setStart(search.data.next_start)}
          >
            Next →
          </button>
        </div>
      ) : null}
      <p className="easy-muted">
        Per-item health (OK / Broken) is not shown here: the Console has no endpoint that says
        whether one item is broken. Open an item to see its dependencies.
      </p>
    </div>
  )
}
