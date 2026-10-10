import { useId, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { contentApi } from '../../api/content'
import { RequestState } from '../../components/RequestState'
import { useConsoleSession } from '../auth/session-context'
import { DirectoryPagination } from '../directory/DirectoryPagination'
import { ContentCards } from './ContentCards'
import { ContentFilters } from './ContentFilters'

export function ItemPicker({
  onSelect,
  busy,
  actionLabel,
}: {
  onSelect: (id: string) => void
  busy: boolean
  actionLabel: string
}) {
  const heading = useId()
  const session = useConsoleSession()
  const [params, setParams] = useState(() => new URLSearchParams())
  const query = useQuery({
    queryKey: ['content', session.status?.context_id, params.toString()],
    queryFn: ({ signal }) => contentApi.search(params, signal),
    enabled: session.canRead,
    retry: false,
    staleTime: 30_000,
  })
  function move(start: number) {
    const next = new URLSearchParams(params)
    next.set('start', String(start))
    setParams(next)
  }
  return (
    <section className="resource-picker" aria-labelledby={heading}>
      <h2 id={heading}>Choose an application, map or layer</h2>
      <p className="muted browse-help">
        Browse the items visible to this Console account. Select a card to start; item IDs are
        filled in automatically.
      </p>
      <ContentFilters
        key={params.toString()}
        params={params}
        busy={query.isFetching}
        onSearch={setParams}
      />
      <RequestState loading={query.isPending} error={query.error} hasData={Boolean(query.data)} />
      {query.data ? (
        <>
          <ContentCards
            items={query.data.items}
            action={(item) => (
              <button
                type="button"
                className="button button-primary"
                disabled={busy}
                onClick={() => onSelect(item.id)}
                aria-label={`${actionLabel}: ${item.title}`}
              >
                {actionLabel}
              </button>
            )}
          />
          <DirectoryPagination
            page={query.data}
            count={query.data.items.length}
            busy={query.isFetching}
            label="Item choices"
            onMove={move}
          />
        </>
      ) : null}
    </section>
  )
}
