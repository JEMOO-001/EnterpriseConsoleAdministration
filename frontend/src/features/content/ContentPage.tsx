import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { RefreshCw } from 'lucide-react'
import { contentApi } from '../../api/content'
import { PageHeading } from '../../components/PageHeading'
import { RequestState } from '../../components/RequestState'
import { ContentFilters } from './ContentFilters'
import { ContentTable } from './ContentTable'
import { ContentCards } from './ContentCards'
import { BrowseViewToggle, type BrowseView } from '../../components/BrowseViewToggle'
import { ScopeNotice } from './ScopeNotice'
import { useConsoleSession } from '../auth/session-context'

export function ContentPage() {
  const session = useConsoleSession()
  const [params, setParams] = useSearchParams()
  const [view, setView] = useState<BrowseView>('cards')
  const query = useQuery({
    queryKey: ['content', session.status?.context_id, params.toString()],
    enabled: session.canRead,
    queryFn: ({ signal }) => contentApi.search(params, signal),
    retry: false,
    staleTime: 30_000,
  })
  function move(start: number) {
    const next = new URLSearchParams(params)
    next.set('start', String(start))
    setParams(next)
  }
  const start = query.data?.start ?? 1
  return (
    <>
      <PageHeading
        title="Content & apps"
        description="Browse your Portal content. Open an item or check who can access it."
        action={
          <button
            className="button button-secondary"
            disabled={query.isFetching}
            onClick={() => void query.refetch()}
          >
            <RefreshCw size={16} />
            Refresh
          </button>
        }
      />
      <ContentFilters params={params} busy={query.isFetching} onSearch={setParams} />
      <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      {query.data ? (
        <>
          <ScopeNotice scope={query.data.scope} inventory compact />
          <div className="section-heading">
            <h2>
              {['q', 'owner', 'item_type', 'sharing'].some((name) => params.get(name))
                ? 'Search results'
                : 'All visible content'}
            </h2>
            <BrowseViewToggle view={view} onChange={setView} />
            <span className="muted">{query.data.total.toLocaleString()} items</span>
          </div>
          {view === 'cards' ? (
            <ContentCards items={query.data.items} />
          ) : (
            <ContentTable items={query.data.items} />
          )}
          <nav className="pagination" aria-label="Content pages">
            <span className="muted">
              {query.data.items.length ? `${start}–${start + query.data.items.length - 1}` : '0'} of{' '}
              {query.data.total.toLocaleString()}
            </span>
            <div>
              <button
                className="button button-secondary"
                disabled={start <= 1 || query.isFetching}
                onClick={() => move(Math.max(1, start - 20))}
              >
                Previous
              </button>
              <button
                className="button button-secondary"
                disabled={
                  query.data.next_start < 1 || query.data.next_start > 10_000 || query.isFetching
                }
                onClick={() => move(query.data!.next_start)}
              >
                Next
              </button>
            </div>
          </nav>
          {query.data.next_start > 10_000 ? (
            <p className="check-meta">
              The search paging limit has been reached. Narrow the filters to continue.
            </p>
          ) : null}
          <p className="check-meta">
            Read {new Date(query.data.checked_at).toLocaleString()} · Editing, bulk sharing, and
            ownership changes remain planned.
          </p>
        </>
      ) : null}
    </>
  )
}
