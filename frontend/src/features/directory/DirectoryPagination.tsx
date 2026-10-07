import type { DirectoryPage } from '../../api/directory-types'

export function DirectoryPagination({
  page,
  count,
  busy,
  label,
  onMove,
}: {
  page: DirectoryPage
  count: number
  busy: boolean
  label: string
  onMove: (start: number) => void
}) {
  return (
    <>
      <nav className="pagination" aria-label={label}>
        <span className="muted">
          {count ? `${page.start}–${page.start + count - 1}` : '0'} of {page.total.toLocaleString()}
        </span>
        <div>
          <button
            className="button button-secondary"
            disabled={page.start <= 1 || busy}
            onClick={() => onMove(Math.max(1, page.start - 20))}
          >
            Previous
          </button>
          <button
            className="button button-secondary"
            disabled={page.next_start < 1 || page.next_start > 10_000 || busy}
            onClick={() => onMove(page.next_start)}
          >
            Next
          </button>
        </div>
      </nav>
      {page.next_start > 10_000 ? (
        <p className="check-meta">
          The paging limit has been reached. Narrow the search to continue.
        </p>
      ) : null}
    </>
  )
}
