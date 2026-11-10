import { Link } from 'react-router-dom'
import type { ReverseMatchState, ReverseReferenceReport } from '../../api/reverse-reference-types'

const states: Record<ReverseMatchState, { label: string; text: string }> = {
  confirmed_now: {
    label: 'Referenced now',
    text: 'Its current configuration references this item by ID at:',
  },
  not_observed_now: {
    label: 'Not observed now',
    text: 'Indexed earlier, but its current recognized configuration no longer references this item. This does not prove the item is unused.',
  },
  unknown_now: {
    label: 'Unknown now',
    text: 'Its current configuration could not be fully read or checked.',
  },
}

export function ReverseMatchList({
  report,
  busy,
  onPage,
  onRefresh,
}: {
  report: ReverseReferenceReport
  busy: boolean
  onPage: (start: number) => void
  onRefresh: (sourceId: string) => void
}) {
  if (!report.index)
    return (
      <p className="muted">Start your index above before looking up where this item is used.</p>
    )
  return (
    <div>
      {report.partial ? (
        <p role="status">
          The lookup time budget ended before every candidate on this page was checked. Unchecked
          candidates are not shown; retry this page.
        </p>
      ) : null}
      {report.withheld ? (
        <p className="muted">
          Some indexed candidates on this page are not shown because they are not visible to you now
          or could not be checked.
        </p>
      ) : null}
      {report.matches.length ? (
        <ul className="dependency-list">
          {report.matches.map((match) => (
            <li className="dependency-node" key={match.source.id}>
              <strong>
                <Link to={`/content/${match.source.id}`}>
                  <bdi>{match.source.title}</bdi>
                </Link>
              </strong>
              <p>
                {match.source.item_type} · <strong>{states[match.state].label}</strong>
              </p>
              <p>{states[match.state].text}</p>
              {match.paths.length ? (
                <ul className="reference-list">
                  {match.paths.map((path) => (
                    <li key={path}>
                      <code>{path}</code>
                    </li>
                  ))}
                </ul>
              ) : null}
              {match.paths_truncated ? (
                <p className="muted">Only the first three observed paths are shown.</p>
              ) : null}
              <p className="check-meta">Indexed {new Date(match.observed_at).toLocaleString()}</p>
              <Link className="text-button" to={`/dependencies?item=${match.source.id}`}>
                Inspect this item
              </Link>
              <button
                className="button button-secondary"
                type="button"
                disabled={busy || report.index?.status === 'blocked'}
                onClick={() => onRefresh(match.source.id)}
              >
                Refresh this item in my index
              </button>
            </li>
          ))}
        </ul>
      ) : report.withheld || report.partial ? (
        <p className="muted">
          No candidate on this page can be shown now. Withheld or unchecked candidates may still
          reference this item, so this does not establish that it is unused or safe to delete.
        </p>
      ) : (
        <p className="muted">
          No indexed item on this page references this item. This does not prove it is unused or
          safe to delete; check the index coverage above.
        </p>
      )}
      <div className="detail-actions">
        {report.start > 0 ? (
          <button
            className="button button-secondary"
            type="button"
            disabled={busy}
            onClick={() => onPage(report.start - 10)}
          >
            Previous page
          </button>
        ) : null}
        {report.partial ? (
          <button
            className="button button-secondary"
            type="button"
            disabled={busy}
            onClick={() => onPage(report.start)}
          >
            Retry this page
          </button>
        ) : null}
        {report.next_start !== null ? (
          <button
            className="button button-secondary"
            type="button"
            disabled={busy}
            onClick={() => onPage(report.next_start as number)}
          >
            Next page
          </button>
        ) : null}
      </div>
      <p className="check-meta">
        Checked {new Date(report.checked_at).toLocaleString()} · {report.scope}
      </p>
    </div>
  )
}
